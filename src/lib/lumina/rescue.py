"""Lumina Rescue backend (Master Plan section 27, Assessment section 18.5).

Five recovery levels from interface repair to reinstallation.  Never confuses
a system snapshot with a personal backup, and never performs destructive work
without an explicit, verified confirmation.

Pure stdlib; callbacks for system queries keep this module testable without GTK.
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

LEVELS = {
    1: {
        "id": 1, "title": "Interface recovery",
        "description": "Reset the dock, restore default wallpaper, disable widgets and restore a safe appearance.",
        "warning": "Your saved settings are kept as a revision so you can undo this.",
    },
    2: {
        "id": 2, "title": "Session recovery",
        "description": "Start a minimal session, disable optional startup applications and repair damaged settings.",
        "warning": "Autostart entries are moved to autostart.lumina-disabled (reversible), not deleted.",
    },
    3: {
        "id": 3, "title": "Operating system recovery",
        "description": "Repair interrupted package transactions, inspect installed kernels and system snapshot status.",
        "warning": "Package repairs require administrator authentication. Snapshot rollback is not automated in 1.1.",
    },
    4: {
        "id": 4, "title": "Personal data recovery",
        "description": "Restore from verified personal backups, recover Notepad drafts and export diagnostics.",
        "warning": "Personal files are never deleted automatically. Restore asks for confirmation and uses a rollback journal.",
    },
    5: {
        "id": 5, "title": "Reinstallation",
        "description": "Launch the installer after explicitly explaining which data can be preserved.",
        "warning": "Formatting the system partition erases installed programs and settings. Keep unrelated storage and verify your backups first.",
    },
}

SNAPSHOT_VS_BACKUP = (
    "A system snapshot (btrfs) can roll back operating-system files, but it is NOT a backup of your "
    "Documents, Pictures or other personal files. A personal backup saves only the folders you selected "
    "into a verified archive. Use both for full protection."
)

REINSTALL_CONFIRM = "REINSTALL LUMINAOS"


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[rescue] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


def _atomic_write_text(path, text, mode=0o600):
    """Write text via a unique temp file + fsync + atomic replace."""
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".tmp-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if os.name == "posix":
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_json_safe(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as e:
        _log("could not read JSON file %s" % path, e)
        return default


def interface_recovery(conf):
    """Return a settings patch that restores a clean, safe desktop (reversible)."""
    return {
        "wallpaper": "aurora.jpg",
        "widgets": False,
        "dockMagnify": False,
        "dockSize": 44,
        "transparency": False,
        "perfShadows": False,
        "motionLevel": "subtle",
        "focus": False,
        "performancePreset": "custom",
    }


def session_recovery(home, conf, cache):
    """Disable optional autostart (reversibly), repair corrupt settings, mark minimal session."""
    report = {"ok": True, "autostartDisabled": [], "settingsRepaired": False,
              "revisionsQuarantined": False, "minimalSession": False, "note": ""}
    # 1. Disable optional autostart entries by moving them (never deleting).
    src_dir = os.path.join(conf, "autostart")
    dst_dir = os.path.join(conf, "autostart.lumina-disabled")
    try:
        if os.path.isdir(src_dir):
            os.makedirs(dst_dir, exist_ok=True)
            for name in sorted(os.listdir(src_dir)):
                if not name.lower().endswith(".desktop"):
                    continue
                s = os.path.join(src_dir, name)
                d = os.path.join(dst_dir, name)
                if os.path.isfile(s) and not os.path.islink(s):
                    if os.path.exists(d):
                        stamp = int(time.time())
                        candidate = os.path.join(dst_dir, "%s.disabled-%d" % (name, stamp))
                        n = 1
                        while os.path.exists(candidate):
                            candidate = os.path.join(dst_dir, "%s.disabled-%d-%d" % (name, stamp, n))
                            n += 1
                        d = candidate
                    shutil.move(s, d)
                    report["autostartDisabled"].append(name)
    except Exception as e:
        _log("could not disable autostart entries in %s" % src_dir, e)
        report["ok"] = False
        report["note"] = "Could not disable autostart entries: %s" % e

    # 2. Repair damaged settings.json from the latest valid revision or defaults.
    settings_file = os.path.join(conf, "settings.json")
    revisions_file = os.path.join(conf, "settings-revisions.json")
    revs = _read_json_safe(revisions_file, [])
    def _rev_ok(r):
        if not isinstance(r, dict):
            return False
        try:
            int(r.get("rev", 0))
            return True
        except (TypeError, ValueError):
            return False
    revs_valid = isinstance(revs, list) and all(_rev_ok(r) for r in revs)
    if os.path.isfile(revisions_file) and not revs_valid:
        # A corrupt revisions file crash-looped the shell at startup; move it
        # aside so the next start uses clean defaults.
        try:
            os.replace(revisions_file, revisions_file + ".corrupt-%d" % int(time.time()))
            report["revisionsQuarantined"] = True
            revs = []
        except OSError as e:
            _log("could not quarantine corrupt settings revisions %s" % revisions_file, e)
            report["ok"] = False
            report["note"] = "Could not quarantine corrupt settings revisions: %s" % e
    cur = _read_json_safe(settings_file, None)
    if cur is None and os.path.isfile(settings_file):
        restored = None
        if isinstance(revs, list):
            for r in revs:
                if isinstance(r, dict) and isinstance(r.get("settings"), dict):
                    restored = r["settings"]
                    break
        if restored is None:
            restored = {}
        tmp = settings_file + ".rescue-%d" % int(time.time())
        try:
            shutil.copyfile(settings_file, tmp)
        except OSError as e:
            _log("could not keep a copy of corrupt settings %s" % settings_file, e)
        try:
            _atomic_write_text(settings_file, json.dumps(restored, indent=1), 0o600)
            report["settingsRepaired"] = True
        except OSError as e:
            _log("could not rewrite settings.json %s" % settings_file, e)
            report["ok"] = False
            report["note"] = "Could not rewrite settings.json: %s" % e

    # 3. Mark next boot as a minimal session (lumina-session reads this marker).
    try:
        os.makedirs(cache, exist_ok=True)
        _atomic_write_text(os.path.join(cache, "lumina-minimal-session"),
                           time.strftime("%Y-%m-%dT%H:%M:%S%z") + "\n", 0o600)
        report["minimalSession"] = True
    except OSError as e:
        _log("could not write minimal-session marker in %s" % cache, e)
        report["ok"] = False
        msg = "Could not mark the next boot as a minimal session: %s" % e
        report["note"] = (report["note"] + "; " + msg) if report["note"] else msg
    report["note"] = report["note"] or (
        "Minimal session will start on the next boot. Use \"Leave minimal session\" in Rescue "
        "to return to the normal desktop (it removes ~/.cache/lumina-minimal-session and restores "
        "startup apps from ~/.config/autostart.lumina-disabled)."
    )
    return report


def clear_minimal_session(home, conf, cache):
    """Leave the minimal session: remove the marker, restore autostart and compositing.

    Session recovery used to be a one-way trap: the marker in ~/.cache was
    never removed and safe mode turned xfwm4 compositing off with nothing to
    turn it back on.  This is the way back (reversible, never deletes files).
    """
    report = {"ok": True, "minimalSession": False, "autostartRestored": [],
              "compositingRestored": False, "note": ""}
    marker = os.path.join(cache, "lumina-minimal-session")
    try:
        if os.path.exists(marker):
            os.remove(marker)
    except OSError as e:
        _log("could not remove minimal-session marker %s" % marker, e)
        report["ok"] = False
        report["note"] = "Could not remove the minimal-session marker: %s" % e
    # Move disabled autostart entries back; never overwrite a newer entry.
    src_dir = os.path.join(conf, "autostart.lumina-disabled")
    dst_dir = os.path.join(conf, "autostart")
    try:
        if os.path.isdir(src_dir):
            os.makedirs(dst_dir, exist_ok=True)
            for name in sorted(os.listdir(src_dir)):
                if not name.lower().endswith(".desktop"):
                    continue
                s = os.path.join(src_dir, name)
                d = os.path.join(dst_dir, name)
                if os.path.isfile(s) and not os.path.islink(s) and not os.path.exists(d):
                    shutil.move(s, d)
                    report["autostartRestored"].append(name)
    except Exception as e:
        _log("could not restore autostart entries from %s" % src_dir, e)
        report["ok"] = False
        report["note"] = report["note"] or "Could not restore autostart entries: %s" % e
    # Safe mode turns xfwm4 compositing off; turn it back on for the next start.
    try:
        if shutil.which("xfconf-query"):
            r = subprocess.run(["xfconf-query", "-c", "xfwm4", "-p", "/general/use_compositing",
                                "-n", "-t", "bool", "-s", "true"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            report["compositingRestored"] = (r.returncode == 0)
    except Exception as e:
        _log("could not restore xfwm4 compositing via xfconf-query", e)
    if not report["note"]:
        report["note"] = (
            "Minimal session cleared. The next sign-in starts the normal desktop"
            + (" and restored %d startup app(s)." % len(report["autostartRestored"])
               if report["autostartRestored"] else ".")
            + " Sign out and back in to apply it now."
        )
    return report


def installed_kernels(proc_root="/proc"):
    current = None
    try:
        with open(os.path.join(proc_root, "sys", "kernel", "osrelease"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("VERSION_RELEASE="):
                    current = line.split("=", 1)[1].strip().strip('"')
                    break
    except OSError:
        pass
    if current is None:
        import platform
        current = platform.release()
    versions = []
    for p in sorted(glob.glob("/boot/vmlinuz-*")):
        name = os.path.basename(p)[len("vmlinuz-"):]
        if name.endswith(".old"):
            name = name[:-4]
        versions.append({"version": name, "current": (name == current), "path": p})
    return {"current": current, "kernels": versions}


def overview(home, conf, cache, hooks=None):
    """Assemble an honest status summary for the Rescue UI."""
    hooks = hooks if isinstance(hooks, dict) else {}
    settings_file = os.path.join(conf, "settings.json")
    saved = _read_json_safe(settings_file, {})
    if not isinstance(saved, dict):
        saved = {}
    revs = _read_json_safe(os.path.join(conf, "settings-revisions.json"), [])
    backups = hooks.get("backups") if isinstance(hooks.get("backups"), list) else []
    drafts = hooks.get("drafts") if isinstance(hooks.get("drafts"), list) else []
    privacy = hooks.get("privacy") if isinstance(hooks.get("privacy"), dict) else {}
    snapshots = hooks.get("snapshots") if isinstance(hooks.get("snapshots"), dict) else {}
    recovery_needed = bool(hooks.get("recoveryNeeded"))
    grub = "/etc/grub.d/45_lumina_recovery"
    privacy_items = privacy.get("items") if isinstance(privacy.get("items"), list) else []
    return {
        "ok": True,
        "levels": [LEVELS[i] for i in sorted(LEVELS)],
        "snapshotVsBackup": SNAPSHOT_VS_BACKUP,
        "reinstallConfirm": REINSTALL_CONFIRM,
        "interface": {
            "wallpaper": saved.get("wallpaper", "aurora.jpg"),
            "widgets": bool(saved.get("widgets")),
            "dockMagnify": bool(saved.get("dockMagnify", True)),
            "transparency": bool(saved.get("transparency", True)),
        },
        "session": {
            "settingsValid": _read_json_safe(settings_file, None) is not None,
            "revisionCount": len(revs) if isinstance(revs, list) else 0,
            "minimalSessionMarker": os.path.exists(os.path.join(cache, "lumina-minimal-session")),
            "autostartCount": len([f for f in glob.glob(os.path.join(conf, "autostart", "*.desktop"))]),
        },
        "os": {
            "grubRecoveryEntry": os.path.isfile(grub) and os.access(grub, os.X_OK),
            "kernels": installed_kernels(),
            "snapshotsSupported": bool(snapshots.get("supported")),
            "snapshotCount": len(snapshots.get("items") or []),
            "packageRecoveryNeeded": recovery_needed,
        },
        "data": {
            "backups": backups[:20],
            "draftCount": len(drafts),
            "screenshots": next((i for i in privacy_items if isinstance(i, dict) and i.get("key") == "screenshots"), {}),
            "diagnostics": next((i for i in privacy_items if isinstance(i, dict) and i.get("key") == "diagnostics_exports"), {}),
        },
        "reinstall": {
            "canPreserve": "Files in your home folder (Documents, Pictures, Downloads) when you choose manual partitioning without formatting /home.",
            "willErase": "Installed applications, system settings and the system partition if formatted.",
            "protect": "Unrelated disks and partitions are never modified automatically; verify your personal backup before starting.",
            "confirmPhrase": REINSTALL_CONFIRM,
        },
    }
