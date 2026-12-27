"""Data Saver / low-bandwidth operating mode (Master Plan section 42).

Reduces optional traffic on metered or slow connections while keeping security
updates clearly visible. Never silently turns the system into an unpatched one.
"""
from __future__ import annotations

import os
import re
import sys
import time

CONTROLS = (
    {"key": "dataSaver", "label": "Data Saver mode", "default": False,
     "description": "Reduce optional automatic downloads and background network activity."},
    {"key": "dsAutoWallpapers", "label": "Avoid automatic wallpaper downloads", "default": True,
     "description": "Never fetch online wallpapers or slideshow pictures automatically."},
    {"key": "dsCatalogueRefresh", "label": "Restrict optional catalogue refreshes", "default": True,
     "description": "Use the local Store catalogue instead of refreshing remote metadata."},
    {"key": "dsShowUpdateSizes", "label": "Show update download sizes", "default": True,
     "description": "Always display download size before installing updates."},
    {"key": "dsResumableDownloads", "label": "Prefer resumable downloads", "default": True,
     "description": "Use resume-capable transfer tools where supported."},
    {"key": "dsPreferLocalSearch", "label": "Prefer local search results", "default": True,
     "description": "Lumina Lens searches locally first; online results are separate and optional."},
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


def shutil_which(name):
    import shutil
    return shutil.which(name)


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


def report(settings=None, sh_fn=None, security_updates=None):
    settings = settings if isinstance(settings, dict) else {}
    ifaces = metered_interfaces(sh_fn)
    known = ifaces is not None
    ifaces = ifaces or []
    metered = any(i.get("metered") for i in ifaces) if known else None
    return {
        "ok": True,
        "enabled": bool(settings.get("dataSaver", False)),
        "metered": metered,
        "meteredKnown": known,
        "interfaces": ifaces,
        "controls": [dict(c, enabled=bool(settings.get(c["key"], c["default"]))) for c in CONTROLS],
        "traffic": traffic_counters(),
        "securityUpdates": {"visible": True, "count": security_updates},
        "policy": ("Data Saver reduces optional traffic only. Security-critical updates remain clearly "
                   "visible and are never indefinitely suppressed."),
        "note": "Metered detection reads NetworkManager (nmcli); if unavailable the state is reported honestly as unknown.",
    }
