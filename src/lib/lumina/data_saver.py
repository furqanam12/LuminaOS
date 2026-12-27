"""Data Saver / low-bandwidth operating mode (Master Plan section 42).

Data Saver pauses LuminaOS's only automatic background download — the daily
update timer (lumina-auto-updates.timer) — so a metered or slow connection is
not used without the user asking. Security updates stay visible and can be
checked and installed at any time from Update Centre.
"""
from __future__ import annotations

import sys

AUTO_UPDATE_TIMER = "lumina-auto-updates.timer"

CONTROLS = (
    {"key": "dataSaver", "label": "Data Saver mode", "default": False,
     "description": "Pause automatic daily updates to save data."},
)


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[data_saver] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


def shutil_which(name):
    import shutil
    return shutil.which(name)


def metered_interfaces(sh_fn=None):
    """Read NetworkManager's metered flags, or return None when unknown."""
    if sh_fn is None:
        if not shutil_which("nmcli"):
            return None
        import subprocess
        def sh_fn(cmd, timeout=5, inp=None):
            return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    try:
        out = sh_fn(["nmcli", "-t", "-f", "DEVICE,METERED,TYPE", "device", "status"], 5)
    except Exception as e:
        _log("nmcli metered-status query failed", e)
        return None
    if isinstance(out, bytes):
        out = out.decode("utf-8", "replace")
    items = []
    for line in (out or "").splitlines():
        p = line.split(":")
        if len(p) >= 2:
            items.append({"device": p[0], "metered": p[1].lower() == "yes", "type": p[2] if len(p) > 2 else ""})
    return items


def traffic_counters(proc_net="/proc/net/dev"):
    """Read interface byte counters from /proc/net/dev (independent of the API)."""
    out = {}
    try:
        with open(proc_net, encoding="utf-8") as f:
            lines = f.read().splitlines()[2:]
        for line in lines:
            if ":" not in line:
                continue
            name, rest = line.split(":", 1)
            if name.strip() == "lo":
                continue
            p = rest.split()
            if len(p) >= 9:
                out[name.strip()] = {"rxBytes": int(p[0]), "txBytes": int(p[8])}
    except (OSError, ValueError):
        return {"ok": False, "interfaces": {}, "note": "Network byte counters are not available on this host"}
    return {"ok": True, "interfaces": out, "source": proc_net}


def timer_state(timer_fn=None):
    """Return systemd's is-enabled state for the daily update timer, or "" if unknown."""
    if timer_fn is None:
        if not shutil_which("systemctl"):
            return ""
        import subprocess
        def timer_fn():
            return subprocess.run(["systemctl", "is-enabled", AUTO_UPDATE_TIMER],
                                  capture_output=True, text=True, timeout=5).stdout.strip()
    try:
        out = timer_fn()
    except Exception as e:
        _log("systemctl is-enabled query failed", e)
        return ""
    if isinstance(out, bytes):
        out = out.decode("utf-8", "replace")
    lines = (out or "").strip().splitlines()
    return lines[0].strip() if lines else ""


def _run_helper(args, run_fn):
    if run_fn is None:
        return 1, ""
    try:
        rc, out = run_fn(args)
        return int(rc), str(out or "").strip()
    except Exception as e:
        _log("privileged helper failed", e)
        return 1, ""


def _needs_admin(out):
    low = (out or "").lower()
    return (not low) or ("dismissed" in low) or ("not authorized" in low) or ("authentication" in low)


def set_data_saver(enabled, settings=None, timer_fn=None, run_fn=None):
    """Turn Data Saver on or off, pausing or restoring the daily update timer.

    Returns {"ok": True, "settings": {...}} with the settings to persist, or
    {"ok": False, "error": "pause_failed"|"resume_failed", "detail": "..."}.
    """
    settings = settings if isinstance(settings, dict) else {}
    enabled = bool(enabled)
    timer = timer_state(timer_fn)
    patch = {"dataSaver": enabled}
    if enabled:
        if timer == "enabled":
            rc, out = _run_helper(["auto-updates-disable"], run_fn)
            if rc != 0 or timer_state(timer_fn) == "enabled":
                return {"ok": False, "error": "pause_failed", "detail": "" if _needs_admin(out) else out[:200]}
            patch["dsPausedAutoUpdates"] = True
        else:
            patch["dsPausedAutoUpdates"] = False
    else:
        if settings.get("dsPausedAutoUpdates") and timer != "enabled":
            rc, out = _run_helper(["auto-updates-enable"], run_fn)
            if rc != 0 or timer_state(timer_fn) != "enabled":
                return {"ok": False, "error": "resume_failed", "detail": "" if _needs_admin(out) else out[:200]}
        patch["dsPausedAutoUpdates"] = False
    return {"ok": True, "settings": patch}


def report(settings=None, sh_fn=None, security_updates=None, timer_fn=None):
    settings = settings if isinstance(settings, dict) else {}
    ifaces = metered_interfaces(sh_fn)
    known = ifaces is not None
    ifaces = ifaces or []
    metered = any(i.get("metered") for i in ifaces) if known else None
    timer = timer_state(timer_fn)
    timer_enabled = timer == "enabled"
    enabled = bool(settings.get("dataSaver", False))
    return {
        "ok": True,
        "enabled": enabled,
        "metered": metered,
        "meteredKnown": known,
        "interfaces": ifaces,
        "controls": [dict(c, enabled=bool(settings.get(c["key"], c["default"]))) for c in CONTROLS],
        "traffic": traffic_counters(),
        "autoUpdates": {
            "timer": timer,
            "enabled": timer_enabled,
            "pausedByDataSaver": enabled and bool(settings.get("dsPausedAutoUpdates", False)) and not timer_enabled,
        },
        "securityUpdates": {"visible": True, "count": security_updates},
        "policy": ("Data Saver pauses automatic daily updates to save data. Security updates stay visible "
                   "and can be installed at any time."),
        "note": "Metered detection reads NetworkManager (nmcli); if unavailable the state is reported honestly as unknown.",
    }
