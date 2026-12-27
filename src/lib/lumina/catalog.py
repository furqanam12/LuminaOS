"""Store verification records, Compatibility Centre data and hardware certification.

Master Plan sections 35, 38, 40 and Assessment sections 13-15:
- Every Store entry carries a verification record with honest compatibility
  labels. Unknown values stay None/"Unknown" — never fabricated.
- Compatibility labels describe tested environments, not hopes.
- Hardware certification requires 18 fields and 5 levels; "Verified" requires
  actual installation, suspend and battery results ("booting is not verification").
"""
from __future__ import annotations

import glob
import json
import os
import platform
import re
import sys
import tempfile
import time

COMPAT_STATUSES = ("Verified", "Mostly functional", "Partial", "Unknown", "Unsupported")
STORE_COMPAT_LABELS = ("Native Linux", "Verified on LuminaOS", "Flatpak",
                       "Windows compatibility", "Experimental", "Unsupported")
HW_LEVELS = ("Verified", "Compatible", "Limited", "Experimental", "Unsupported")

HW_FIELDS = (
    "manufacturer", "model", "processor", "ram", "graphics", "storage",
    "wireless", "bluetooth", "display", "firmware", "luminaVersion", "kernel",
    "graphicsDriver", "installationResult", "suspendResult", "batteryResult",
    "knownIssues", "testDate",
)


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[catalog] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, (dict, list)) else default
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as e:
        _log("could not read JSON file %s" % path, e)
        return default


def _write_json(path, data):
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".tmp-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        if os.name == "posix":
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ----------------------------------------------------------------- Store verification records
def _infer_publisher(entry):
    name = str(entry.get("name") or "")
    pkg = str(entry.get("pkg") or "")
    if entry.get("kind") == "flatpak":
        return "Flathub community / upstream project"
    known = {
        "firefox-esr": "Mozilla", "thunderbird": "Mozilla", "libreoffice-writer": "The Document Foundation",
        "libreoffice-calc": "The Document Foundation", "libreoffice-impress": "The Document Foundation",
        "vlc": "VideoLAN", "gimp": "GIMP Team", "evince": "GNOME Project",
    }
    return known.get(pkg, "Debian maintainers / upstream project")


def enrich_catalog(cat, conf=None, live=False):
    """Attach a verification record to every Store entry without inventing results."""
    conf = conf or os.path.join(os.path.expanduser("~"), ".config", "lumina")
    overrides = _read_json(os.path.join(conf, "store-verification.json"), {})
    if not isinstance(overrides, dict):
        overrides = {}
    if not isinstance(cat, dict):
        cat = {}
    out = dict(cat)
    apps = []
    for a in cat.get("apps") or []:
        if not isinstance(a, dict):
            continue
        e = dict(a)
        kind = e.get("kind") or "apt"
        app_id = e.get("id")
        rec = overrides.get(app_id, {}) if isinstance(app_id, str) and isinstance(overrides.get(app_id), dict) else {}
        default_compat = {"apt": "Native Linux", "flatpak": "Flatpak", "android": "Experimental"}.get(kind, "Unknown")
        default_limit = ""
        if kind == "android":
            default_limit = ("Experimental: requires a kernel with binder support, Weston and an installed "
                             "Waydroid image; unavailable in the live session.")
        elif kind == "flatpak":
            default_limit = "Requires Flatpak and the Flathub remote; sandbox permissions are managed by Flatpak."
        e["verification"] = {
            "identifier": e.get("pkg"),
            "publisher": rec.get("publisher") or _infer_publisher(e),
            "source": rec.get("source") or ("Debian 13 signed APT repository" if kind == "apt"
                                            else "Flathub (Flatpak)" if kind == "flatpak"
                                            else "Waydroid community image"),
            "packageType": kind.upper(),
            "architecture": "amd64",
            "installedSize": rec.get("installedSize"),       # None = not measured
            "downloadSize": rec.get("downloadSize"),         # None = not measured
            "license": rec.get("license"),                   # None = not recorded
            "installationStatus": "installed" if e.get("installed") else "available",
            "compatibility": rec.get("compatibility") or default_compat,
            "verificationDate": rec.get("verificationDate"), # None = not yet tested on LuminaOS
            "verified": bool(rec.get("verificationDate") and rec.get("compatibility") == "Verified on LuminaOS"),
            "knownLimitations": rec.get("knownLimitations") or default_limit,
            "noSimulatedProgress": True,
        }
        # Live session cannot run Android/Waydroid
        if kind == "android" and live:
            e["verification"]["compatibility"] = "Unsupported"
            e["verification"]["knownLimitations"] = "Waydroid cannot run in the live ISO session. Install LuminaOS to disk first."
        apps.append(e)
    out["apps"] = apps
    out["verificationPolicy"] = (
        "Compatibility labels describe tested environments. Entries without a verification date "
        "have not been integration-tested on LuminaOS 1.1; unknown sizes and licences stay blank."
    )
    return out


# ----------------------------------------------------------------- Compatibility Centre
def parse_mimeapps(path):
    out = {}
    in_default = False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if s.startswith("[") and s.endswith("]"):
                    in_default = (s.lower() == "[default applications]")
                    continue
                if in_default and "=" in s and not s.startswith("#"):
                    k, v = s.split("=", 1)
                    out[k.strip()] = [x.strip() for x in v.split(";") if x.strip()]
    except FileNotFoundError:
        pass
    except OSError as e:
        _log("could not read MIME associations %s" % path, e)
    return out


def compat_overview(compat, conf=None, live=False):
    compat = compat if isinstance(compat, dict) else {}
    conf = conf or os.path.join(os.path.expanduser("~"), ".config", "lumina")
    profiles = _read_json(os.path.join(conf, "compat-profiles.json"), [])
    if not isinstance(profiles, list):
        profiles = []
    reasons = []
    if live:
        reasons.append("Android (Waydroid) cannot run in the live ISO session.")
    if not compat.get("binder"):
        reasons.append("This kernel does not expose binder (/dev/binder or /proc/filesystems).")
    can_setup = not reasons
    pending = []
    if not compat.get("waydroid"):
        pending.append("Waydroid is not installed (run Compatibility Wizard -> Set up Android).")
    if not compat.get("weston"):
        pending.append("Weston (nested Wayland compositor) is not installed.")
    if compat.get("waydroid") and not compat.get("waydroidImage"):
        pending.append("Android system image is not initialised (run Compatibility Wizard -> Set up Android).")
    ready = can_setup and not pending
    status = {
        "linux": "Verified" if compat.get("apt") else "Unknown",
        "flatpak": "Verified" if compat.get("flatpak") else "Unknown",
        "wine": "Unknown",  # no tested Wine app profiles in 1.1
        "android": "Unsupported" if not can_setup else ("Experimental" if ready else "Unknown"),
    }
    gate = {"supported": can_setup, "canSetup": can_setup, "ready": ready,
            "reasons": reasons, "pending": pending,
            "label": "Experimental" if ready else ("Setup available" if can_setup else "Unsupported")}

    assoc = {}
    for path in ("/usr/share/applications/mimeapps.list", os.path.join(conf, "mimeapps.list")):
        assoc.update(parse_mimeapps(path))
    return {
        "ok": True,
        "statuses": status,
        "statusLegend": [
            {"label": "Verified", "meaning": "Tested with a documented configuration on a named LuminaOS release."},
            {"label": "Mostly functional", "meaning": "Works with minor documented limitations."},
            {"label": "Partial", "meaning": "Important features are unavailable."},
            {"label": "Unknown", "meaning": "Not tested; no compatibility claim is made."},
            {"label": "Unsupported", "meaning": "Known not to operate correctly in this environment."},
        ],
        "profiles": profiles,
        "androidGate": gate,
        "fileAssociations": [{"mime": k, "applications": v} for k, v in sorted(assoc.items())][:200],
        "layers": {k: compat.get(k) for k in ("wine", "wineVersion", "bottles", "proton", "flatpak",
                                              "snap", "appimage", "waydroid", "waydroidImage", "binder",
                                              "weston", "kali", "sessionType")},
        "note": "Compatibility labels describe the tested environment. Unknown means not tested, never 'should work'.",
    }


def add_compat_profile(entry, conf=None):
    conf = conf or os.path.join(os.path.expanduser("~"), ".config", "lumina")
    if not isinstance(entry, dict):
        return {"ok": False, "error": "Profile must be an object"}
    name = str(entry.get("name") or "").strip()[:120]
    status = str(entry.get("status") or "Unknown")
    if not name:
        return {"ok": False, "error": "Application name is required"}
    if status not in COMPAT_STATUSES:
        return {"ok": False, "error": "Invalid status; use one of " + ", ".join(COMPAT_STATUSES)}
    rec = {
        "name": name,
        "status": status,
        "platform": str(entry.get("platform") or "Windows (Wine)")[:60],
        "wineVersion": str(entry.get("wineVersion") or "")[:80],
        "luminaVersion": str(entry.get("luminaVersion") or "1.1")[:40],
        "testedDate": str(entry.get("testedDate") or time.strftime("%Y-%m-%d"))[:20],
        "notes": str(entry.get("notes") or "")[:600],
    }
    path = os.path.join(conf, "compat-profiles.json")
    items = _read_json(path, [])
    if not isinstance(items, list):
        items = []
    items = [x for x in items if not (isinstance(x, dict) and x.get("name") == name)] + [rec]
    try:
        _write_json(path, items[:200])
    except OSError as e:
        _log("could not save compatibility profile to %s" % path, e)
        return {"ok": False, "error": "Could not save the compatibility profile: %s" % str(e)[:200]}
    return {"ok": True, "profile": rec}


def compat_report(compat, conf=None):
    """Export a plain-language compatibility report (no secrets or personal content)."""
    return {
        "format": "lumina-compat-report", "version": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "system": {"os": platform.platform(), "kernel": platform.release(), "arch": platform.machine()},
        "compatibilityCentre": compat_overview(compat, conf),
        "note": "Generated locally; contains installed software and file associations, not personal files or API keys.",
    }


# ----------------------------------------------------------------- Hardware certification database
def _dmi(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            v = f.read().strip()
        return v if v and v not in ("To Be Filled By O.E.M.", "Not Specified", "None") else None
    except OSError:
        return None


def collect_local(conf=None):
    """Auto-collect only facts the machine can honestly report; leave test results blank."""
    return {
        "manufacturer": _dmi("/sys/class/dmi/id/sys_vendor"),
        "model": _dmi("/sys/class/dmi/id/product_name"),
        "processor": None,
        "ram": None, "graphics": None, "storage": None, "wireless": None,
        "bluetooth": None, "display": None, "firmware": _dmi("/sys/class/dmi/id/bios_version"),
        "luminaVersion": "1.1", "kernel": platform.release(),
        "graphicsDriver": None, "installationResult": "", "suspendResult": "",
        "batteryResult": "", "knownIssues": "", "testDate": time.strftime("%Y-%m-%d"),
    }


def collect_local_facts(conf=None):
    rec = collect_local(conf)
    try:
        with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.lower().startswith("model name") and ":" in line:
                    rec["processor"] = line.split(":", 1)[1].strip()
                    break
    except OSError:
        rec["processor"] = None
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    rec["ram"] = "%d MiB" % (kb // 1024)
                    break
    except FileNotFoundError:
        pass
    except (OSError, ValueError, IndexError) as e:
        _log("could not read RAM size from /proc/meminfo", e)
    return rec


def load_hw_db(conf=None):
    conf = conf or os.path.join(os.path.expanduser("~"), ".config", "lumina")
    records = _read_json(os.path.join(conf, "hardware-certification.json"), [])
    if not isinstance(records, list):
        records = []
    return {
        "ok": True,
        "fields": list(HW_FIELDS),
        "levels": list(HW_LEVELS),
        "records": records,
        "collectedLocal": collect_local_facts(conf),
        "policy": ("Booting is not verification. 'Verified' requires recorded installation, suspend and "
                   "battery results (or 'N/A (desktop)' for battery) on a named LuminaOS release."),
        "note": "No physical hardware is certified yet." if not records else "%d device record(s)." % len(records),
    }


def validate_hw_record(rec, local=None):
    if not isinstance(rec, dict):
        return {"ok": False, "error": "Record must be an object"}
    missing = [f for f in HW_FIELDS if f not in rec or rec[f] in (None, "")]
    if missing:
        return {"ok": False, "error": "Missing required certification fields: " + ", ".join(missing)}
    level = rec.get("certificationLevel") or rec.get("level")
    if level not in HW_LEVELS:
        return {"ok": False, "error": "Invalid certification level; use one of " + ", ".join(HW_LEVELS)}
    if level == "Verified":
        inst = str(rec.get("installationResult") or "").strip().lower()
        susp = str(rec.get("suspendResult") or "").strip().lower()
        batt = str(rec.get("batteryResult") or "").strip().lower()
        if not inst or not susp or not batt:
            return {"ok": False, "error": "Verified requires installationResult, suspendResult and batteryResult (use 'N/A (desktop)' where applicable)"}
        if "pass" not in inst and "success" not in inst and "ok" not in inst:
            return {"ok": False, "error": "Verified requires a recorded successful installation result"}
    out = {k: str(rec[k])[:300] for k in HW_FIELDS}
    out["certificationLevel"] = level
    return {"ok": True, "record": out}


def add_hw_record(rec, conf=None):
    v = validate_hw_record(rec)
    if not v["ok"]:
        return v
    conf = conf or os.path.join(os.path.expanduser("~"), ".config", "lumina")
    path = os.path.join(conf, "hardware-certification.json")
    items = _read_json(path, [])
    if not isinstance(items, list):
        items = []
    r = v["record"]
    items = [x for x in items if not (isinstance(x, dict) and x.get("manufacturer") == r["manufacturer"]
                                      and x.get("model") == r["model"])] + [r]
    try:
        _write_json(path, items[:500])
    except OSError as e:
        _log("could not save hardware certification record to %s" % path, e)
        return {"ok": False, "error": "Could not save the hardware record: %s" % str(e)[:200]}
    return {"ok": True, "record": r, "count": len(items)}
