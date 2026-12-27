"""Verified personal backup and restore for LuminaOS.

Master Plan section 27 and Assessment sections 6.3 / 8.4:
- A personal backup is NEVER presented as a system snapshot (and vice versa).
- Only declared, whitelisted folders are backed up; restore only writes back
  under those whitelisted prefixes (never ~/.ssh, shell rc files, etc.).
- Secrets (AI API keys, tokens) and caches/Trash are excluded from archives.
- create_backup writes to a temporary .part file and atomically renames on full
  success; cancelling never leaves a half-written archive at the target path.
- restore_backup verifies CRCs and member paths FIRST, stages everything in a
  temporary folder (cancellable, zero user files touched), then applies with a
  rollback journal so an interruption restores overwritten files.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import stat as _st
import sys
import tarfile
import tempfile
import threading
import time

MANIFEST_NAME = "lumina-backup-manifest.json"
MAX_MEMBERS = 100000
MAX_EXPANDED_BYTES = 16 * 1024 ** 3  # 16 GiB safety cap
MIN_FREE_MARGIN = 64 * 1024 ** 2

# scope key -> (label, tuple of home-relative directories)
# "settings" is an explicit allow-list of Lumina/desktop preference folders:
# never all of ~/.config (browser profiles, cookies and login databases live
# there and must not be archived).
SCOPES = {
    "settings": ("Settings & app preferences (~/.config/lumina, xfce4, gtk-3.0, autostart, dconf and Lumina data)",
                 (".config/lumina", ".config/xfce4", ".config/gtk-3.0", ".config/autostart",
                  ".config/dconf", ".local/share/lumina")),
    "documents": ("Documents (~/Documents)", ("Documents",)),
    "pictures": ("Pictures (~/Pictures)", ("Pictures",)),
    "desktop": ("Desktop files (~/Desktop)", ("Desktop",)),
}

# Restore may ONLY write below these home-relative prefixes.
ALLOWED_RESTORE_PREFIXES = (
    ".config/lumina/", ".config/xfce4/", ".config/gtk-3.0/", ".config/autostart/",
    ".config/dconf/", ".local/share/lumina/", "Documents/", "Pictures/", "Desktop/",
)

EXCLUDED_DIR_NAMES = {".cache", "Cache", "cache", "Trash", ".Trash-1000", "__pycache__", ".git",
                      "chromium", "google-chrome", "mozilla", "firefox", "BraveSoftware",
                      "vivaldi", "opera"}
SECRET_FILENAMES = {"nous.key", "api-token", "nous-portal.key"}
# Also exclude ai secret config from ~/.config/lumina
EXCLUDED_REL_PATHS = {".config/lumina/nous.key", ".config/lumina/config.json"}

REGISTRY_NAME = "backups.json"


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[backup] %s%s\n" % (context, detail))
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


def registry_path(home=None):
    home = home or os.path.expanduser("~")
    return os.path.join(home, ".config", "lumina", REGISTRY_NAME)


def read_registry(home=None):
    p = registry_path(home)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
            if isinstance(d, dict):
                return d
            _log("backup registry is not a JSON object: %s" % p)
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        _log("could not read backup registry %s" % p, e)
    return {"history": []}


def _write_registry(home, entry):
    p = registry_path(home)
    d = read_registry(home)
    hist = d.get("history") if isinstance(d.get("history"), list) else []
    hist.insert(0, entry)
    d["history"] = hist[:30]
    if entry.get("kind") == "backup" and entry.get("ok"):
        d["lastBackup"] = entry.get("time")
        d["lastDest"] = entry.get("dest")
    _atomic_write_text(p, json.dumps(d, indent=1), 0o600)


def _record_registry(home, entry):
    """Best-effort registry update: a history write must never fail a backup/restore."""
    try:
        _write_registry(home, entry)
    except Exception as e:
        _log("could not update backup registry in %s" % home, e)


class UnsafeArchiveError(ValueError):
    pass


class BackupCancelled(Exception):
    pass


def normalize_scopes(scopes):
    if scopes is None:
        return ("settings",)
    if isinstance(scopes, str):
        scopes = [scopes]
    if not isinstance(scopes, (list, tuple, set)):
        return ("settings",)
    out = []
    for s in scopes or []:
        s = str(s).strip()
        if s in SCOPES and s not in out:
            out.append(s)
    return tuple(out) or ("settings",)


def _safe_rel_path(name):
    """Validate a tar member name; return normalized home-relative path or raise."""
    if not isinstance(name, str) or not name or "\x00" in name or "\\" in name:
        raise UnsafeArchiveError("Unsafe member name in archive")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise UnsafeArchiveError("Absolute path member in archive: %s" % name[:80])
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise UnsafeArchiveError("Parent-directory traversal member in archive: %s" % name[:80])
    rel = "/".join(parts)
    return rel


def _allowed_restore(rel):
    return any(rel == p.rstrip("/") or rel.startswith(p) for p in ALLOWED_RESTORE_PREFIXES)


def _walk_scope_files(home, scopes):
    """Yield (abs_path, arcname, size) for regular, non-symlink, non-secret files."""
    found = []
    total = 0
    for s in scopes:
        label, roots = SCOPES[s]
        for root_rel in roots:
            root_abs = os.path.join(home, root_rel)
            if not os.path.isdir(root_abs) or os.path.islink(root_abs):
                continue
            for dp, dn, fn in os.walk(root_abs, topdown=True, followlinks=False):
                rel_dir = os.path.relpath(dp, home).replace(os.sep, "/")
                # Prune excluded directories & symlinks in-place.
                keep_dirs = []
                for d in sorted(dn):
                    full_d = os.path.join(dp, d)
                    rel_d = os.path.relpath(full_d, home).replace(os.sep, "/")
                    if d in EXCLUDED_DIR_NAMES or rel_d in EXCLUDED_REL_PATHS or os.path.islink(full_d):
                        continue
                    keep_dirs.append(d)
                dn[:] = keep_dirs
                for f in sorted(fn):
                    if f in SECRET_FILENAMES:
                        continue
                    full = os.path.join(dp, f)
                    rel = os.path.relpath(full, home).replace(os.sep, "/")
                    if rel in EXCLUDED_REL_PATHS or rel.endswith(".part") or ".part-" in rel:
                        continue
                    try:
                        if os.path.islink(full):
                            continue
                        st = os.stat(full, follow_symlinks=False)
                    except OSError as e:
                        _log("skipping unreadable file during backup scan: %s" % full, e)
                        continue
                    # Regular files only (no fifos/sockets/devices).
                    if not _st.S_ISREG(st.st_mode):
                        continue
                    found.append((full, rel, st.st_size))
                    total += st.st_size
                    if len(found) > MAX_MEMBERS:
                        raise ValueError("Too many files to back up in one archive (max %d)" % MAX_MEMBERS)
    return found, total


class _ProgressReader:
    """File reader wrapper reporting progress and honouring cancellation mid-file."""

    def __init__(self, fobj, on_chunk):
        self.fobj = fobj
        self.on_chunk = on_chunk

    def read(self, n=-1):
        data = self.fobj.read(n)
        if data:
            self.on_chunk(len(data))
        return data


def create_backup(dest=None, scopes=None, progress=None, cancel_event=None, home=None):
    """Create a verified .tar.gz backup. Returns a result dict (never raises)."""
    home = os.path.realpath(home or os.path.expanduser("~"))
    scopes = normalize_scopes(scopes)
    default_name = "lumina-backup-%s.tar.gz" % time.strftime("%Y-%m-%d")
    dest_in = dest or os.path.join(home, default_name)
    dest = os.path.abspath(os.path.expanduser(str(dest_in).strip()))
    if not dest.lower().endswith(".tar.gz"):
        dest += ".tar.gz"
    tmp = None

    try:
        if os.path.isdir(dest) or os.path.islink(dest):
            return {"ok": False, "error": "Choose a new .tar.gz file name (destination is a folder or symlink)"}
        parent = os.path.dirname(dest)
        os.makedirs(parent, exist_ok=True)

        # Never write the backup inside a directory being backed up.
        dest_real = os.path.realpath(dest)
        for s in scopes:
            for root_rel in SCOPES[s][1]:
                src_real = os.path.realpath(os.path.join(home, root_rel))
                try:
                    inside = os.path.commonpath([dest_real, src_real]) == src_real
                except ValueError:
                    inside = False
                if inside and os.path.isdir(src_real):
                    return {"ok": False, "error": "Save the backup outside the folders it contains (for example in your Home folder)"}

        files, total_bytes = _walk_scope_files(home, scopes)
        try:
            free = shutil.disk_usage(parent).free
        except OSError:
            free = None
        # gzip compresses text configs well, but never assume >50% savings for safety.
        needed = int(total_bytes * 0.5) + MIN_FREE_MARGIN
        if free is not None and free < needed:
            return {"ok": False,
                    "error": "Not enough free space to create the backup safely (need about %d MiB free in %s, have %d MiB)" % (
                        needed // 1024 ** 2, parent, free // 1024 ** 2)}

        manifest = {
            "format": "lumina-backup",
            "version": 2,
            "created": time.time(),
            "created_iso": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "host": socket.gethostname(),
            "scopes": list(scopes),
            "includes": [SCOPES[s][0] for s in scopes],
            "files": len(files),
            "bytes": total_bytes,
            "note": "Personal backup (not a system snapshot). System files and OS packages are not included.",
        }
        manifest_bytes = json.dumps(manifest, indent=1).encode("utf-8")
        done_bytes = 0
        written_files = 0

        def check_cancel():
            if cancel_event is not None and cancel_event.is_set():
                raise BackupCancelled()

        def on_chunk(n):
            nonlocal done_bytes
            done_bytes += n
            if progress:
                progress(done_bytes, total_bytes or 1)

        try:
            tmp = "%s.part-%d-%d" % (dest, os.getpid(), threading.get_ident())
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz", compresslevel=6) as tf:
                minfo = tarfile.TarInfo(MANIFEST_NAME)
                minfo.size = len(manifest_bytes)
                minfo.mtime = int(time.time())
                minfo.mode = 0o600
                import io as _io
                tf.addfile(minfo, _io.BytesIO(manifest_bytes))

                for full, rel, _sz in files:
                    check_cancel()
                    try:
                        info = tf.gettarinfo(full, arcname=rel)
                    except OSError as e:
                        _log("skipping file that vanished during backup: %s" % full, e)
                        continue
                    if not info.isreg():
                        continue
                    try:
                        with open(full, "rb") as fsrc:
                            tf.addfile(info, _ProgressReader(fsrc, on_chunk))
                        written_files += 1
                    except BackupCancelled:
                        raise
                    except OSError as e:
                        # Skip files that disappeared or became unreadable mid-run.
                        _log("skipping unreadable file during backup: %s" % full, e)
                        continue
        except BackupCancelled:
            if tmp:
                try:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
                except OSError as e:
                    _log("could not remove cancelled backup temp file %s" % tmp, e)
            res = {"ok": False, "cancelled": True,
                   "error": "Backup cancelled before finishing",
                   "preserved": "The incomplete temporary file was deleted; no partial backup replaced any existing file."}
            _record_registry(home, {"kind": "backup", "ok": False, "time": time.time(), "detail": "cancelled"})
            return res
        except Exception as e:
            if tmp:
                try:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
                except OSError as ue:
                    _log("could not remove failed backup temp file %s" % tmp, ue)
            res = {"ok": False, "error": "Backup failed: %s" % e,
                   "preserved": "Your original files were only read and are unchanged; any partial temporary archive was removed."}
            _record_registry(home, {"kind": "backup", "ok": False, "time": time.time(), "detail": str(e)[:200]})
            return res

        # Atomic finalize only after tar closed cleanly.
        os.replace(tmp, dest)
        tmp = None
        if os.name == "posix":
            try:
                os.chmod(dest, 0o600)
            except OSError as e:
                _log("could not set permissions on backup %s" % dest, e)
        final_size = os.path.getsize(dest)
        manifest["archive_bytes"] = final_size
        manifest["files"] = written_files
        sidecar = dest + ".manifest.json"
        try:
            _atomic_write_text(sidecar, json.dumps(manifest, indent=1), 0o600)
        except OSError as e:
            _log("could not write backup manifest sidecar %s" % sidecar, e)

        entry = {"kind": "backup", "ok": True, "time": time.time(), "dest": dest,
                 "size": final_size, "files": written_files, "scopes": list(scopes)}
        _record_registry(home, entry)
        return {"ok": True, "dest": dest, "size": final_size, "bytes": total_bytes,
                "files": written_files, "scopes": list(scopes), "includes": manifest["includes"],
                "note": manifest["note"]}
    except Exception as e:
        if tmp:
            try:
                if os.path.exists(tmp):
                    os.unlink(tmp)
            except OSError as ue:
                _log("could not remove failed backup temp file %s" % tmp, ue)
        return {"ok": False, "error": str(e)[:300]}


def verify_backup(src, home=None, max_bytes=MAX_EXPANDED_BYTES):
    """Validate member paths, types, limits and gzip/CRC integrity without extracting."""
    src = str(src or "")
    if not src or not os.path.isfile(src):
        return {"ok": False, "error": "Backup file was not found"}
    count = 0
    total = 0
    manifest = None
    try:
        with tarfile.open(src, "r:gz") as tf:
            for m in tf:
                count += 1
                if count > MAX_MEMBERS:
                    raise UnsafeArchiveError("Backup has too many entries")
                rel = _safe_rel_path(m.name)
                if m.issym() or m.islnk() or m.isdev() or not (m.isfile() or m.isdir()):
                    raise UnsafeArchiveError("Backup contains links or special files (%s)" % rel[:60])
                if rel == MANIFEST_NAME:
                    if m.isfile() and m.size <= 1024 * 1024:
                        f = tf.extractfile(m)
                        if f:
                            try:
                                manifest = json.loads(f.read().decode("utf-8"))
                            except (ValueError, UnicodeDecodeError) as e:
                                _log("invalid manifest inside backup %s" % src, e)
                                manifest = None
                    continue
                if not _allowed_restore(rel):
                    raise UnsafeArchiveError("Backup tries to write outside allowed personal folders: %s" % rel[:80])
                total += int(m.size or 0)
                if total > max_bytes:
                    raise UnsafeArchiveError("Backup expands to more data than the safety limit")
                if m.isfile():
                    ef = tf.extractfile(m)
                    if ef is not None:
                        while True:
                            chunk = ef.read(1024 * 256)
                            if not chunk:
                                break
        return {"ok": True, "files": max(0, count - (1 if manifest is not None else 0)),
                "entries": count, "bytes": total, "manifest": manifest}
    except Exception as e:
        return {"ok": False, "error": "Backup verification failed: %s" % str(e)[:240]}


def restore_backup(src, progress=None, cancel_event=None, home=None, on_phase=None):
    """Verify, stage (cancellable), then apply atomically per file with rollback."""
    home = os.path.realpath(home or os.path.expanduser("~"))
    src = os.path.abspath(os.path.expanduser(str(src or "")))
    if os.path.isdir(src) or not os.path.isfile(src):
        return {"ok": False, "error": "Backup file was not found"}

    v = verify_backup(src, home=home)
    if not v.get("ok"):
        return {"ok": False, "error": v.get("error") or "Backup could not be verified",
                "preserved": "The backup failed verification before anything was written; none of your files were changed."}

    try:
        free = shutil.disk_usage(home).free
    except OSError:
        free = None
    needed = int(v["bytes"] * 2) + MIN_FREE_MARGIN
    if free is not None and free < needed:
        return {"ok": False,
                "error": "Not enough free disk space to stage this restore safely (%d MiB needed)" % (needed // 1024 ** 2),
                "preserved": "No files were changed."}

    try:
        stage = tempfile.mkdtemp(prefix=".lumina-restore-", dir=home)
    except OSError as e:
        _log("could not create restore staging directory in %s" % home, e)
        return {"ok": False, "error": "Could not create a staging folder for the restore: %s" % str(e)[:200],
                "preserved": "No files were changed."}
    applied = []  # list of (target_path, rollback_path_or_None)
    manifest_seen = False

    def stage_progress(done, total):
        if progress:
            progress(done, total)

    try:
        done_bytes = 0
        member_count = 0
        total_bytes = 0
        with tarfile.open(src, "r:gz") as tf:
            for m in tf:
                if cancel_event is not None and cancel_event.is_set():
                    raise BackupCancelled()
                rel = _safe_rel_path(m.name)
                # Re-validate every member here too: the archive could change
                # between verify_backup() and this pass (TOCTOU).
                if m.issym() or m.islnk() or m.isdev() or not (m.isfile() or m.isdir()):
                    raise UnsafeArchiveError("Backup contains links or special files (%s)" % rel[:60])
                if rel == MANIFEST_NAME:
                    manifest_seen = True
                    continue
                member_count += 1
                if member_count > MAX_MEMBERS:
                    raise UnsafeArchiveError("Backup has too many entries")
                total_bytes += int(m.size or 0)
                if total_bytes > MAX_EXPANDED_BYTES:
                    raise UnsafeArchiveError("Backup expands to more data than the safety limit")
                if not _allowed_restore(rel):
                    raise UnsafeArchiveError("Unsafe target path: %s" % rel)
                target = os.path.realpath(os.path.join(stage, *rel.split("/")))
                stage_real = os.path.realpath(stage)
                try:
                    inside_stage = os.path.commonpath([target, stage_real]) == stage_real
                except ValueError:
                    inside_stage = False
                if not inside_stage:
                    raise UnsafeArchiveError("Path escaped staging directory")
                if m.isdir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                ef = tf.extractfile(m)
                if ef is None:
                    continue
                with open(target, "wb") as out:
                    while True:
                        if cancel_event is not None and cancel_event.is_set():
                            raise BackupCancelled()
                        chunk = ef.read(1024 * 128)
                        if not chunk:
                            break
                        out.write(chunk)
                        done_bytes += len(chunk)
                        if progress and v["bytes"]:
                            progress(done_bytes, v["bytes"])
                if os.name == "posix":
                    try:
                        os.chmod(target, (m.mode & 0o777) | 0o600)
                    except OSError as e:
                        _log("could not set permissions on staged file %s" % target, e)

        if on_phase:
            on_phase("apply", False)  # entering apply: cancellation disabled

        # Collect staged files only (skip directories so we never clobber dirs).
        staged_files = []
        for dp, _dn, fn in os.walk(stage):
            for f in fn:
                sp = os.path.join(dp, f)
                rel = os.path.relpath(sp, stage)
                staged_files.append((sp, rel))

        total_apply = len(staged_files) or 1
        rollback_dir = os.path.join(stage, ".rollback-backup")
        for idx, (sp, rel) in enumerate(staged_files, 1):
            target = os.path.join(home, rel)
            rb = os.path.join(rollback_dir, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.lexists(target):
                if os.path.isdir(target) and not os.path.islink(target):
                    raise RuntimeError("Cannot overwrite folder with a file: %s" % rel)
                os.makedirs(os.path.dirname(rb), exist_ok=True)
                os.replace(target, rb)
                applied.append((target, rb))
            else:
                applied.append((target, None))
            os.replace(sp, target)
            if progress:
                # Keep apply progress on its own 0..100 scale so UI moves forward.
                progress(idx, total_apply)

        _record_registry(home, {"kind": "restore", "ok": True, "time": time.time(),
                                "src": src, "files": len(staged_files)})
        try:
            shutil.rmtree(stage)
        except OSError as e:
            _log("could not remove restore staging directory %s" % stage, e)
        note = ("Restored %d files from the backup. This is a personal configuration/file restore, "
                "not a system snapshot rollback." % len(staged_files))
        return {"ok": True, "src": src, "files": len(staged_files), "msg": note}

    except BackupCancelled:
        try:
            shutil.rmtree(stage)
        except OSError as e:
            _log("could not remove cancelled restore staging directory %s" % stage, e)
        return {"ok": False, "cancelled": True,
                "error": "Restore cancelled during preparation",
                "preserved": "No existing files were touched; everything staged so far was deleted."}
    except Exception as e:
        # Roll back any files already replaced during apply.
        rollback_errors = 0
        for target, rb in reversed(applied):
            try:
                if rb and os.path.lexists(rb):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    if os.path.lexists(target):
                        os.unlink(target)
                    os.replace(rb, target)
                elif rb is None and os.path.lexists(target):
                    os.unlink(target)
            except Exception as re_err:
                rollback_errors += 1
                _log("rollback failed for %s" % target, re_err)
        if rollback_errors == 0:
            try:
                shutil.rmtree(stage)
            except OSError as re_err:
                _log("could not remove restore staging directory %s" % stage, re_err)
            preserved = "All overwritten files were restored from the rollback copy."
        else:
            # Keep the staging folder: it holds the rollback copies still needed.
            preserved = ("%d file(s) could not be rolled back automatically; staging rollback info was in %s" % (rollback_errors, stage))
        return {"ok": False, "error": "Restore stopped: %s" % str(e)[:240],
                "preserved": preserved,
                "rollbackErrors": rollback_errors}


def list_backups(home=None, extra_dir=None):
    home = home or os.path.expanduser("~")
    dirs = [home]
    if extra_dir:
        ed = os.path.abspath(os.path.expanduser(str(extra_dir)))
        if ed not in dirs and os.path.isdir(ed):
            dirs.append(ed)
    seen = set()
    items = []
    import glob
    for d in dirs:
        for f in glob.glob(os.path.join(d, "lumina-backup*.tar.gz")):
            rf = os.path.realpath(f)
            if rf in seen or rf.endswith(".part"):
                continue
            seen.add(rf)
            try:
                st = os.stat(f)
            except OSError:
                continue
            entry = {"name": os.path.basename(f), "path": f, "size": st.st_size,
                     "mtime": int(st.st_mtime), "scopes": None}
            sidecar = f + ".manifest.json"
            if os.path.isfile(sidecar):
                try:
                    with open(sidecar, encoding="utf-8") as sf:
                        mf = json.load(sf)
                    if isinstance(mf, dict):
                        entry["scopes"] = mf.get("scopes")
                        entry["includes"] = mf.get("includes")
                except (OSError, ValueError) as e:
                    _log("could not read backup manifest sidecar %s" % sidecar, e)
            items.append(entry)
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return {"ok": True, "items": items[:50], "home": home,
            "note": "These are personal backups (selected folders), separate from system snapshots."}
