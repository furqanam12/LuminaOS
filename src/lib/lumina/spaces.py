"""Lumina Spaces — saved desktop profiles (Master Plan section 30).

A Space remembers the wallpaper, pinned applications, focus mode and
performance preset. Activating a Space applies that profile to the desktop
through the settings API; it does not isolate documents, accounts or processes.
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

PROFILE_KEYS = ("name", "description", "wallpaper", "performancePreset", "pinned", "focus",
                "transparency", "dockMagnify", "perfShadows", "powerMotionCap")
SNAPSHOT_KEYS = ("wallpaper", "pinned", "focus", "performancePreset",
                 "transparency", "dockMagnify", "perfShadows", "powerMotionCap")
MOTION_CAPS = ("full", "subtle", "off")

DEFAULT_SPACES = {
    "personal": {
        "id": "personal", "name": "Personal", "icon": "home",
        "description": "Browser, photos, music and personal folders.",
        "wallpaper": "aurora.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-files.desktop", "firefox-esr.desktop", "lumina-photos.desktop", "lumina-store.desktop"],
        "focus": False,
    },
    "work": {
        "id": "work", "name": "Work", "icon": "bag",
        "description": "Documents, mail and meetings.",
        "wallpaper": "clearwater.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-files.desktop", "thunderbird.desktop", "libreoffice-writer.desktop"],
        "focus": False,
    },
    "study": {
        "id": "study", "name": "Study", "icon": "filetext",
        "description": "Notes, calculator, documents and focus mode.",
        "wallpaper": "dunes.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-notepad.desktop", "lumina-calculator.desktop", "org.gnome.Evince.desktop"],
        "focus": True,
    },
    "development": {
        "id": "development", "name": "Development", "icon": "terminal",
        "description": "Terminal, system monitor and files.",
        "wallpaper": "kirkjufell.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-terminal.desktop", "lumina-taskmgr.desktop", "lumina-files.desktop"],
        "focus": False,
    },
    "creative": {
        "id": "creative", "name": "Creative", "icon": "palette",
        "description": "Image editor, photos and media player.",
        "wallpaper": "northern-lights.jpg", "performancePreset": "balanced",
        "pinned": ["gimp.desktop", "lumina-photos.desktop", "vlc.desktop"],
        "focus": False,
    },
    "gaming": {
        "id": "gaming", "name": "Gaming", "icon": "rocket",
        "description": "Store, system monitor and focus mode.",
        "wallpaper": "alpine-lakes.jpg", "performancePreset": "balanced",
        "pinned": ["lumina-store.desktop", "lumina-taskmgr.desktop"],
        "focus": True,
    },
    "presentation": {
        "id": "presentation", "name": "Presentation", "icon": "monitor",
        "description": "Slides, notes, focus mode and a low-power profile.",
        "wallpaper": "loch-reflection.jpg", "performancePreset": "low-power",
        "pinned": ["libreoffice-impress.desktop", "lumina-notepad.desktop"],
        "focus": True,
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


def _clean_profile(profile):
    """Keep only the fields a Space can store."""
    if not isinstance(profile, dict):
        return {}
    return {k: v for k, v in profile.items() if k in PROFILE_KEYS}


def _copy_pinned(entry):
    if isinstance(entry.get("pinned"), list):
        entry["pinned"] = list(entry["pinned"])
    return entry


def get_state(conf=None):
    d = _read(conf)
    profiles = {k: _copy_pinned(dict(v)) for k, v in DEFAULT_SPACES.items()}
    stored = d.get("profiles") if isinstance(d.get("profiles"), dict) else {}
    for k, v in stored.items():
        if isinstance(v, dict):
            base = dict(profiles.get(k, {}))
            base.update(_clean_profile(v))
            base["id"] = k
            profiles[k] = _copy_pinned(base)
    active = d.get("active") if d.get("active") in profiles else "personal"
    spaces = []
    for sid, sp in profiles.items():
        entry = dict(sp)
        entry["builtin"] = sid in DEFAULT_SPACES
        spaces.append(entry)
    prev = d.get("previous")
    previous = None
    if isinstance(prev, dict) and isinstance(prev.get("settings"), dict):
        previous = {"active": prev.get("active") if prev.get("active") in profiles else None,
                    "settings": dict(prev["settings"])}
    return {
        "ok": True,
        "active": active,
        "spaces": spaces,
        "previous": previous,
        "policy": POLICY_NOTE,
        "notASecurityBoundary": True,
    }


def _patch(sp):
    """The settings patch that applies a Space's saved desktop."""
    patch = {
        "wallpaper": sp.get("wallpaper", "aurora.jpg"),
        "pinned": list(sp.get("pinned") or []),
        "focus": bool(sp.get("focus", False)),
        "focusUntil": 0,
        "performancePreset": sp.get("performancePreset", "balanced"),
    }
    for key in ("transparency", "dockMagnify", "perfShadows"):
        if isinstance(sp.get(key), bool):
            patch[key] = sp[key]
    if sp.get("powerMotionCap") in MOTION_CAPS:
        patch["powerMotionCap"] = sp["powerMotionCap"]
    return patch


def desktop_snapshot(settings, active=None):
    """The desktop fields a Space can restore, taken from a settings dict."""
    s = settings if isinstance(settings, dict) else {}
    snap = {k: s[k] for k in SNAPSHOT_KEYS if k in s}
    if isinstance(snap.get("pinned"), list):
        snap["pinned"] = list(snap["pinned"])
    return {"active": active, "settings": snap}


def plan_activate(space_id, conf=None):
    """Work out what activating a Space would change without saving anything."""
    state = get_state(conf)
    sp = next((s for s in state["spaces"] if s["id"] == str(space_id)), None)
    if not sp:
        return {"ok": False, "error": "Unknown Space"}
    return {"ok": True, "space": sp["id"], "settingsPatch": _patch(sp), "policy": POLICY_NOTE}


def commit_activate(plan, conf=None, previous=None):
    d = _read(conf)
    d["active"] = plan["space"]
    d["lastActivated"] = time.time()
    if isinstance(previous, dict) and isinstance(previous.get("settings"), dict):
        d["previous"] = {"active": previous.get("active"), "settings": dict(previous["settings"])}
    try:
        _write(conf, d)
    except OSError as e:
        _log("could not save active Space to %s" % _path(conf), e)
        return {"ok": False, "error": "Could not save the Space state: %s" % str(e)[:200]}
    return {"ok": True, "space": plan["space"], "settingsPatch": plan["settingsPatch"], "policy": POLICY_NOTE}


def activate(space_id, conf=None, previous=None):
    plan = plan_activate(space_id, conf)
    if not plan.get("ok"):
        return plan
    return commit_activate(plan, conf, previous)


def plan_restore(conf=None):
    """Work out the settings patch that brings back the previous desktop."""
    d = _read(conf)
    prev = d.get("previous")
    if not isinstance(prev, dict) or not isinstance(prev.get("settings"), dict):
        return {"ok": False, "error": "No previous desktop to restore"}
    state = get_state(conf)
    active = prev.get("active") if prev.get("active") in [s["id"] for s in state["spaces"]] else "personal"
    patch = dict(prev["settings"])
    if isinstance(patch.get("pinned"), list):
        patch["pinned"] = list(patch["pinned"])
    patch["focusUntil"] = 0
    return {"ok": True, "active": active, "settingsPatch": patch}


def commit_restore(plan, conf=None):
    d = _read(conf)
    d["active"] = plan["active"]
    d.pop("previous", None)
    try:
        _write(conf, d)
    except OSError as e:
        _log("could not restore the previous desktop in %s" % _path(conf), e)
        return {"ok": False, "error": "Could not save the Space state: %s" % str(e)[:200]}
    return {"ok": True, "active": plan["active"], "settingsPatch": plan["settingsPatch"]}


def restore_previous(conf=None):
    plan = plan_restore(conf)
    if not plan.get("ok"):
        return plan
    return commit_restore(plan, conf)


def save_space(space_id, profile, conf=None):
    space_id = str(space_id or "")
    state = get_state(conf)
    if space_id not in [s["id"] for s in state["spaces"]]:
        return {"ok": False, "error": "Unknown Space"}
    if not isinstance(profile, dict):
        return {"ok": False, "error": "Profile must be an object"}
    clean = _clean_profile(profile)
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
    for key in ("transparency", "dockMagnify", "perfShadows"):
        if key in clean and not isinstance(clean[key], bool):
            return {"ok": False, "error": key + " must be true or false"}
    if "powerMotionCap" in clean and clean["powerMotionCap"] not in MOTION_CAPS:
        return {"ok": False, "error": "powerMotionCap must be full, subtle or off"}
    if "focus" in clean and not isinstance(clean["focus"], bool):
        return {"ok": False, "error": "focus must be true or false"}
    if "pinned" in clean:
        if not isinstance(clean["pinned"], list) or len(clean["pinned"]) > 50:
            return {"ok": False, "error": "pinned must be a list of at most 50 launchers"}
        if any(not isinstance(x, str) or len(x) > 120 for x in clean["pinned"]):
            return {"ok": False, "error": "pinned entries must be launcher names of at most 120 characters"}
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


def create_space(name, conf=None, base=None):
    name = str(name or "").strip()[:40]
    if not name:
        return {"ok": False, "error": "Space name is required"}
    sid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:32] or ("space-" + str(int(time.time()))[-6:])
    state = get_state(conf)
    if sid in [s["id"] for s in state["spaces"]]:
        return {"ok": False, "error": "A Space with that name already exists"}
    entry = dict(DEFAULT_SPACES["personal"], id=sid, name=name, description="", icon="layout")
    entry["pinned"] = list(entry.get("pinned") or [])
    if isinstance(base, dict):
        for key in SNAPSHOT_KEYS:
            if key in base:
                entry[key] = list(base[key]) if key == "pinned" and isinstance(base[key], list) else base[key]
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
    prev = d.get("previous")
    if isinstance(prev, dict) and prev.get("active") == space_id:
        d["previous"] = dict(prev, active="personal")
    d["profiles"] = profiles
    try:
        _write(conf, d)
    except OSError as e:
        _log("could not delete Space %s from %s" % (space_id, _path(conf)), e)
        return {"ok": False, "error": "Could not delete the Space: %s" % str(e)[:200]}
    return {"ok": True, "deleted": space_id}
