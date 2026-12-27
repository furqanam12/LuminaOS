"""Lumina Spaces — activity-based workspace profiles (Master Plan section 30).

Spaces are ORGANIZATIONAL PROFILES, not security boundaries. They remember
wallpaper, pinned applications, notification preferences, performance profile
and workspace layout. Isolation requires a much stronger boundary than saved
window positions, so nothing here claims security separation.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time

POLICY_NOTE = ("Spaces are organizational profiles, not security environments: saved positions, "
               "wallpapers and pinned apps do not isolate documents, accounts or processes.")

DEFAULT_SPACES = {
    "personal": {
        "id": "personal", "name": "Personal", "icon": "home",
        "description": "Browser, photos, music and personal folders.",
        "wallpaper": "aurora.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-files.desktop", "firefox-esr.desktop", "lumina-photos.desktop", "lumina-store.desktop"],
        "focus": False, "workspace": 0, "notifications": "normal",
    },
    "work": {
        "id": "work", "name": "Work", "icon": "bag",
        "description": "Documents, mail and meetings.",
        "wallpaper": "breeze.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-files.desktop", "thunderbird.desktop", "libreoffice-writer.desktop"],
        "focus": False, "workspace": 1, "notifications": "normal",
    },
    "study": {
        "id": "study", "name": "Study", "icon": "filetext",
        "description": "Document viewer, calculator, notes and focus mode.",
        "wallpaper": "aurora.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-notepad.desktop", "lumina-calculator.desktop", "evince.desktop"],
        "focus": True, "workspace": 2, "notifications": "quiet",
    },
    "development": {
        "id": "development", "name": "Development", "icon": "terminal",
        "description": "Terminal, editor, project folders and system monitoring.",
        "wallpaper": "breeze.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-terminal.desktop", "lumina-taskmgr.desktop", "lumina-files.desktop"],
        "focus": False, "workspace": 3, "notifications": "normal",
    },
    "creative": {
        "id": "creative", "name": "Creative", "icon": "palette",
        "description": "Image editor, media folders and colour-related settings.",
        "wallpaper": "aurora.jpg", "performancePreset": "balanced",
        "pinned": ["gimp.desktop", "lumina-photos.desktop", "vlc.desktop"],
        "focus": False, "workspace": 0, "notifications": "normal",
    },
    "gaming": {
        "id": "gaming", "name": "Gaming", "icon": "rocket",
        "description": "Game launcher, notification suppression and performance profile.",
        "wallpaper": "breeze.jpg", "performancePreset": "balanced",
        "pinned": ["steam.desktop", "lumina-taskmgr.desktop"],
        "focus": True, "workspace": 2, "notifications": "quiet",
    },
    "presentation": {
        "id": "presentation", "name": "Presentation", "icon": "monitor",
        "description": "Presentation slides, focus mode and minimal interruptions.",
        "wallpaper": "aurora.jpg", "performancePreset": "balanced",
        "pinned": ["libreoffice-impress.desktop", "lumina-notepad.desktop"],
        "focus": True, "workspace": 1, "notifications": "quiet",
    },
}


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[spaces] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


def _path(conf):
    return os.path.join(conf or os.path.join(os.path.expanduser("~"), ".config", "lumina"), "spaces.json")


def _read(conf):
    try:
        with open(_path(conf), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
        _log("spaces file is not a JSON object: %s" % _path(conf))
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        _log("could not read spaces file %s" % _path(conf), e)
    return {"active": "personal", "profiles": {}}


def _write(conf, data):
    p = _path(conf)
    parent = os.path.dirname(p) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(p) + ".tmp-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        if os.name == "posix":
            os.chmod(tmp, 0o600)
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def get_state(conf=None):
    d = _read(conf)
    profiles = dict(DEFAULT_SPACES)
    stored = d.get("profiles") if isinstance(d.get("profiles"), dict) else {}
    for k, v in stored.items():
        if isinstance(v, dict):
            base = dict(profiles.get(k, {}))
            base.update(v)
            base["id"] = k
            profiles[k] = base
    active = d.get("active") if d.get("active") in profiles else "personal"
    return {
        "ok": True,
        "active": active,
        "spaces": list(profiles.values()),
        "policy": POLICY_NOTE,
        "notASecurityBoundary": True,
    }


def activate(space_id, conf=None):
    state = get_state(conf)
    sp = next((s for s in state["spaces"] if s["id"] == str(space_id)), None)
    if not sp:
        return {"ok": False, "error": "Unknown Space"}
    d = _read(conf)
    d["active"] = sp["id"]
    d["lastActivated"] = time.time()
    try:
        _write(conf, d)
    except OSError as e:
        _log("could not save active Space to %s" % _path(conf), e)
        return {"ok": False, "error": "Could not save the Space state: %s" % str(e)[:200]}
    # Return the settings patch that applies this Space's saved environment.
    patch = {
        "wallpaper": sp.get("wallpaper", "aurora.jpg"),
        "pinned": list(sp.get("pinned") or []),
        "focus": bool(sp.get("focus", False)),
        "performancePreset": sp.get("performancePreset", "balanced"),
    }
    return {"ok": True, "space": sp["id"], "settingsPatch": patch,
            "workspace": sp.get("workspace", 0), "policy": POLICY_NOTE}


def save_space(space_id, profile, conf=None):
    space_id = str(space_id or "")
    state = get_state(conf)
    if space_id not in [s["id"] for s in state["spaces"]]:
        return {"ok": False, "error": "Unknown Space"}
    if not isinstance(profile, dict):
        return {"ok": False, "error": "Profile must be an object"}
    allowed = ("name", "description", "wallpaper", "performancePreset", "pinned", "focus", "workspace", "notifications")
    clean = {k: v for k, v in profile.items() if k in allowed}
    if "name" in clean:
        if not isinstance(clean["name"], str) or not clean["name"].strip():
            return {"ok": False, "error": "name must be a non-empty string"}
        clean["name"] = clean["name"].strip()[:40]
    if "description" in clean:
        if not isinstance(clean["description"], str):
            return {"ok": False, "error": "description must be a string"}
        clean["description"] = clean["description"][:200]
    if "wallpaper" in clean:
        if not isinstance(clean["wallpaper"], str) or len(clean["wallpaper"]) > 120:
            return {"ok": False, "error": "wallpaper must be a string of at most 120 characters"}
    if "performancePreset" in clean and clean["performancePreset"] not in ("balanced", "low-power", "custom"):
        return {"ok": False, "error": "performancePreset must be balanced, low-power or custom"}
    if "notifications" in clean and clean["notifications"] not in ("normal", "quiet", "off", "silent"):
        return {"ok": False, "error": "notifications must be normal, quiet, off or silent"}
    if "focus" in clean and not isinstance(clean["focus"], bool):
        return {"ok": False, "error": "focus must be true or false"}
    if "pinned" in clean:
        if not isinstance(clean["pinned"], list) or len(clean["pinned"]) > 50:
            return {"ok": False, "error": "pinned must be a list of at most 50 launchers"}
        if any(not isinstance(x, str) or len(x) > 120 for x in clean["pinned"]):
            return {"ok": False, "error": "pinned entries must be launcher names of at most 120 characters"}
    if "workspace" in clean:
        try:
            clean["workspace"] = max(0, min(15, int(clean["workspace"])))
        except (TypeError, ValueError):
            return {"ok": False, "error": "workspace must be a number"}
    d = _read(conf)
    profiles = d.get("profiles") if isinstance(d.get("profiles"), dict) else {}
    existing = profiles.get(space_id)
    existing = existing if isinstance(existing, dict) else {}
    profiles[space_id] = dict(existing, **clean)
    d["profiles"] = profiles
    try:
        _write(conf, d)
    except OSError as e:
        _log("could not save Space %s to %s" % (space_id, _path(conf)), e)
        return {"ok": False, "error": "Could not save the Space: %s" % str(e)[:200]}
    return {"ok": True, "space": space_id, "saved": clean, "policy": POLICY_NOTE}


def create_space(name, conf=None):
    name = str(name or "").strip()[:40]
    if not name:
        return {"ok": False, "error": "Space name is required"}
    sid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:32] or ("space-" + str(int(time.time()))[-6:])
    state = get_state(conf)
    if sid in [s["id"] for s in state["spaces"]]:
        return {"ok": False, "error": "A Space with that name already exists"}
    entry = dict(DEFAULT_SPACES["personal"], id=sid, name=name, description="Custom Space",
                 workspace=min(15, len(state["spaces"])))
    entry["pinned"] = list(entry.get("pinned") or [])
    d = _read(conf)
    profiles = d.get("profiles") if isinstance(d.get("profiles"), dict) else {}
    profiles[sid] = entry
    d["profiles"] = profiles
    try:
        _write(conf, d)
    except OSError as e:
        _log("could not create Space %s in %s" % (sid, _path(conf)), e)
        return {"ok": False, "error": "Could not save the new Space: %s" % str(e)[:200]}
    return {"ok": True, "space": sid, "entry": entry, "policy": POLICY_NOTE}


def delete_space(space_id, conf=None):
    space_id = str(space_id or "")
    if space_id in DEFAULT_SPACES:
        return {"ok": False, "error": "Built-in Spaces cannot be deleted"}
    state = get_state(conf)
    if space_id not in [s["id"] for s in state["spaces"]]:
        return {"ok": False, "error": "Unknown Space"}
    d = _read(conf)
    profiles = d.get("profiles") if isinstance(d.get("profiles"), dict) else {}
    profiles.pop(space_id, None)
    if d.get("active") == space_id:
        d["active"] = "personal"
    d["profiles"] = profiles
    try:
        _write(conf, d)
    except OSError as e:
        _log("could not delete Space %s from %s" % (space_id, _path(conf)), e)
        return {"ok": False, "error": "Could not delete the Space: %s" % str(e)[:200]}
    return {"ok": True, "deleted": space_id}
