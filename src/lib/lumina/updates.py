"""Update Centre backend: honest package update checks and release channels.

Uses APT's own simulation (`apt-get -s --with-new-pkgs upgrade`) and recorded
security list metadata. Never fabricates update counts, sizes or channel
availability.
"""
from __future__ import annotations

import glob
import re
import sys
import threading
import time

CHANNELS = {
    "stable": {
        "id": "stable", "label": "Stable",
        "description": "Signed Debian trixie repositories (main, updates, security).",
        "configured": True,
    },
    "beta": {
        "id": "beta", "label": "Beta",
        "description": "Not configured in 1.1 — select Stable. Beta repositories are not available yet.",
        "configured": False,
    },
    "development": {
        "id": "development", "label": "Development",
        "description": "Not configured in 1.1 — build from the source tree for development testing.",
        "configured": False,
    },
}

_cache = {"t": 0.0, "data": None}
_cache_lock = threading.Lock()
_TTL = 60.0


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[updates] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


def channel_info(settings=None):
    settings = settings if isinstance(settings, dict) else {}
    cur = settings.get("updateChannel", "stable")
    if cur not in CHANNELS:
        cur = "stable"
    return {
        "ok": True,
        "current": cur,
        "channels": list(CHANNELS.values()),
        "note": "Only Stable is backed by configured signed repositories in 1.1; other channels are shown honestly as unconfigured.",
        "dataSaver": bool(settings.get("dataSaver", False)),
        "securityUpdatesAlwaysVisible": True,
    }


def _security_packages():
    """Collect package names present in APT's downloaded security package lists."""
    names = set()
    for path in sorted(glob.glob("/var/lib/apt/lists/*security*_Packages"))[:12]:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith("Package: "):
                        names.add(line[9:].strip())
        except OSError as e:
            _log("could not read APT package list %s" % path, e)
            continue
    return names


def _line_is_security(line):
    """True only when the archive/origin token names a security repository.

    Checking the whole line would mislabel a package whose name or version
    contains "security" (e.g. libsecurity1 from trixie/stable).
    """
    m = re.search(r"\([^)\s]+\s+([^)\s]+)", line)
    return bool(m and "security" in m.group(1).lower())


def _human_size(num):
    try:
        n = float(num)
    except (TypeError, ValueError):
        return None
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0
    return None


def check_updates(sh_fn=None, sh_rc_fn=None, force=False, cache_ttl=_TTL, settings=None):
    """Return pending updates with versions, download size and security flags."""
    settings = settings if isinstance(settings, dict) else {}
    data_saver = bool(settings.get("dataSaver", False))
    now = time.time()
    if not force:
        with _cache_lock:
            if _cache["data"] is not None and now - _cache["t"] < cache_ttl:
                return dict(_cache["data"], cached=True, dataSaver=data_saver)
    if sh_rc_fn is None:
        # Fall back to direct calls when imported as a standalone module
        import subprocess
        def sh_rc_fn(cmd, timeout=20, inp=None):
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return r.returncode, r.stdout.strip() + r.stderr.strip()

    try:
        rc, sim = sh_rc_fn(["apt-get", "-s", "-o", "Debug::NoLocking=1", "--with-new-pkgs", "upgrade"], 60)
    except Exception as e:
        _log("apt-get simulation failed", e)
        with _cache_lock:
            _cache["data"] = None
        return {"ok": False, "error": "Could not check for updates (APT timed out or unavailable). No changes were made.",
                "updates": [], "count": 0, "securityCount": 0, "downloadSize": None,
                "dataSaver": data_saver}
    if rc != 0 or not sim:
        with _cache_lock:
            _cache["data"] = None
        return {"ok": False, "error": "Could not check for updates (APT unavailable or offline). No changes were made.",
                "updates": [], "count": 0, "securityCount": 0, "downloadSize": None,
                "dataSaver": data_saver}

    # Lines like: Inst foo [1.2] (1.3 Debian:trixie-security/stable [amd64])
    updates = []
    seen = set()
    for line in sim.splitlines():
        m = re.match(r"^Inst\s+([A-Za-z0-9.+_:-]+)\s+(?:\[([^\]]+)\]\s+)?\(([^)\s]+)", line)
        if not m:
            continue
        name, old, new = m.group(1), m.group(2) or "", m.group(3)
        if name in seen:
            continue
        seen.add(name)
        updates.append({"name": name, "from": old, "to": new, "security": _line_is_security(line)})

    sec_names = _security_packages()
    for u in updates:
        if not u["security"] and u["name"] in sec_names:
            u["security"] = True

    size = None
    m = re.search(r"Need to get ([\d.]+\s*[KMGTP]?B)", sim)
    if m:
        size = m.group(1).strip()
    if size is None:
        # `apt-get -s` never prints the download size; --print-uris does
        # ("Need to get 43.0 MB of archives." plus per-file byte sizes).
        try:
            rc_u, uris = sh_rc_fn(["apt-get", "--print-uris", "-y", "-o", "Debug::NoLocking=1", "--with-new-pkgs", "upgrade"], 60)
        except Exception as e:
            _log("apt-get --print-uris failed", e)
            rc_u, uris = 1, ""
        if rc_u == 0 and uris:
            m = re.search(r"Need to get ([\d.]+\s*[KMGTP]?B)", uris)
            if m:
                size = m.group(1).strip()
            else:
                total = 0
                for line in uris.splitlines():
                    mu = re.match(r"^'[^']+'\s+\S+\s+(\d+)\s+", line.strip())
                    if mu:
                        try:
                            total += int(mu.group(1))
                        except ValueError:
                            pass
                if total > 0:
                    size = _human_size(total)
    if size is None and updates:
        size = "unknown (APT simulation did not report a size)"
    result = {
        "ok": True,
        "updates": updates[:500],
        "count": len(updates),
        "securityCount": sum(1 for u in updates if u["security"]),
        "downloadSize": size,
        "dataSaver": data_saver,
        "checked": now,
        "source": "apt-get -s --with-new-pkgs upgrade",
        "note": "Simulation only; no packages were installed or changed.",
    }
    with _cache_lock:
        _cache.update(t=now, data=result)
    return result
