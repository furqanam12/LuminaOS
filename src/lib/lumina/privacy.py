"""Lumina Privacy Centre backend (Master Plan section 21, Assessment section 17).

Accounts for every trace a convenient desktop can create, reports where it is
stored, and offers ONLY controls the system can actually enforce.  Controls
that cannot be enforced in the current architecture are listed honestly as
"not enforceable" and are never displayed as switches that do nothing.
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import sys
import tempfile

# Ordered trace definitions. clearable=False means it is either not stored at
# all, or holds personal files the user must delete deliberately from Files.
TRACES = [
    {"key": "recent_files", "label": "Recent documents", "category": "history", "clearable": True,
     "description": "Files you opened, kept in GTK's recently-used list."},
    {"key": "clipboard", "label": "Clipboard history", "category": "history", "clearable": True,
     "description": "Text you copied (newest first; can include passwords)."},
    {"key": "notifications", "label": "Notification history", "category": "history", "clearable": True,
     "description": "Notifications shown on the desktop."},
    {"key": "drafts", "label": "Document recovery drafts", "category": "personal", "clearable": True,
     "description": "Unsaved Notepad drafts kept for crash recovery. Save open documents before clearing."},
    {"key": "thumbnails", "label": "Thumbnail and wallpaper preview cache", "category": "cache", "clearable": True,
     "description": "Generated previews of pictures and files."},
    {"key": "store_history", "label": "Store activity history", "category": "history", "clearable": True,
     "description": "Recent install and remove operations."},
    {"key": "update_history", "label": "Update history", "category": "history", "clearable": True,
     "description": "Recent update checks and installs (the interrupted-update recovery journal is kept)."},
    {"key": "diagnostics_exports", "label": "Diagnostics exports", "category": "diagnostics", "clearable": True,
     "description": "JSON diagnostic bundles saved in your home folder."},
    {"key": "audit_log", "label": "Security audit log", "category": "diagnostics", "clearable": True,
     "description": "API access events: time, address, method, path, result. Request bodies and passwords are never logged."},
    {"key": "crash_logs", "label": "Shell logs and crash reports", "category": "diagnostics", "clearable": True,
     "description": "lumina-shell output and crash diagnostics in ~/.cache."},
    {"key": "screenshots", "label": "Screenshots", "category": "personal", "clearable": False,
     "description": "Saved in Pictures/Screenshots. Personal pictures are never deleted automatically; remove them from Files or Photos."},
    {"key": "search_history", "label": "Search history", "category": "history", "clearable": False,
     "description": "Not stored. Desktop search queries are not saved."},
    {"key": "wallpaper_history", "label": "Wallpaper history", "category": "history", "clearable": False,
     "description": "Not stored. Only the current wallpaper setting is kept."},
    {"key": "app_usage", "label": "Application usage history", "category": "history", "clearable": False,
     "description": "Not stored. LuminaOS does not record which applications you open."},
]

NOT_ENFORCEABLE = [
    {"feature": "Per-application camera, microphone and location permissions",
     "reason": "Native X11/GTK applications are not sandboxed by LuminaOS; X11 has no per-application permission layer. Showing a switch here would be a control the system cannot enforce.",
     "alternative": "Use Flatpak apps for sandboxed permissions (managed by Flatpak/Store), and disable hardware in firmware when not needed."},
    {"feature": "Blocking background activity of arbitrary native applications",
     "reason": "Cannot be enforced without an application sandbox.",
     "alternative": "Use Settings > Apps > Startup to disable autostart entries and Task Manager to stop processes."},
    {"feature": "Cloud account or sync controls",
     "reason": "LuminaOS has no mandatory cloud account and no built-in cloud sync, so there is nothing to configure.",
     "alternative": "The optional AI Assistant only sends messages you explicitly submit; remove its key in the AI app at any time."},
]

_SETTING_FOR_TRACE = {
    "clipboard": "privacyClipboard",
    "thumbnails": "privacyThumbnails",
}


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[privacy] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


def _read_json_file(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as e:
        _log("could not read %s" % path, e)
        return default


def _count_lines(path):
    try:
        with open(path, "rb") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0


def _dir_stats(path):
    count = 0
    size = 0
    try:
        for dp, _dn, fn in os.walk(path):
            for name in fn:
                count += 1
                try:
                    size += os.path.getsize(os.path.join(dp, name))
                except OSError:
                    pass
    except OSError as e:
        _log("could not scan directory %s" % path, e)
    return count, size


def _file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _trace_state(key, home, cache, conf):
    """Return (exists, count, size, where, note) for a trace key."""
    xbel = os.path.join(home, ".local", "share", "recently-used.xbel")
    clip = os.path.join(cache, "clipboard", "history")
    notif = os.path.join(conf, "notifications.json")
    drafts = os.path.join(conf, "drafts.json")
    thumbs = os.path.join(cache, "thumbs")
    wallprev = os.path.join(cache, "wallpreviews")
    store_hist = os.path.join(cache, "store-history.json")
    upd_hist = os.path.join(cache, "update-history.json")
    audit = os.path.join(cache, "audit.log")
    crash1 = os.path.join(home, ".cache", "lumina-shell-crash.log")
    crash2 = os.path.join(home, ".cache", "lumina-shell.log")
    shots = os.path.join(home, "Pictures", "Screenshots")

    if key == "recent_files":
        try:
            with open(xbel, encoding="utf-8", errors="replace") as f:
                txt = f.read()
            n = txt.count("<bookmark ")
        except FileNotFoundError:
            n = 0
        except OSError as e:
            _log("could not read recent documents list %s" % xbel, e)
            n = 0
        return (n > 0, n, _file_size(xbel), "~/.local/share/recently-used.xbel", "Stored by GTK recent-files manager")
    if key == "clipboard":
        n = _count_lines(clip)
        return (n > 0, n, _file_size(clip), "~/.cache/lumina/clipboard/history", "Mode 0600; recording can be turned off below")
    if key == "notifications":
        data = _read_json_file(notif, None)
        n = len(data) if isinstance(data, list) else 0
        return (n > 0, n, _file_size(notif), "~/.config/lumina/notifications.json", "")
    if key == "drafts":
        data = _read_json_file(drafts, None)
        n = len(data) if isinstance(data, (list, dict)) else 0
        return (n > 0, n, _file_size(drafts), "~/.config/lumina/drafts.json", "Unsaved work — save documents before clearing")
    if key == "thumbnails":
        c1, s1 = _dir_stats(thumbs)
        c2, s2 = _dir_stats(wallprev)
        return (c1 + c2 > 0, c1 + c2, s1 + s2, "~/.cache/lumina/thumbs, ~/.cache/lumina/wallpreviews", "Can be disabled below")
    if key == "store_history":
        data = _read_json_file(store_hist, None)
        n = len(data) if isinstance(data, list) else 0
        return (n > 0, n, _file_size(store_hist), "~/.cache/lumina/store-history.json", "")
    if key == "update_history":
        data = _read_json_file(upd_hist, None)
        n = len(data) if isinstance(data, list) else 0
        return (n > 0, n, _file_size(upd_hist), "~/.cache/lumina/update-history.json", "Recovery journal is kept so interrupted updates can still be repaired")
    if key == "diagnostics_exports":
        files = glob.glob(os.path.join(home, "lumina-diagnostics-*.json"))
        return (bool(files), len(files), sum(_file_size(f) for f in files), "~/lumina-diagnostics-*.json", "")
    if key == "audit_log":
        files = [audit, audit + ".1"]
        n = sum(_count_lines(f) for f in files)
        return (n > 0, n, sum(_file_size(f) for f in files), "~/.cache/lumina/audit.log", "No request bodies or passwords are logged")
    if key == "crash_logs":
        files = [crash1, crash2]
        n = sum(1 for f in files if os.path.isfile(f))
        return (n > 0, n, sum(_file_size(f) for f in files), "~/.cache/lumina-shell.log, ~/.cache/lumina-shell-crash.log", "")
    if key == "screenshots":
        try:
            files = [f for f in os.listdir(shots) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
        except OSError:
            files = []
        return (bool(files), len(files), sum(_file_size(os.path.join(shots, f)) for f in files),
                "~/Pictures/Screenshots", "Personal pictures — delete from Files or Photos")
    # Not stored traces
    return (False, 0, 0, "", "Not stored")


def build_report(home, cache, conf, settings=None):
    settings = settings if isinstance(settings, dict) else {}
    items = []
    for t in TRACES:
        exists, count, size, where, note = _trace_state(t["key"], home, cache, conf)
        enabled = None
        setting_key = _SETTING_FOR_TRACE.get(t["key"])
        if setting_key:
            enabled = bool(settings.get(setting_key, True))
        items.append({
            "key": t["key"], "label": t["label"], "category": t["category"],
            "description": t["description"], "where": where, "exists": exists,
            "count": count, "size": size, "clearable": t["clearable"],
            "enabled": enabled, "settingKey": setting_key, "note": note,
        })
    return {
        "ok": True,
        "items": items,
        "notEnforceable": NOT_ENFORCEABLE,
        "controls": [
            {"key": "privacyClipboard", "label": "Record clipboard history",
             "description": "When off, copied text is not added to history (existing history stays until you clear it).", "default": True},
            {"key": "privacyThumbnails", "label": "Generate file and wallpaper previews",
             "description": "When off, picture thumbnails and blurred wallpaper previews are not generated.", "default": True},
            {"key": "privacyDiagnostics", "label": "Include logs in diagnostics exports",
             "description": "When off (default), exported diagnostics omit audit and shell logs.", "default": False},
        ],
        "policy": "Only controls LuminaOS can enforce are shown as switches. Unenforceable controls are listed for transparency, never faked.",
    }


def _write_empty(path, content, mode=0o600):
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".tmp-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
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


def clear_trace(key, home, cache, conf, callbacks=None):
    """Clear one whitelisted trace. Returns {ok, key, message} or {ok: False, error}."""
    callbacks = callbacks or {}
    trace = next((t for t in TRACES if t["key"] == key), None)
    if trace is None:
        return {"ok": False, "error": "Unknown privacy item"}
    if not trace["clearable"]:
        return {"ok": False, "error": "This item cannot be cleared automatically: " + trace["description"]}
    try:
        if key == "recent_files":
            xbel = os.path.join(home, ".local", "share", "recently-used.xbel")
            try:
                os.unlink(xbel)
            except FileNotFoundError:
                pass
            msg = "Recent documents list cleared."
        elif key == "clipboard":
            if callable(callbacks.get("clipboard")):
                callbacks["clipboard"]()
            _write_empty(os.path.join(cache, "clipboard", "history"), "")
            msg = "Clipboard history cleared."
        elif key == "notifications":
            if callable(callbacks.get("notifications")):
                callbacks["notifications"]()
            _write_empty(os.path.join(conf, "notifications.json"), "[]", 0o644)
            msg = "Notification history cleared."
        elif key == "drafts":
            _write_empty(os.path.join(conf, "drafts.json"), "{}", 0o600)
            if callable(callbacks.get("drafts")):
                callbacks["drafts"]()
            msg = "Recovery drafts cleared."
        elif key == "thumbnails":
            for d in (os.path.join(cache, "thumbs"), os.path.join(cache, "wallpreviews")):
                try:
                    shutil.rmtree(d)
                except FileNotFoundError:
                    pass
                except OSError as e:
                    _log("could not clear thumbnail cache %s" % d, e)
                    return {"ok": False, "error": "Could not clear the thumbnail cache: %s" % str(e)[:200]}
                os.makedirs(d, exist_ok=True)
            msg = "Thumbnail and preview cache cleared."
        elif key == "store_history":
            _write_empty(os.path.join(cache, "store-history.json"), "[]")
            msg = "Store history cleared."
        elif key == "update_history":
            _write_empty(os.path.join(cache, "update-history.json"), "[]")
            msg = "Update history cleared (recovery journal kept)."
        elif key == "diagnostics_exports":
            files = glob.glob(os.path.join(home, "lumina-diagnostics-*.json"))
            removed = 0
            failed = 0
            for f in files:
                try:
                    os.unlink(f)
                    removed += 1
                except FileNotFoundError:
                    pass
                except OSError as e:
                    failed += 1
                    _log("could not remove diagnostics export %s" % f, e)
            if failed:
                return {"ok": False, "error": "Could not remove %d of %d diagnostics export(s)" % (failed, len(files))}
            msg = "Removed %d diagnostics export(s)." % removed
        elif key == "audit_log":
            audit = os.path.join(cache, "audit.log")
            _write_empty(audit, "")
            try:
                os.unlink(audit + ".1")
            except FileNotFoundError:
                pass
            except OSError as e:
                _log("could not remove rotated audit log %s.1" % audit, e)
            msg = "Security audit log cleared."
        elif key == "crash_logs":
            failed = []
            for f in (os.path.join(home, ".cache", "lumina-shell-crash.log"),
                      os.path.join(home, ".cache", "lumina-shell.log")):
                try:
                    os.unlink(f)
                except FileNotFoundError:
                    pass
                except OSError as e:
                    failed.append(f)
                    _log("could not remove shell log %s" % f, e)
            if failed:
                return {"ok": False, "error": "Could not remove %d shell log(s)" % len(failed)}
            msg = "Shell logs and crash reports cleared."
        else:
            return {"ok": False, "error": "Unsupported privacy item"}
        return {"ok": True, "key": key, "message": msg}
    except Exception as e:
        return {"ok": False, "error": "Could not clear %s: %s" % (trace["label"], e)}
