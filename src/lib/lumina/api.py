"""LuminaOS system API.

A small HTTP + Server-Sent-Events hub that the shell UI and every Lumina app
talk to.  Runs inside the lumina-shell process on 127.0.0.1:7700.
"""
import json, os, sys, time, threading, queue, subprocess, shutil, mimetypes, re, glob, pwd, socket, shlex, zipfile, tarfile, hashlib
import urllib.parse, configparser, ctypes, ctypes.util, signal, uuid, html, hmac, secrets, base64, functools
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# Single import path for sibling modules: always resolve them through the
# `lumina` package so there is exactly one module object per sibling (ops,
# backup, ...) however api.py was launched.  The old try/except fallback could
# import the same file twice (`lumina.ops` and top-level `ops`) when the
# package import failed part-way or the module was loaded directly.
_here = (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
         else os.path.join(os.getcwd(), "src", "lib", "lumina"))
_pkg_root = os.path.dirname(_here)
if _pkg_root not in sys.path:
    sys.path.insert(0, _pkg_root)
from lumina import ops as _ops_mod, ai_service as _ai, backup as _backup, privacy as _privacy, live_policy as _live_policy, lifecycle as _lifecycle, display_backend as _display, rescue as _rescue, updates as _updates, catalog as _catalog, spaces as _spaces, lens as _lens, data_saver as _ds, i18n as _i18n

# ----------------------------------------------------------------- lock ordering
# Fixed acquisition order (outer -> inner); never acquire in the reverse order:
#   OPS.lock (ops.py OperationManager RLock) -> Hub.lock -> leaf locks
# Leaf locks (never nested with each other, never call HUB.emit / OPS.* while
# held): _settings_lock, _shadow_lock, _notif_lock, _stats_lock,
# _history_lock, _drafts_lock, _wall_cache_lock, _rate_lock, _AUDIT_LOCK,
# BoundedThreadingHTTPServer._stats_lock.
# Rules:
#   * OPS.lock may call HUB.emit (ops.py emits while holding its RLock), so
#     OPS.lock is always acquired before Hub.lock; nothing may call OPS.*
#     while holding Hub.lock or any api.py lock.
#   * Hub.lock is a leaf: hooks run after it is released.
#   * Release an api.py lock before emitting or calling another lock-taking
#     helper (set_settings, notify and notifications/clear already do this).

import psutil

ROOT = os.environ.get("LUMINA_ROOT", "/usr/share/lumina")
UI = os.path.join(ROOT, "ui")
HOME = os.path.expanduser("~")
CONF_DIR = os.path.join(HOME, ".config", "lumina")
CACHE = os.path.join(HOME, ".cache", "lumina")
SETTINGS_FILE = os.path.join(CONF_DIR, "settings.json")
SETTINGS_REV_FILE = os.path.join(CONF_DIR, "settings-revisions.json")
REVISION_MAX = 20
NOTIF_FILE = os.path.join(CONF_DIR, "notifications.json")
SETUP_DONE = os.path.join(CONF_DIR, "setup-complete")
os.makedirs(CONF_DIR, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)

DEFAULTS = {
    "theme": "dark",            # dark | light
    "accent": "#ff375f",
    "wallpaper": "aurora.jpg",
    "reduceMotion": False,
    "motionLevel": "full",      # full | subtle | off
    "transparency": True,
    "lockOnStartup": False,     # opt-in: ask the trusted session locker to lock after sign-in
    "dockSize": 44,
    "dockMagnify": True,
    "clock24": True,
    "notifications": True,       # master switch: show notifications at all
    "sounds": True,              # play a chime for non-silent notifications
    "focus": False,
    "focusUntil": 0,
    "quietStart": "",
    "quietEnd": "",
    "notificationRules": {},
    "widgets": True,            # desktop widgets: clock, system, calendar, quick notes
    "pinned": ["lumina-files.desktop", "firefox-esr.desktop", "lumina-store.desktop", "lumina-notepad.desktop",
               "lumina-calculator.desktop", "lumina-taskmgr.desktop", "lumina-settings.desktop"],
    "startPinned": ["lumina-files.desktop", "lumina-store.desktop", "lumina-notepad.desktop",
                    "lumina-calculator.desktop", "lumina-settings.desktop", "lumina-taskmgr.desktop",
                    "firefox-esr.desktop", "lumina-terminal.desktop", "lumina-snip.desktop",
                    "lumina-photos.desktop", "lumina-welcome.desktop", "lumina-about.desktop"],
    "brightness": 100,
    "displayOutput": "",         # persisted xrandr output name
    "displayMode": "",           # persisted xrandr mode (e.g. 1920x1080)
    "keyboardLayout": "us",      # us | us,pk | pk
    "pointer": 0,                # pointer speed -10..10 (persisted)
    "touchpadTap": True,         # tap-to-click on touchpads
    "touchpadNaturalScroll": False,
    "touchpadDwt": True,         # disable touchpad while typing
    "touchpadScrollMethod": "twofinger",  # twofinger | edge | both
    "nightLight": False,
    "blank": 0,                  # seconds of idle before the screen blanks (0 = never)
    "uiScale": 100,
    "highContrast": False,
    "strongFocus": False,
    "screenReader": False,      # launch Orca and keep the AT-SPI bridge enabled
    "performancePreset": "custom",
    "powerMotionCap": "full",    # full | subtle | off — power profile motion cap (never changes saved accessibility motion)
    "perfShadows": True,
    "language": "en",            # en | ur (Urdu renders right-to-left)
    "toastPosition": "right",   # right | left — where notification banners appear (RTL Urdu uses left)
    # Privacy Centre controls (only controls the system can enforce)
    "privacyClipboard": True,    # record clipboard history (mode 0600)
    "privacyThumbnails": True,   # generate file & wallpaper previews
    "privacyDiagnostics": False, # include audit/shell logs in exported diagnostics
    "backupDir": "",             # optional extra folder scanned for personal backups
    # Lumina Lens privacy (local-first, deterministic)
    "lensHistory": False,        # queries are not stored by default
    "lensContentIndexing": False, # no background content indexing by default
    "lensFileSearch": True,      # bounded filename search respecting permissions
    "lensExcludedDirs": ["~/.cache", "~/.local/share/Trash", ".git", "node_modules", "__pycache__"],
    # Data Saver / low-bandwidth mode (Master Plan section 42)
    "dataSaver": False,
    "dsPausedAutoUpdates": False,  # Data Saver paused the daily update timer; restore it when turned off
}

# Power presets control EFFECT workload only.  The saved accessibility motion
# preference (motionLevel / reduceMotion) is NEVER overwritten by a power
# profile (Master Plan section 39.2, Assessment Journey 4): low-power lowers
# the animation workload through powerMotionCap while the user's accessibility
# choice stays intact when switching back to Balanced.
PERFORMANCE_PRESETS = {
    "balanced": {"transparency": True, "dockMagnify": True, "perfShadows": True, "powerMotionCap": "full"},
    "low-power": {"transparency": False, "dockMagnify": False, "perfShadows": False, "powerMotionCap": "subtle"},
}
BOOL_PERF_KEYS = frozenset(("transparency", "dockMagnify", "perfShadows"))
PERFORMANCE_KEYS = BOOL_PERF_KEYS | {"powerMotionCap"}
MOTION_LEVELS = ("full", "subtle", "off")
_MOTION_RANK = {"off": 0, "subtle": 1, "full": 2}


def _load_revisions():
    data = read_json(SETTINGS_REV_FILE, [])
    if not isinstance(data, list):
        return []
    return [r for r in data if isinstance(r, dict)]


def _current_revision():
    revs = _load_revisions()
    if not revs:
        return 0
    try:
        return int(revs[0].get("rev", 0))
    except (TypeError, ValueError):
        return 0


def _record_revision(prev_saved, changed):
    """Record an atomic, reversible snapshot of the previous saved settings."""
    revs = _load_revisions()
    try:
        prev = int(revs[0].get("rev", 0)) if revs else 0
    except (TypeError, ValueError):
        prev = 0
    rev = prev + 1
    entry = {"rev": rev, "time": time.time(),
             "changed": sorted(str(k) for k in changed),
             "settings": dict(DEFAULTS, **prev_saved)}
    revs.insert(0, entry)
    write_json(SETTINGS_REV_FILE, revs[:REVISION_MAX])
    return rev


def _restore_revision(rev):
    revs = _load_revisions()
    try:
        want = int(rev)
    except (TypeError, ValueError):
        return None
    rec = None
    for r in revs:
        try:
            if int(r.get("rev", -1)) == want:
                rec = r
                break
        except (TypeError, ValueError):
            continue
    if not rec or not isinstance(rec.get("settings"), dict):
        return None
    clean = {k: v for k, v in rec["settings"].items() if k in DEFAULTS}
    return set_settings(clean)


def _effective_motion(s):
    """Attach effective motion fields without altering the saved accessibility choice."""
    saved = s.get("motionLevel") if s.get("motionLevel") in MOTION_LEVELS else ("off" if s.get("reduceMotion") else "full")
    cap = "full"
    if s.get("performancePreset") == "low-power":
        cap = s.get("powerMotionCap") if s.get("powerMotionCap") in MOTION_LEVELS else "subtle"
    elif s.get("powerMotionCap") in MOTION_LEVELS:
        cap = s["powerMotionCap"]
    eff = saved if _MOTION_RANK[saved] <= _MOTION_RANK[cap] else cap
    s["savedMotionLevel"] = saved
    s["effectiveMotionLevel"] = eff
    s["effectiveReduceMotion"] = eff != "full"
    return s

# ----------------------------------------------------------------- simple API auth
# A per-session token is written to ~/.cache/lumina/api-token (mode 0600) at
# shell start.  lumina-shell and lumina-app inject it into their own WebKit
# pages as window.__LUMINA_TOKEN__; native clients (lumina-ctl, tools) read the
# 0600 file.  There is no HTTP token bootstrap endpoint.
TOKEN_FILE = os.path.join(CACHE, "api-token")


def api_token() -> str | None:
    """Retrieve the per-boot API token from cached file.
    
    Returns:
        Token string if found, None if not configured.
        Token is stored in ~/.cache/lumina/api-token with mode 0600.
    """
    try:
        with open(TOKEN_FILE, "r") as f:
            token = f.read().strip()
            return token if token else None
    except Exception:
        return None


def ensure_token(rotate=False) -> str:
    """Return this session's API token, creating it atomically with mode 0600.

    With rotate=True (called once at session API start) a fresh token replaces
    any stale token on disk so a token stolen in an earlier session is useless.
    Both the atomic path and the fallback create the file with mode 0600; if
    the fallback cannot write securely the error propagates (fail closed).
    """
    if not rotate:
        tok = api_token()
        if tok:
            return tok
    tok = secrets.token_urlsafe(32)
    tmp = "%s.tmp-%d" % (TOKEN_FILE, os.getpid())
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(tok)
        if os.name == "posix":
            os.chmod(tmp, 0o600)
        os.replace(tmp, TOKEN_FILE)
        if os.name == "posix":
            os.chmod(TOKEN_FILE, 0o600)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(tok)
        if os.name == "posix":
            os.chmod(TOKEN_FILE, 0o600)
    return tok


def token_ok(headers) -> bool:
    """Validate API token from request headers.

    Checks for a valid X-Lumina-Token header against the cached per-boot token.
    Fails closed: if no token is configured, every request is refused until the
    session creates one (serve() does this before binding).

    Args:
        headers: HTTP request headers dict

    Returns:
        True only if a token is configured and the header matches it.
    """
    tok = api_token()
    if not tok:
        return False  # Fail closed: no token configured -> refuse
    provided = (headers.get("X-Lumina-Token") or "").strip()
    return bool(provided) and hmac.compare_digest(provided.encode("utf-8"), tok.encode("utf-8"))

# ----------------------------------------------------------------- rate limiting
# Per-client (IP) request counters with a sliding window.
# 60 requests / 10s by default; mutating endpoints are stricter at 30 / 10s.
# Auth endpoints are strictest at 10 / 60s to prevent brute-force.
# Usage: rate_check(client_ip, "mutating") before processing POST requests.
#
# "asset" is the bucket for binary/icon/wallpaper GETs and the event stream.
# One desktop paints ~40 <img> URLs at login (dock + desktop icons + wallpaper
# + thumbnails) on top of every window's data calls, and the SSE stream
# reconnects while the session settles.  Counting those against the 60/10s
# data budget throttled the shell itself: the tail of the boot burst (always
# the images, because they are requested last) got HTTP 429 and WebKit painted
# its broken-image glyph -- a black desktop with empty dock buttons.  Assets
# therefore get their own, far larger budget and are never mixed with data.
#
# "search", "thumb" and "metrics" are per-endpoint buckets for the expensive
# endpoints (see RATE_BUCKETS).  Each has its own budget so a burst of slow
# searches, thumbnail renders or metrics polls cannot drain the shared
# "default" bucket and starve unrelated endpoints.
RATE_LIMITS = {
    "default": {"max_requests": 60, "window_secs": 10},
    "mutating": {"max_requests": 30, "window_secs": 10},
    "auth": {"max_requests": 10, "window_secs": 60},
    "asset": {"max_requests": 1200, "window_secs": 10},
    "search": {"max_requests": 30, "window_secs": 10},
    "thumb": {"max_requests": 600, "window_secs": 10},
    "metrics": {"max_requests": 180, "window_secs": 10},
}
# GET endpoints that draw from a dedicated bucket instead of "default"/"asset".
RATE_BUCKETS = {
    "/api/fs/search": "search",
    "/api/lens/search": "search",
    "/api/fs/thumb": "thumb",
    "/api/winthumb": "thumb",
    "/api/wallpaper/preview": "thumb",
    "/api/stats": "metrics",
    "/api/sys": "metrics",
    "/api/procs": "metrics",
}
# Prefixes served from the "asset" rate-limit bucket (see RATE_LIMITS).
ASSET_PREFIXES = ("/api/wallpaper/", "/api/winicon", "/api/icon", "/api/events")
_rate_state: dict = {}  # ip -> {category: [timestamps]}
_rate_lock = threading.Lock()


def rate_bucket(path: str) -> str:
    """Return the rate-limit bucket for a GET path.

    Per-endpoint heavy buckets (RATE_BUCKETS) win over the asset prefixes and
    the "default" fallback, so slow searches, thumbnail renders and metrics
    polls each have their own budget.
    """
    bucket = RATE_BUCKETS.get(path)
    if bucket:
        return bucket
    if path.startswith(ASSET_PREFIXES):
        return "asset"
    return "default"


# Concurrency caps for the expensive GET buckets.  The worker pool bounds
# total concurrency; these caps keep a stuck search or a burst of thumbnail
# renders from occupying every worker slot and starving /api/stats and other
# lightweight endpoints.
HEAVY_CONCURRENCY = {"search": 4, "thumb": 12}
_heavy_slots = {name: threading.BoundedSemaphore(limit) for name, limit in HEAVY_CONCURRENCY.items()}


def acquire_heavy_slot(bucket: str):
    """Reserve a concurrency slot for a heavy bucket.

    Returns the semaphore to release, None when the bucket is not capped, or
    False when every slot is busy (the caller should answer 503).
    """
    sem = _heavy_slots.get(bucket)
    if sem is None:
        return None
    return sem if sem.acquire(blocking=False) else False


def release_heavy_slot(slot):
    if slot:
        slot.release()


def rate_check(ip: str, category: str = "default") -> bool:
    """Check if a client IP is within rate limits for the given category.
    
    Uses a sliding window algorithm: tracks timestamps of recent requests
    and rejects if the count exceeds the limit within the window.
    
    Args:
        ip: Client IP address string
        category: Rate limit category: "default", "mutating", "auth", "asset",
            "search", "thumb", or "metrics"
        
    Returns:
        True if the request is allowed, False if rate limited (HTTP 429)
        
    Example:
        >>> rate_check("127.0.0.1", "mutating")
        True  # allowed
        >>> rate_check("127.0.0.1", "mutating")  # 31st call in 10s
        False # rate limited
    """
    now = time.time()
    lim = RATE_LIMITS.get(category, RATE_LIMITS["default"])
    with _rate_lock:
        stamps = _rate_state.setdefault(ip, {}).setdefault(category, [])
        cutoff = now - lim["window_secs"]
        # Remove timestamps outside the window
        stamps[:] = [t for t in stamps if t > cutoff]
        if len(stamps) >= lim["max_requests"]:
            return False  # Rate exceeded
        stamps.append(now)  # Record this request
        return True  # Allowed


def rate_key(token: str | None, ip: str) -> str:
    """Rate-limit key: authenticated sessions get their own budget.

    Keying only by IP put every local process in the same 127.0.0.1 bucket, so
    an unauthenticated local client could spend the desktop UI's budget and
    make the shell get HTTP 429.  Authenticated requests are keyed by a digest
    of the session token; unauthenticated ones keep a separate per-IP bucket.
    """
    if token:
        digest = hmac.new(b"lumina-rate", str(token).encode("utf-8"), hashlib.sha256).hexdigest()[:16]
        return "token:" + digest
    return "ip:" + (ip or "local")


# ----------------------------------------------------------------- audit logging
AUDIT_FILE = os.path.join(CACHE, "audit.log")
AUDIT_MAX_BYTES = 512 * 1024
_AUDIT_LOCK = threading.Lock()
_AUDIT_BUF = []
_AUDIT_FLUSH_AT = 16
_AUDIT_FLUSH_SECS = 2.0
_AUDIT_LAST = 0.0


def _audit_flush():
    """Write buffered audit lines to disk (rotating past AUDIT_MAX_BYTES).

    The lock is held for the write as well as the buffer swap so clearing the
    audit log (which empties the buffer and truncates the file under the same
    lock) cannot be undone by a flush that was already in flight.
    """
    try:
        buf = globals().get("_AUDIT_BUF")
        lock = globals().get("_AUDIT_LOCK")
        if buf is None or lock is None:
            return
        with lock:
            if not buf:
                return
            data = "".join(buf)
            buf.clear()
            globals()["_AUDIT_LAST"] = time.time()
            try:
                if os.path.getsize(AUDIT_FILE) > AUDIT_MAX_BYTES:
                    os.replace(AUDIT_FILE, AUDIT_FILE + ".1")
                    if os.name == "posix":
                        os.chmod(AUDIT_FILE + ".1", 0o600)
            except OSError:
                pass  # first write or missing file
            fd = os.open(AUDIT_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            if os.name == "posix":
                try:
                    os.chmod(AUDIT_FILE, 0o600)
                except OSError:
                    pass
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(data)
    except Exception:
        pass  # Best-effort; logging failure shouldn't break the API


def audit_log(ip: str, method: str, path: str, ok: bool, detail: str = "") -> None:
    """Log an API access event to the audit file for security monitoring.

    Writes a structured log entry with timestamp, client IP, HTTP method,
    endpoint path (query strings are never logged), success/failure status,
    and optional detail string.  The log is size-capped: past 512 KB it is
    rotated to audit.log.1 (one generation kept) so it cannot grow unbounded.
    Lines are buffered in memory and flushed in batches (or every 2 s by the
    flusher thread in serve()) so polling endpoints do not open/close the
    file on every request.

    Args:
        ip: Client IP address as string (e.g. "127.0.0.1")
        method: HTTP method as string (e.g. "GET", "POST")
        path: Requested endpoint path as string (e.g. "/api/settings")
        ok: Boolean True if the request succeeded, False if it failed
        detail: Optional additional detail string (error message, reason, etc.)
        
    Log Format (space-separated):
        %Y-%m-%dT%H:%M:%S.ip.method.path.OK/FAIL.detail
        
    Example:
        audit_log("192.168.1.100", "POST", "/api/password", True, "changed successfully")
    """
    try:
        line = "%s %s %s %s %s %s\n" % (
            time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
            ip, method, path, "OK" if ok else "FAIL", detail)
        buf = globals().get("_AUDIT_BUF")
        lock = globals().get("_AUDIT_LOCK")
        if buf is not None and lock is not None:
            now = time.time()
            with lock:
                buf.append(line)
                if (len(buf) < globals().get("_AUDIT_FLUSH_AT", 16) and
                        now - globals().get("_AUDIT_LAST", 0.0) < globals().get("_AUDIT_FLUSH_SECS", 2.0)):
                    return
            flusher = globals().get("_audit_flush")
            if flusher is not None:
                flusher()
                return
            with lock:
                data = "".join(buf)
                buf.clear()
                globals()["_AUDIT_LAST"] = now
        else:
            data = line
        try:
            if os.path.getsize(AUDIT_FILE) > AUDIT_MAX_BYTES:
                os.replace(AUDIT_FILE, AUDIT_FILE + ".1")
                if os.name == "posix":
                    os.chmod(AUDIT_FILE + ".1", 0o600)
        except OSError:
            pass  # first write or missing file
        fd = os.open(AUDIT_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        if os.name == "posix":
            try:
                os.chmod(AUDIT_FILE, 0o600)
            except OSError:
                pass
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(data)
    except Exception:
        pass  # Best-effort; logging failure shouldn't break the API


# ----------------------------------------------------------------- error wrapper for API functions
def api_endpoint(fn):
    """Decorator that wraps API handler functions to catch exceptions and
    return structured JSON error responses instead of crashing or exposing
    stack traces to connected clients.
    
    The decorator ensures that all API endpoints return consistent JSON
    format: {"ok": True/False, "error": "description"} or the normal
    return value when ok=True.
    
    Error handling priorities:
    1. ValueError → returns {"ok": False, "error": str(e)}
    2. Other exceptions → logs traceback to server stdout, returns
       {"ok": False, "error": "internal error: %s" % type(e).__name__}
    3. Successful return → returns the function's normal return value
    
    The decorator is designed for use on route handler functions that
    return dicts or None. It does NOT modify the response format for
    successful calls.
    
    Example:
        @api_endpoint
        def set_settings(body: dict) -> dict:
            # May raise ValueError for invalid patches
            return set_settings(body)
    
    Note:
        This decorator should be applied to ALL route handler functions
        in the Handler.route_post and Handler.route_get methods to
        ensure consistent error handling across the entire API.
    """
    @functools.wraps(fn)
    def _wrapped(*a, **k):
        try:
            result = fn(*a, **k)
            # Successful return - pass through normally
            return result
        except ValueError as e:
            # Client input validation failure - return 400-style error
            return {"ok": False, "error": str(e)}
        except Exception as e:  # noqa: broad except for maximum robustness
            # Unexpected error - log to server console, return generic message
            import traceback
            traceback.print_exc()
            return {"ok": False, "error": "internal error: %s" % type(e).__name__}
    return _wrapped


def error_payload(code, body):
    """Return the standard error shape for an HTTP error response.

    Every 4xx/5xx JSON response carries ``ok: false`` and a non-empty string
    ``error``.  Endpoint-specific fields (msg, persisted, outputs, snapshots,
    journal, ...) are preserved so existing callers keep working.
    """
    if not isinstance(body, dict):
        return body
    out = dict(body)
    out["ok"] = False
    err = out.get("error")
    if isinstance(err, str) and err.strip():
        return out
    if err is not None and not isinstance(err, str):
        out["error"] = str(err)
        return out
    for key in ("msg", "note"):
        alt = out.get(key)
        if isinstance(alt, str) and alt.strip():
            out["error"] = alt.strip()
            return out
    out["error"] = "Request failed (HTTP %d)" % code
    return out


def exception_status(exc):
    """HTTP status for an exception caught by an API route handler."""
    if isinstance(exc, FileNotFoundError):
        return 404
    if isinstance(exc, PermissionError):
        return 403
    if isinstance(exc, (ValueError, KeyError, TypeError)):
        return 400
    no_such = getattr(psutil, "NoSuchProcess", None)
    if no_such is not None and isinstance(exc, no_such):
        return 404
    denied = getattr(psutil, "AccessDenied", None)
    if denied is not None and isinstance(exc, denied):
        return 403
    return 500


def performance_patch(patch, current):
    """Expand an explicit preset; individual effect changes become custom.

    Accessibility motion changes (motionLevel / reduceMotion) are independent
    of performance presets: they never expand a preset and never switch the
    preset label to custom.
    """
    if not isinstance(patch, dict):
        raise ValueError("Settings must be a JSON object")
    patch = dict(patch)
    for key in BOOL_PERF_KEYS:
        if key in patch and not isinstance(patch[key], bool):
            raise ValueError(key + " must be a boolean")
    if "powerMotionCap" in patch and patch["powerMotionCap"] not in MOTION_LEVELS:
        raise ValueError("Unknown power motion cap")
    if "motionLevel" in patch:
        if patch["motionLevel"] not in MOTION_LEVELS:
            raise ValueError("Unknown motion level")
        patch["reduceMotion"] = patch["motionLevel"] != "full"
    elif "reduceMotion" in patch and patch["reduceMotion"] != current.get("reduceMotion"):
        patch["motionLevel"] = "off" if patch["reduceMotion"] else "full"
    if "performancePreset" in patch:
        preset = patch["performancePreset"]
        if not isinstance(preset, str) or preset not in ("custom", "balanced", "low-power"):
            raise ValueError("Unknown performance preset")
        if preset in PERFORMANCE_PRESETS:
            patch.update(PERFORMANCE_PRESETS[preset])
    elif any(key in patch and patch[key] != current.get(key) for key in PERFORMANCE_KEYS):
        patch["performancePreset"] = "custom"
    return patch

# ----------------------------------------------------------------- helpers
def sh(cmd, timeout=10, inp=None):
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True,
                           timeout=timeout, input=inp)
        return r.stdout.strip()
    except Exception:
        return ""

def sh_rc(cmd, timeout=20, inp=None):
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True,
                           timeout=timeout, input=inp)
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:
        return 1, str(e)

def spawn(argv, cwd=None):
    env = dict(os.environ)
    return subprocess.Popen(argv, cwd=cwd or HOME, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _power_failed(action, err):
    """Tell the user when a delayed power action could not even be started."""
    try:
        label = _t("notif.backend.power." + action, action)
        notify(_t("notif.backend.power.failed.title", "Could not {action}", action=label), str(err), "power", "LuminaOS")
    except Exception:
        pass

PKG_HELPER = "/usr/libexec/lumina/lumina-pkg"


def priv_prefix(helper=PKG_HELPER):
    """Command prefix that runs the privileged helper (1.0.1 fix #3).

    sudo is only allowed for the helper itself (/etc/sudoers.d/lumina), so
    probing `sudo -n true` always fails and wrongly fell back to pkexec,
    which can never prompt from the shell's background threads - every
    Store install and every update therefore failed.  Probe the helper we
    actually run instead.
    """
    if sh_rc(["sudo", "-n", "-l", helper], 8)[0] == 0:
        return ["sudo", "-n", helper]
    return ["pkexec", helper]


def auto_update_timer_state():
    """systemd's is-enabled state for the daily update timer ('' when unknown)."""
    return sh(["systemctl", "is-enabled", _ds.AUTO_UPDATE_TIMER], 5).strip()


UFW_CONF = "/etc/ufw/ufw.conf"
SYSTEM_BIN_DIRS = ("/usr/sbin", "/sbin", "/usr/bin", "/bin")


def find_bin(name):
    """Locate an executable even when the session PATH omits /usr/sbin.

    LightDM sessions inherit a PATH without /usr/sbin, so shutil.which("ufw")
    reported installed admin tools (ufw, cryptsetup, cupsd) as missing.
    """
    found = shutil.which(name)
    if found:
        return found
    for d in SYSTEM_BIN_DIRS:
        p = os.path.join(d, name)
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def ufw_enabled():
    """Read UFW's enabled state without root: /etc/ufw/ufw.conf ENABLED=yes."""
    try:
        with open(UFW_CONF, encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if line.startswith("ENABLED="):
                    return line.split("=", 1)[1].strip().strip('"').lower() == "yes"
    except OSError:
        pass
    return False

def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default

def write_json(path, data):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = "%s.tmp-%d" % (path, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        if os.name == "posix":
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def log_error(context, exc=None):
    """Record a swallowed failure in the shell log (stderr -> ~/.cache/lumina-shell.log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[api] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".tif", ".tiff")


def _inside_dir(base, target):
    try:
        return os.path.commonpath([base, target]) == base
    except ValueError:  # different drives / mixed absolute and relative
        return False


def _is_image_name(name):
    return os.path.splitext(str(name or ""))[1].lower() in IMAGE_EXTS


def thumb_source(path):
    """Resolve a thumbnail source: an image file inside the user's home only."""
    try:
        src = os.path.realpath(safe_path(path))
    except Exception:
        return ""
    home_real = os.path.realpath(HOME)
    if not _inside_dir(home_real, src) or not os.path.isfile(src) or not _is_image_name(src):
        return ""
    return src


def _valid_password(pw):
    return bool(pw) and len(pw) <= 256 and not any(c in pw for c in "\n\r\x00")


ICON_ROOTS = ("/usr/share/icons", "/usr/share/pixmaps", "/usr/local/share/icons")


def _icon_roots():
    roots = list(ICON_ROOTS)
    roots += [os.path.join(HOME, ".local/share/icons"), os.path.join(HOME, ".icons")]
    return [os.path.realpath(r) for r in roots]


def _icon_name_allowed(name):
    """Theme icon names only (or an absolute path inside an icon theme root)."""
    name = str(name or "").strip()
    if not name or "\x00" in name or len(name) > 512:
        return False
    if os.path.isabs(name):
        real = os.path.realpath(name)
        return any(_inside_dir(root, real) for root in _icon_roots())
    if ".." in name or "/" in name or "\\" in name:
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+@-]{0,127}", name))


def _icon_path_allowed(path):
    try:
        real = os.path.realpath(path)
    except Exception:
        return False
    return any(_inside_dir(root, real) for root in _icon_roots())


def wallpaper_file(name):
    """Resolve a wallpaper setting to the picture it names.

    Only bundled wallpapers (a bare file name under ui/img/wallpapers) and the
    user's own copies ("user:<file>" under ~/.local/share/lumina/wallpapers)
    are allowed.  Absolute paths, ".." traversal and non-image files are
    rejected (return "") so the tokenless asset routes can never be used to
    read arbitrary files.  Keeping this in one place means the desktop
    preview, the picker and the validation below can never disagree.
    """
    name = str(name or "").strip()
    if not name or "\x00" in name:
        return ""
    if name.startswith("user:"):
        sub = name[5:]
        if (not sub or sub in (".", "..") or "/" in sub or "\\" in sub
                or ".." in sub or not _is_image_name(sub)):
            return ""
        base = os.path.realpath(os.path.join(HOME, ".local/share/lumina/wallpapers"))
        target = os.path.realpath(os.path.join(base, sub))
        return target if _inside_dir(base, target) else ""
    if os.path.isabs(name) or "/" in name or "\\" in name or ".." in name or not _is_image_name(name):
        return ""
    base = os.path.realpath(os.path.join(UI, "img", "wallpapers"))
    target = os.path.realpath(os.path.join(base, name))
    return target if _inside_dir(base, target) else ""


_wall_cache_lock = threading.Lock()


def _convert_cached(dst, build):
    """Build a cached wallpaper derivative once, atomically.

    An ImageMagick convert takes a second or two on a cold cache; the shell
    pre-warms these at login, but a page request can still race it.  Serialise
    and write through a temp file so a half-written JPEG is never served.
    """
    with _wall_cache_lock:
        if os.path.exists(dst):
            return
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = "%s.tmp-%d" % (dst, os.getpid())
        try:
            build(tmp)
            if os.path.exists(tmp) and os.path.getsize(tmp) > 0:
                os.replace(tmp, dst)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass


def sized_wallpaper(name, w, h):
    """Cached screen-sized copy of a wallpaper (see /api/wallpaper/sized)."""
    src = wallpaper_file(name)
    if not src or not os.path.isfile(src):
        return ""
    key = re.sub(r"[^A-Za-z0-9]", "_", name)
    dst = os.path.join(CACHE, "wall-%s-%dx%d.jpg" % (key, w, h))
    if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
        _convert_cached(dst, lambda out: sh(["convert", src, "-resize", "%dx%d^" % (w, h),
                                             "-gravity", "center", "-extent", "%dx%d" % (w, h),
                                             "-quality", "90", out], 20))
    return dst if os.path.exists(dst) else src


def blur_wallpaper(name, w, h, theme="dark"):
    """Cached frosted-glass copy of a wallpaper (see /api/wallpaper/blur).

    Light glass needs a brighter, less saturated backdrop: the same dark
    blur under a pale tint looked muddy and hid the frosted effect.  The
    theme is part of the cache key so switching themes never serves the
    other variant.
    """
    src = wallpaper_file(name)
    if not src or not os.path.isfile(src):
        return ""
    key = re.sub(r"[^A-Za-z0-9]", "_", name)
    light = str(theme or "dark").lower() == "light"
    radius = max(1, round(16 * w / 640))
    dst = os.path.join(CACHE, "blur-%s-%dx%d-%s.jpg" % (key, w, h, "light" if light else "dark"))
    if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
        modulate = "112,112" if light else "100,125"
        _convert_cached(dst, lambda out: sh(["convert", src, "-resize", "%dx%d^" % (w, h),
                                             "-gravity", "center", "-extent", "%dx%d" % (w, h),
                                             "-blur", "0x%d" % radius, "-modulate", modulate,
                                             "-quality", "85", out], 30))
    return dst if os.path.exists(dst) else src


def prewarm_wallpaper(name, w, h, theme="dark"):
    """Render the screen-sized and blur derivatives before the desktop asks."""
    try:
        sized_wallpaper(name, w, h)
        blur_wallpaper(name, w, h, theme)
    except Exception:
        pass


# ----------------------------------------------------------------- event hub
# SSE clients are long-lived: each /api/events handler owns one bounded queue.
# A disconnected client used to leave its queue in Hub.clients forever when
# the handler was stuck writing to a half-open socket (no socket timeout), so
# the set grew for the lifetime of the session.  Handlers now remove their
# queue on any write failure/timeout and touch() it after every successful
# write; the reaper thread drops queues that have not been touched within
# SSE_CLIENT_TIMEOUT seconds (a stalled handler), and Hub.add() caps the
# number of concurrent streams.
SSE_PING_SECS = 15.0
SSE_WRITE_TIMEOUT = 10.0
SSE_CLIENT_TIMEOUT = 45.0
SSE_REAP_INTERVAL = 15.0
MAX_SSE_CLIENTS = 8  # one stream per session; well below the worker pool cap
SSE_QUEUE_MAX = 500


class Hub:
    def __init__(self, client_timeout=None, reap_interval=None, max_clients=None):
        self.clients = {}  # queue.Queue -> last successful write (monotonic)
        self.hooks = []
        self.lock = threading.Lock()
        self.client_timeout = SSE_CLIENT_TIMEOUT if client_timeout is None else float(client_timeout)
        self.reap_interval = SSE_REAP_INTERVAL if reap_interval is None else float(reap_interval)
        self.max_clients = MAX_SSE_CLIENTS if max_clients is None else int(max_clients)
        self._reaper = None

    def add(self):
        q = queue.Queue(maxsize=SSE_QUEUE_MAX)
        with self.lock:
            if len(self.clients) >= self.max_clients:
                return None
            self.clients[q] = time.monotonic()
            if self._reaper is None or not self._reaper.is_alive():
                self._reaper = threading.Thread(target=self._reap_loop,
                                                name="lumina-sse-reaper", daemon=True)
                self._reaper.start()
        return q

    def touch(self, q):
        with self.lock:
            if q in self.clients:
                self.clients[q] = time.monotonic()

    def remove(self, q):
        with self.lock:
            self.clients.pop(q, None)

    def reap(self, now=None, timeout=None):
        """Drop queues for clients that have not completed a write in time."""
        now = time.monotonic() if now is None else now
        timeout = self.client_timeout if timeout is None else timeout
        dropped = 0
        with self.lock:
            for q, seen in list(self.clients.items()):
                if now - seen > timeout:
                    del self.clients[q]
                    dropped += 1
        return dropped

    def _reap_loop(self):
        while True:
            time.sleep(self.reap_interval)
            try:
                self.reap()
            except Exception:
                pass
            with self.lock:
                if not self.clients:
                    self._reaper = None
                    return

    def hook(self, fn):
        """Register an in-process listener (called on the emitting thread)."""
        with self.lock:
            self.hooks.append(fn)

    def emit(self, event, data=None):
        msg = json.dumps({"event": event, "data": data})
        with self.lock:
            for q in list(self.clients):
                try:
                    q.put_nowait(msg)
                except queue.Full:
                    pass
            hooks = list(self.hooks)
        for fn in hooks:
            try:
                fn(event, data)
            except Exception:
                pass

HUB = Hub()

# ----------------------------------------------------------------- settings
_settings_lock = threading.Lock()

def get_settings():
    s = dict(DEFAULTS)
    saved = read_json(SETTINGS_FILE, None)
    if not isinstance(saved, dict):
        if os.path.isfile(SETTINGS_FILE):
            try:
                if os.path.getsize(SETTINGS_FILE) > 0:
                    # Move the bad file aside once instead of copying it on
                    # every get_settings() call (hundreds of copies a day).
                    os.replace(SETTINGS_FILE, SETTINGS_FILE + ".corrupt-" + time.strftime("%Y%m%d%H%M%S"))
            except OSError:
                pass
        saved = {}
    s.update(saved)
    # Saved values are merged over DEFAULTS without type checks; a bad type
    # (e.g. "notificationRules": "x") used to crash notify() and the dock.
    if not isinstance(s.get("notificationRules"), dict):
        s["notificationRules"] = {}
    for key in ("pinned", "startPinned", "lensExcludedDirs"):
        if not isinstance(s.get(key), list):
            s[key] = list(DEFAULTS.get(key) or [])
    for key in ("focusUntil", "brightness", "dockSize", "uiScale", "blank"):
        try:
            s[key] = int(float(s.get(key, DEFAULTS.get(key, 0))))
        except (TypeError, ValueError):
            s[key] = DEFAULTS.get(key, 0)
    for key in ("quietStart", "quietEnd"):
        if not isinstance(s.get(key), str):
            s[key] = DEFAULTS.get(key, "")
    if s.get("language") not in ("en", "ur"):
        s["language"] = "en"
    if s.get("theme") not in ("dark", "light"):
        s["theme"] = "dark"
    if s.get("powerMotionCap") not in MOTION_LEVELS:
        s["powerMotionCap"] = "full"
    # Migrate pre-motionLevel profiles instead of silently switching users to
    # full motion.  Invalid manual values fall back to the safe tier.
    if "motionLevel" not in saved:
        s["motionLevel"] = "off" if s.get("reduceMotion") else "full"
    elif s.get("motionLevel") not in MOTION_LEVELS:
        s["motionLevel"] = "full"
    # Keep the legacy boolean in lockstep for older pages and third-party tools.
    s["reduceMotion"] = s["motionLevel"] != "full"
    _cur_rev = globals().get("_current_revision")
    if _cur_rev is not None:
        s["revision"] = _cur_rev()
    return _effective_motion(s)


_lang_cache = {"key": None, "lang": "en"}


def current_language():
    """The language chosen in Settings (en | ur), safe to call from any thread.

    Cached against the settings file's mtime/size so backend strings follow a
    language switch immediately without re-reading settings.json per string.
    """
    try:
        st = os.stat(SETTINGS_FILE)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key is not None and _lang_cache.get("key") == key:
        return _lang_cache["lang"]
    try:
        lang = get_settings().get("language", "en")
    except Exception:
        lang = "en"
    if lang not in _i18n.SUPPORTED:
        lang = "en"
    _lang_cache.update(key=key, lang=lang)
    return lang


def _t(key, default=None, **vars):
    """Translate a backend string through the shared en/ur catalogue."""
    return _i18n.translate(current_language(), key, default, vars or None)


def set_settings(patch):
    with _settings_lock:
        cur = read_json(SETTINGS_FILE, {})
        if not isinstance(cur, dict):
            cur = {}
        current = _effective_motion(dict(DEFAULTS, **cur))
        patch = performance_patch(patch, current)
        if "language" in patch and patch["language"] not in ("en", "ur"):
            raise ValueError("Unsupported language")
        if "toastPosition" in patch and patch["toastPosition"] not in ("right", "left"):
            raise ValueError("Unsupported toast position")
        if "lensExcludedDirs" in patch:
            dirs = patch["lensExcludedDirs"]
            if not isinstance(dirs, list) or len(dirs) > 100:
                raise ValueError("Excluded directories must be a list of up to 100 folders")
            clean = []
            for d in dirs:
                if not isinstance(d, str):
                    raise ValueError("Excluded directories must be folder names or paths")
                d = d.strip()
                if not d:
                    continue
                if len(d) > 512:
                    raise ValueError("An excluded folder path is too long")
                if d not in clean:
                    clean.append(d)
            patch["lensExcludedDirs"] = clean
        for key in ("lensHistory", "lensContentIndexing", "lensFileSearch"):
            if key in patch and not isinstance(patch[key], bool):
                raise ValueError(key + " must be true or false")
        changed = {key: value for key, value in patch.items() if current.get(key) != value}
        if not changed:
            return current
        # A wallpaper that does not exist used to be saved silently: the
        # desktop then requested a missing file and kept the old background,
        # which looked like "clicking a picture does nothing".  Reject it here
        # so the picker can show a sentence instead.
        if "wallpaper" in changed:
            pic = wallpaper_file(changed["wallpaper"])
            if not os.path.isfile(pic):
                raise ValueError("That picture could not be found")
        before = dict(cur)
        cur.update(changed)
        write_json(SETTINGS_FILE, cur)
        if "language" in changed:
            globals().get("_lang_cache", {}).update(key=None)
        if "lensContentIndexing" in changed or "lensExcludedDirs" in changed:
            lens_mod = globals().get("_lens")
            if lens_mod is not None:
                lens_mod.drop_content_index()
        s = _effective_motion(dict(DEFAULTS, **cur))
        _rec = globals().get("_record_revision")
        if _rec is not None:
            s["revision"] = _rec(before, changed)
    apply_native_theme(s, changed)
    if "performancePreset" in changed:
        # The preset is not only visual: Balanced / low-power also pick the
        # CPU frequency governor, so the Performance page and Power profiles
        # behave the same immediately. Resolved through globals() so the
        # isolated AST tests of set_settings keep working.
        _gov = globals().get("_set_cpu_governor")
        gov = {"balanced": "schedutil", "low-power": "powersave"}.get(s.get("performancePreset"))
        if _gov and gov:
            _gov(gov)
    HUB.emit("settings", s)
    return s


_shadow_lock = threading.Lock()


def apply_window_shadows():
    """Restore saved shadow settings without disabling the compositor.

    show_dock_shadow is always false: the dock and topbar are DOCK-type
    windows, and xfwm4's dock shadow paints a screen-wide horizontal band at
    the dock window's top edge (and under the topbar).  The dock draws its
    own glass shadow in CSS.
    """
    if not shutil.which("xfconf-query"):
        return
    with _shadow_lock:
        value = "true" if get_settings().get("perfShadows", True) else "false"
        if os.environ.get("LUMINA_SAFE_MODE") == "1":
            value = "false"
        for prop, prop_value in (("show_frame_shadow", value),
                                 ("show_popup_shadow", value),
                                 ("show_dock_shadow", "false")):
            sh(["xfconf-query", "-c", "xfwm4", "-p", "/general/" + prop,
                "-n", "-t", "bool", "-s", prop_value], timeout=2)

def apply_native_theme(s, patch):
    """Keep GTK / xfwm4 (native apps) in sync with the Lumina theme and a11y."""
    if "theme" in patch or "highContrast" in patch:
        dark = s["theme"] == "dark"
        hc = bool(s.get("highContrast"))
        # High contrast maps to the GNOME HighContrast GTK theme when it is
        # installed (gnome-themes-extra); otherwise Adwaita-dark is the
        # closest high-contrast base available on the image.
        if hc:
            gtk_theme = "HighContrast" if os.path.isdir("/usr/share/themes/HighContrast") else "Adwaita-dark"
        else:
            gtk_theme = "Adwaita-dark" if dark else "Adwaita"
        cmds = [
            ["xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName", "-n", "-t", "string", "-s", gtk_theme],
            ["xfconf-query", "-c", "xsettings", "-p", "/Net/IconThemeName", "-n", "-t", "string", "-s",
             "Papirus-Dark" if (dark or hc) else "Papirus-Light"],
            ["xfconf-query", "-c", "xfwm4", "-p", "/general/theme", "-n", "-t", "string", "-s",
             "Lumina-Dark" if (dark or hc) else "Lumina-Light"],
        ]
        for c in cmds:
            threading.Thread(target=sh, args=(c,), daemon=True).start()
        sh(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme",
            "prefer-dark" if (dark or hc) else "prefer-light"])
    if "theme" in patch or "highContrast" in patch or "uiScale" in patch:
        # Interface scale also reaches native GTK apps (text-scaling-factor).
        try:
            scale = max(80, min(150, int(s.get("uiScale", 100)))) / 100.0
        except (TypeError, ValueError):
            scale = 1.0
        sh(["gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor",
            ("%.2f" % scale).rstrip("0").rstrip(".")], timeout=3)
    if "theme" in patch or "motionLevel" in patch or "reduceMotion" in patch:
        moving = (s.get("motionLevel") or ("off" if s.get("reduceMotion") else "full")) == "full"
        sh(["gsettings", "set", "org.gnome.desktop.interface", "enable-animations",
            "true" if moving else "false"], timeout=3)
    if "perfShadows" in patch:
        apply_window_shadows()
    if "brightness" in patch or "nightLight" in patch:
        threading.Thread(target=apply_brightness, args=(s,), daemon=True).start()
    if "blank" in patch:
        apply_blank(s)
    if "screenReader" in patch:
        apply_screen_reader(s)

def apply_blank(s):
    """Honour the Power page's "Turn off screen after" choice (DPMS standby)."""
    if not shutil.which("xset"):
        return
    try:
        secs = max(0, int(s.get("blank", 0) or 0))
    except (TypeError, ValueError):
        secs = 0
    # 0 disables both the X screensaver and DPMS power-down.
    sh(["xset", "s", str(secs), str(secs)])
    sh(["xset", "dpms", str(secs), str(secs), str(secs)] if secs else ["xset", "-dpms"])

def _a11y_bus_call(method, key=None, value=None):
    """Talk to org.a11y.Status on the session bus (no GLib schema required)."""
    if not shutil.which("dbus-send"):
        return ""
    addr = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or ("unix:path=/run/user/%d/bus" % os.getuid())
    cmd = ["env", "DBUS_SESSION_BUS_ADDRESS=" + addr, "dbus-send", "--session", "--print-reply",
           "--dest=org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties." + method,
           "string:org.a11y.Status"]
    if method == "Set":
        cmd += ["string:" + key, "variant:boolean:" + ("true" if value else "false")]
    elif key:
        cmd += ["string:" + key]
    return sh(cmd, timeout=3)

def _a11y_bus_set(key, value):
    return _a11y_bus_call("Set", key, value)

def _a11y_bus_get(key):
    out = _a11y_bus_call("Get", key)
    if "boolean true" in out:
        return True
    if "boolean false" in out:
        return False
    return None

def apply_screen_reader(s):
    """Start/stop Orca and keep the AT-SPI bridge in sync with the switch."""
    on = bool(s.get("screenReader"))
    # Enable the bridge before Orca starts: without toolkit-accessibility and
    # org.a11y.Status the GTK/WebKit accessibility trees stay empty and Orca
    # has nothing to read.  Both are turned back off with the switch.
    if shutil.which("gsettings"):
        sh(["gsettings", "set", "org.gnome.desktop.interface", "toolkit-accessibility",
            "true" if on else "false"], timeout=3)
        sh(["gsettings", "set", "org.gnome.desktop.a11y.applications", "screen-reader-enabled",
            "true" if on else "false"], timeout=3)
    _a11y_bus_set("IsEnabled", on)
    _a11y_bus_set("ScreenReaderEnabled", on)
    if not shutil.which("orca"):
        return
    uid = str(os.getuid())
    if on:
        if not sh(["pgrep", "-u", uid, "-x", "orca"]):
            spawn(["orca", "--replace"])
    else:
        sh(["pkill", "-u", uid, "-x", "orca"])

_XKBSET_FEATURES = {
    "sticky": ("sticky", ["-twokey"], "sticky"),
    "slow": ("slowkeys", [], "slowkeys"),
    "mouse": ("mousekeys", [], "mousekeys"),
    "bounce": ("bouncekeys", [], "bouncekeys"),
}

def _xkbset_state():
    """Parse `xkbset q` into live AccessX feature flags."""
    state = {"sticky": False, "slow": False, "mouse": False, "bounce": False}
    if not shutil.which("xkbset"):
        return state
    try:
        out = sh(["xkbset", "q"], 3).lower()
    except Exception:
        return state
    for key, label in (("sticky", "sticky-keys"), ("slow", "slow-keys"),
                       ("mouse", "mouse-keys"), ("bounce", "bounce-keys")):
        if label in out:
            tail = out.split(label, 1)[1][:40]
            state[key] = "on" in tail and "off" not in tail.split("on", 1)[0]
    return state

def apply_xkbset_feature(feature, enable, delay=None):
    """Enable/disable one AccessX feature through xkbset; returns (ok, message)."""
    if not shutil.which("xkbset"):
        return False, "xkbset is not installed (install the xkbset package)"
    if feature not in _XKBSET_FEATURES:
        return False, "Unknown accessibility feature"
    cmd_name, extra, off_name = _XKBSET_FEATURES[feature]
    if enable:
        sh_rc(["xkbset", "accessx"], 5)
        cmd = ["xkbset", cmd_name] + list(extra)
        if feature in ("slow", "bounce"):
            try:
                ms = max(50, min(2000, int(delay if delay is not None else 300)))
            except (TypeError, ValueError):
                ms = 300
            cmd.append(str(ms))
    else:
        cmd = ["xkbset", "-" + off_name]
    rc, out = sh_rc(cmd, 10)
    return rc == 0, out

def _proc_running(name):
    """True when a process with this name (or /name in its command line) runs for this user."""
    try:
        uid = str(os.getuid())
        if sh(["pgrep", "-u", uid, "-x", name], 3):
            return True
        return bool(sh(["pgrep", "-u", uid, "-f", "/" + name], 3))
    except Exception:
        return False

# ----------------------------------------------------------------- btrfs snapshots
SNAPSHOT_DIR = "/.snapshots"
SNAPSHOT_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")

def snapshots_info():
    """Report btrfs snapshot readiness and list read-only snapshots."""
    fs = (sh(["findmnt", "-no", "FSTYPE", "/"]) or "").strip()
    has_btrfs = bool(shutil.which("btrfs"))
    root_subvolume = bool(has_btrfs and sh_rc(["btrfs", "subvolume", "show", "/"], 5)[0] == 0)
    items = []
    try:
        if os.path.isdir(SNAPSHOT_DIR):
            for ent in sorted(os.scandir(SNAPSHOT_DIR), key=lambda e: e.name, reverse=True):
                if not ent.is_dir(follow_symlinks=False):
                    continue
                try:
                    st = ent.stat(follow_symlinks=False)
                except OSError:
                    continue
                items.append({"name": ent.name, "created": int(st.st_mtime)})
    except OSError:
        items = []
    return {"supported": fs == "btrfs" and has_btrfs and root_subvolume,
            "filesystem": fs, "btrfs": has_btrfs, "rootSubvolume": root_subvolume,
            "dir": SNAPSHOT_DIR, "items": items[:50]}

_BRIGHTNESS_LAST = {"mechanism": None, "level": None}


def _sysfs_backlight():
    for d in sorted(glob.glob("/sys/class/backlight/*")):
        cur = os.path.join(d, "brightness")
        mx = os.path.join(d, "max_brightness")
        if os.path.isfile(cur) and os.path.isfile(mx):
            return cur, mx
    return None, None


def _xrandr_brightness():
    """Return (has_connected_output, brightness_percent_or_None) from xrandr --verbose."""
    out = sh(["xrandr", "--verbose"], 5)
    has_connected = False
    cur = False
    for line in out.splitlines():
        if line and not line[0].isspace():
            cur = " connected" in line
            has_connected = has_connected or cur
        elif cur:
            m = re.search(r"Brightness:\s*([\d.]+)", line)
            if m:
                try:
                    return True, round(max(0.0, min(1.0, float(m.group(1)))) * 100)
                except ValueError:
                    pass
    return has_connected, None


def brightness_state():
    """Read the current effective brightness and whether the display supports control."""
    if shutil.which("brightnessctl"):
        out = sh(["brightnessctl", "-m"], 3)
        if out:
            parts = out.splitlines()[0].split(",")
            if len(parts) >= 4:
                try:
                    cur, mx = float(parts[2]), float(parts[3])
                    if mx > 0:
                        return {"supported": True, "mechanism": "brightnessctl", "level": round(100.0 * cur / mx)}
                except ValueError:
                    pass
    cur, mx = _sysfs_backlight()
    if cur:
        try:
            c = float(open(cur).read().strip() or 0)
            m = float(open(mx).read().strip() or 0)
            if m > 0:
                return {"supported": True, "mechanism": "sysfs-backlight", "level": round(100.0 * c / m)}
        except Exception:
            pass
    if shutil.which("xrandr"):
        has_out, lvl = _xrandr_brightness()
        if has_out:
            if lvl is None:
                lvl = _BRIGHTNESS_LAST.get("level") if _BRIGHTNESS_LAST.get("mechanism") == "xrandr-software" else None
            return {"supported": True, "mechanism": "xrandr-software", "level": lvl}
    return {"supported": False, "mechanism": None, "level": None}


def _apply_gamma(gamma):
    """Set the output gamma on every connected xrandr output (night light)."""
    if not shutil.which("xrandr"):
        return False
    applied = False
    for out in connected_outputs():
        rc, _ = sh_rc(["xrandr", "--output", out, "--gamma", gamma], 5)
        applied = applied or rc == 0
    return applied


def apply_brightness(s):
    """Apply brightness through a real backend and report requested vs effective."""
    level = max(0, min(100, int(s.get("brightness", 100))))
    night = bool(s.get("nightLight"))
    gamma = "1.0:0.88:0.72" if night else "1.0:1.0:1.0"
    # 1. brightnessctl (hardware backlight on most laptops)
    if shutil.which("brightnessctl"):
        rc, _ = sh_rc(["brightnessctl", "-q", "set", "%d%%" % level], 5)
        if rc == 0:
            _BRIGHTNESS_LAST.update(mechanism="brightnessctl", level=level)
            st = brightness_state()
            # Night light is a colour-temperature change, not a backlight
            # change: it must still reach the outputs through xrandr gamma.
            return {"ok": True, "requested": level, "effective": st.get("level", level),
                    "mechanism": "brightnessctl", "nightLight": night,
                    "gammaApplied": _apply_gamma(gamma)}
    # 2. sysfs backlight directly
    cur, mx = _sysfs_backlight()
    if cur and os.access(cur, os.W_OK):
        try:
            with open(mx) as f:
                m = int(f.read().strip())
            val = max(0, min(m, round(level / 100.0 * m))) if m else 0
            with open(cur, "w") as f:
                f.write(str(val))
            _BRIGHTNESS_LAST.update(mechanism="sysfs-backlight", level=level)
            return {"ok": True, "requested": level,
                    "effective": round(100.0 * val / m) if m else level, "mechanism": "sysfs-backlight",
                    "nightLight": night, "gammaApplied": _apply_gamma(gamma)}
        except Exception:
            pass
    # 3. xrandr software dimming (works on VMs and external outputs without DDC)
    outs = connected_outputs()
    if outs and shutil.which("xrandr"):
        b = max(0.05, min(1.0, level / 100.0))
        applied = False
        for out in outs:
            rc, _ = sh_rc(["xrandr", "--output", out, "--brightness", "%.2f" % b, "--gamma", gamma], 5)
            applied = applied or rc == 0
        if applied:
            _BRIGHTNESS_LAST.update(mechanism="xrandr-software", level=level)
            st = brightness_state()
            eff = st.get("level")
            return {"ok": True, "requested": level, "effective": eff if eff is not None else level,
                    "mechanism": "xrandr-software", "nightLight": night, "gammaApplied": applied,
                    "note": "Software dimming (xrandr). The hardware backlight was not changed."}
        return {"ok": False, "requested": level, "effective": None, "mechanism": "xrandr-software",
                "error": "The display output has no active CRTC, so software dimming could not be applied."}
    return {"ok": False, "requested": level, "effective": None, "mechanism": None,
            "error": "This display does not support brightness control (no brightnessctl, writable backlight or xrandr output)."}


def session_locked():
    """True when logind reports the current graphical session as locked."""
    sid = os.environ.get("XDG_SESSION_ID", "").strip()
    if not sid or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", sid):
        return False
    return sh(["loginctl", "show-session", sid, "-p", "LockedHint", "--value"], 3).strip().lower() == "yes"

def connected_outputs():
    out = sh(["xrandr", "--query"])
    return [l.split()[0] for l in out.splitlines() if " connected" in l]

# ----------------------------------------------------------------- notifications
_notifs = read_json(NOTIF_FILE, [])
if not isinstance(_notifs, list):
    _notifs = []
_notif_lock = threading.Lock()

def in_quiet_hours(settings):
    now = time.localtime()
    current = "%02d:%02d" % (now.tm_hour, now.tm_min)
    start, end = settings.get("quietStart", ""), settings.get("quietEnd", "")
    if not start or not end:
        return False
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end


def notify(title, body="", icon="", app="LuminaOS", actions=None, urgency=1):
    global _notifs
    aliases = {
        "xfce4-power-manager": "Power & battery",
        "xfce4-settings-helper": "Settings",
        "notify-send": "System",
        "xfce4-notifyd": "System",
        "xfce4-panel": "System",
        "xfwm4": "System",
        "xfdesktop": "System",
        "lumina-shell": "System",
        "lumina-session": "System",
        "org.freedesktop.Notifications": "System",
        "lumina-settings": "Settings",
        "lumina-store": "Lumina Store",
        "lumina-android": "Android",
        "lumina-windows": "Windows programs",
        "lumina-about": "LuminaOS",
        "lumina-files": "Files",
        "lumina-terminal": "Terminal",
        "lumina-photos": "Photos",
        "lumina-notepad": "Notepad",
        "lumina-calculator": "Calculator",
        "lumina-updates": "Update Centre",
        "lumina-snip": "Screenshot",
        "xfce4-screenshooter": "Screenshot",
        "thunar": "Files",
        "blueman": "Bluetooth",
        "nm-applet": "Network",
        "xfce4-pulseaudio-plugin": "Sound",
        "xfce4-battery-plugin": "Power & battery",
        "xfce4-clipman": "Clipboard",
        "xfce4-clipman-plugin": "Clipboard",
        "light-locker": "Lock screen",
        "access": "Accessibility",
        "power": "Power & battery",
        "printer": "Printers",
        "backup": "Backup",
        "lock": "Lock screen",
        "layout": "Spaces",
        "apps": "Apps",
        "Update & drivers": "Update Centre",
    }
    app = aliases.get(str(app or "").strip(), str(app or "").strip() or "LuminaOS")
    settings = get_settings()
    now = time.time()
    if settings.get("notifications") is False:
        return {"id": "", "suppressed": True}
    try:
        rules = settings.get("notificationRules")
        rule = rules.get(app, "normal") if isinstance(rules, dict) else "normal"
    except Exception:
        rule = "normal"
    if rule == "off":
        return {"id": "", "suppressed": True}
    try:
        silent = (rule == "silent" or bool(settings.get("focus")) or
                  float(settings.get("focusUntil") or 0) > now or in_quiet_hours(settings))
    except Exception:
        silent = rule == "silent"
    if isinstance(actions, (list, tuple)) and all(isinstance(a, dict) for a in actions):
        actions = [{"id": str(a.get("id", "")), "label": str(a.get("label", "")),
                    "cmd": str(a.get("cmd", ""))} for a in actions if a.get("label")]
    elif isinstance(actions, (list, tuple)):
        clean = []
        for i in range(0, len(actions) - 1, 2):
            clean.append({"id": str(actions[i]), "label": str(actions[i + 1])})
        actions = clean
    else:
        actions = []
    n = {"id": uuid.uuid4().hex[:10], "title": title, "body": body, "icon": icon,
         "app": app, "time": now, "urgency": urgency, "actions": actions, "silent": silent}
    with _notif_lock:
        if not isinstance(_notifs, list):
            _notifs = []
        _notifs.insert(0, n)
        del _notifs[60:]
        try:
            write_json(NOTIF_FILE, _notifs)
        except Exception:
            pass
    HUB.emit("notification", {"n": n, "silent": silent})
    if not silent:
        # Resolved through globals() so the AST-extracted unit tests of
        # notify() keep working without the sound helper.
        _chime = globals().get("_play_notification_sound")
        if _chime:
            try:
                _chime()
            except Exception:
                pass
    return n


def _play_notification_sound():
    """Play the notification chime when System sounds is on (never blocks)."""
    if get_settings().get("sounds") is False:
        return False
    path = os.path.join(ROOT, "data", "sounds", "notify.wav")
    if not os.path.isfile(path):
        return False
    for player, args in (("paplay", [path]), ("pw-play", [path]), ("aplay", ["-q", path])):
        if shutil.which(player):
            spawn([player] + args)
            return True
    return False

# ----------------------------------------------------------------- PAM auth
class _PamMessage(ctypes.Structure):
    _fields_ = [("msg_style", ctypes.c_int), ("msg", ctypes.c_char_p)]

class _PamResponse(ctypes.Structure):
    _fields_ = [("resp", ctypes.c_char_p), ("resp_retcode", ctypes.c_int)]

_CONV = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.POINTER(_PamMessage)),
                         ctypes.POINTER(ctypes.POINTER(_PamResponse)), ctypes.c_void_p)

class _PamConv(ctypes.Structure):
    _fields_ = [("conv", _CONV), ("appdata_ptr", ctypes.c_void_p)]

def real_session_lock():
    """Lock the session with a trusted separate locker (never the shell overlay).

    light-locker locks through the LightDM greeter (PAM) and survives a
    lumina-shell crash, restart, SIGTERM or VT switch.  Returns (ok, mechanism).
    """
    for cmd, mech in ((["light-locker-command", "--lock"], "light-locker"),
                      (["dm-tool", "lock"], "lightdm")):
        if shutil.which(cmd[0]):
            rc, _out = sh_rc(cmd, 8)
            if rc == 0:
                return True, mech
    return False, ""


def hibernate_capability(state_path="/sys/power/state", swaps_path="/proc/swaps",
                         resume_path="/sys/power/resume", meminfo_path="/proc/meminfo"):
    """Return (available, reason) for hibernating to disk.

    Needs kernel support ("disk" in /sys/power/state) and a swap area at least
    as large as RAM (/proc/swaps has an entry or /sys/power/resume is set).
    """
    try:
        with open(state_path, "r") as f:
            states = f.read().split()
    except OSError:
        states = []
    swap = False
    swap_kb = 0
    try:
        with open(swaps_path, "r") as f:
            for line in f.read().splitlines()[1:]:
                parts = line.split()
                if not parts:
                    continue
                swap = True
                if len(parts) >= 3:
                    try:
                        swap_kb += int(parts[2])
                    except ValueError:
                        pass
    except OSError:
        pass
    if not swap:
        try:
            with open(resume_path, "r") as f:
                swap = f.read().strip() not in ("", "0:0")
        except OSError:
            pass
    if "disk" in states and swap:
        if swap_kb > 0:
            try:
                with open(meminfo_path, "r") as f:
                    for line in f:
                        if line.startswith("MemTotal:"):
                            ram_kb = int(line.split()[1])
                            if swap_kb < ram_kb:
                                return False, "Hibernation needs a swap area at least as large as RAM."
                            break
            except (OSError, ValueError, IndexError):
                pass
        return True, ""
    return False, "Hibernation needs a swap area at least as large as RAM."


def pam_auth(user, password, service="login"):
    try:
        libpam = ctypes.CDLL(ctypes.util.find_library("pam"))
        libc = ctypes.CDLL(ctypes.util.find_library("c"))
    except Exception:
        return False
    libc.calloc.restype = ctypes.c_void_p
    libc.strdup.restype = ctypes.c_void_p
    pw = password.encode()

    @_CONV
    def conv(n, msgs, resp, _):
        addr = libc.calloc(n, ctypes.sizeof(_PamResponse))
        resp[0] = ctypes.cast(addr, ctypes.POINTER(_PamResponse))
        for i in range(n):
            if msgs[i].contents.msg_style == 1:  # PAM_PROMPT_ECHO_OFF
                p = libc.strdup(pw)
                resp.contents[i].resp = ctypes.cast(p, ctypes.c_char_p)
                resp.contents[i].resp_retcode = 0
        return 0

    handle = ctypes.c_void_p()
    c = _PamConv(conv, 0)
    libpam.pam_start.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(_PamConv),
                                 ctypes.POINTER(ctypes.c_void_p)]
    r = libpam.pam_start(service.encode(), user.encode(), ctypes.byref(c), ctypes.byref(handle))
    if r != 0:
        return False
    r = libpam.pam_authenticate(handle, 0)
    libpam.pam_end(handle, r)
    return r == 0

# ----------------------------------------------------------------- system info
_prev_io = {"t": 0}

_GPU_CACHE = {"t": 0.0, "render": ""}
_LSPCI_CACHE = {"t": 0.0, "gpu": ""}


def lspci_gpu():
    """GPU description from lspci, cached 60 s (/api/sys is polled by every window)."""
    now = time.time()
    if _LSPCI_CACHE["t"] and now - _LSPCI_CACHE["t"] < 60:
        return _LSPCI_CACHE["gpu"]
    gpu = ""
    for l in sh(["lspci"], 5).splitlines():
        if re.search(r"VGA|3D|Display", l):
            gpu = l.split(":", 2)[-1].strip()
            break
    _LSPCI_CACHE.update(t=now, gpu=gpu)
    return gpu


def gpu_renderer():
    """Real GL renderer string, cached - /api/sys is polled about once a second.

    Probing glxinfo every poll cost ~168 ms per call; the 120 s cache takes
    it to ~22 ms (1.0.1 fix #8).
    """
    now = time.time()
    if _GPU_CACHE["render"] and now - _GPU_CACHE["t"] < 120:
        return _GPU_CACHE["render"]
    render = ""
    if shutil.which("glxinfo"):
        for l in sh(["glxinfo", "-B"], 8).splitlines():
            low = l.strip().lower()
            if low.startswith("opengl renderer string") or low.startswith("device:"):
                render = l.split(":", 1)[1].strip()
                break
    _GPU_CACHE.update({"t": now, "render": render})
    return render


def sysinfo():
    u = pwd.getpwuid(os.getuid())
    osr = {}
    try:
        for l in open("/etc/os-release"):
            if "=" in l:
                k, v = l.rstrip().split("=", 1)
                osr[k] = v.strip('"')
    except Exception:
        pass
    cpu = ""
    try:
        for l in open("/proc/cpuinfo"):
            if l.startswith("model name"):
                cpu = l.split(":", 1)[1].strip()
                break
    except Exception:
        pass
    def dmi(k):
        try:
            return open("/sys/class/dmi/id/" + k).read().strip()
        except Exception:
            return ""
    gpu = lspci_gpu()
    # real renderer (llvmpipe vs hardware) - shown in About and used to pick
    # the WebKit hardware-acceleration policy (1.0.1 fix #8)
    gpu_render = gpu_renderer()
    software_gl = any(k in gpu_render.lower() for k in ("llvmpipe", "swrast", "softpipe", "swiftshader"))
    du = shutil.disk_usage("/")
    return {
        "user": u.pw_name, "fullname": (u.pw_gecos.split(",")[0] or u.pw_name),
        "hostname": socket.gethostname(), "os": osr.get("PRETTY_NAME", "LuminaOS"),
        "version": osr.get("LUMINA_VERSION", "1.0"), "codename": osr.get("LUMINA_CODENAME", ""),
        "kernel": os.uname().release, "cpu": cpu, "cores": psutil.cpu_count(),
        "mem": psutil.virtual_memory().total, "disk": du.total, "diskFree": du.free,
        "vendor": dmi("sys_vendor"), "product": dmi("product_name"), "gpu": gpu,
        "gpuRenderer": gpu_render, "softwareGL": software_gl,
        "uptime": time.time() - psutil.boot_time(), "live": os.path.exists("/run/live/medium"),
        "arch": os.uname().machine, "safeMode": os.environ.get("LUMINA_SAFE_MODE") == "1",
    }


def drivers_status():
    """Real graphics, VirtualBox Guest Additions and CPU microcode state."""
    gpu = lspci_gpu()
    render = gpu_renderer()
    software = any(k in render.lower() for k in ("llvmpipe", "swrast", "softpipe", "swiftshader"))
    driver = ""
    try:
        for link in sorted(glob.glob("/sys/class/drm/card*/device/driver")):
            if os.path.islink(link):
                driver = os.path.basename(os.path.realpath(link))
                break
    except Exception:
        driver = ""
    if not driver and shutil.which("lspci"):
        in_gpu = False
        for line in sh(["lspci", "-k"], 5).splitlines():
            if not line[:1].isspace():
                in_gpu = bool(re.search(r"VGA|3D|Display", line))
            elif in_gpu and "Kernel driver in use:" in line:
                driver = line.split("Kernel driver in use:", 1)[1].strip()
                break

    def dmi(key):
        try:
            return open("/sys/class/dmi/id/" + key).read().strip()
        except Exception:
            return ""

    vbox_vm = bool(re.search(r"virtualbox|innotek", dmi("sys_vendor") + " " + dmi("product_name"), re.I))
    ga_dirs = sorted(glob.glob("/opt/VBoxGuestAdditions-*"))
    ga_version = os.path.basename(ga_dirs[-1]).split("-", 1)[-1] if ga_dirs else ""
    ga_installed = bool(ga_dirs) or os.path.exists("/usr/sbin/VBoxService") or bool(shutil.which("VBoxClient"))
    ga_running = bool(sh(["pgrep", "-x", "VBoxClient"], 3)) or bool(sh(["pgrep", "-x", "VBoxService"], 3))

    microcode = ""
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("microcode"):
                microcode = line.split(":", 1)[1].strip()
                break
    except Exception:
        microcode = ""
    mc_pkgs = []
    for pkg in ("intel-microcode", "amd64-microcode"):
        rc, out = sh_rc(["dpkg-query", "-W", "-f=${Status}", pkg], 5)
        if rc == 0 and "install ok installed" in out:
            mc_pkgs.append(pkg)
    return {
        "gpu": gpu, "renderer": render, "driver": driver, "softwareGL": software,
        "vbox": {"vm": vbox_vm, "installed": ga_installed, "running": ga_running, "version": ga_version},
        "microcode": {"revision": microcode, "packages": mc_pkgs},
    }


def session_user():
    try:
        return pwd.getpwuid(os.getuid()).pw_name
    except Exception:
        return os.environ.get("USER", "user")


def is_live_session():
    return os.path.exists("/run/live/medium")


def first_run_status():
    """Status for the installed-system setup wizard."""
    try:
        hostname = open("/etc/hostname").read().strip()
    except Exception:
        hostname = socket.gethostname()
    zone = sh(["timedatectl", "show", "--property=Timezone", "--value"], 5)
    return {"live": is_live_session(), "complete": os.path.exists(SETUP_DONE),
            "user": session_user(), "hostname": hostname, "timezone": zone}


def complete_first_run():
    try:
        with open(SETUP_DONE, "w") as f:
            f.write(time.strftime("%Y-%m-%dT%H:%M:%S\n"))
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def installed_boot_checks():
    """Read-only checks shown at the end of first-run setup."""
    checks = []
    def add(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
    user = session_user()
    add("Installed system", not is_live_session(),
        "Running from an installed disk" if not is_live_session() else "Still running the live ISO")
    add("User home", os.path.isdir(HOME) and os.access(HOME, os.W_OK), HOME)
    add("Desktop session", os.path.exists("/usr/share/xsessions/lumina.desktop"), "/usr/share/xsessions/lumina.desktop")
    add("Lumina shell", os.path.exists("/usr/bin/lumina-shell"), "/usr/bin/lumina-shell")
    add("Installer helper", os.path.exists("/usr/bin/lumina-install"), "/usr/bin/lumina-install")
    add("Calamares", bool(shutil.which("calamares")), shutil.which("calamares") or "calamares not found")
    add("GRUB theme", os.path.exists("/boot/grub/themes/lumina/theme.txt"), "/boot/grub/themes/lumina/theme.txt")
    add("Safe-graphics recovery", os.path.exists("/etc/grub.d/45_lumina_recovery"),
        "/etc/grub.d/45_lumina_recovery")
    try:
        boot = open("/boot/grub/grub.cfg", errors="ignore").read()
        add("Bootloader configuration", "safe graphics" in boot.lower(),
            "Recovery entry present" if "safe graphics" in boot.lower() else "Run sudo update-grub")
    except Exception:
        add("Bootloader configuration", False, "/boot/grub/grub.cfg unavailable")
    add("Account", bool(user), user)
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


_stats_lock = threading.Lock()
_stats_cache = None
_stats_time = 0.0
_cpu_previous = None


def cpu_load(previous, current):
    """Busy CPU percentage between two cpu_times samples, or None when unknown.

    Unknown is not zero (Master Plan section 9.2): the first sample, a counter
    reset (no positive delta), or missing data returns None so callers show
    "Measuring..." instead of a misleading 0%.  guest/guest_nice are excluded
    (already counted in user/nice), iowait counts as idle, and non-monotonic
    counters (iowait may decrease per kernel docs) are clamped to zero.
    """
    if previous is None or current is None:
        return None
    try:
        fields = [key for key in current._fields if key not in ("guest", "guest_nice")]
        deltas = {key: max(0.0, getattr(current, key) - getattr(previous, key, 0.0)) for key in fields}
    except Exception:
        return None
    total = sum(deltas.values())
    if total <= 0:
        return None
    idle = deltas.get("idle", 0.0) + deltas.get("iowait", 0.0)
    return round(max(0.0, min(100.0, 100.0 * (total - idle) / total)), 1)


def stats():
    global _stats_cache, _stats_time, _cpu_previous
    with _stats_lock:
        now = time.monotonic()
        if _stats_cache is not None and now - _stats_time < 1.0:
            return _stats_cache
        cpu = None
        cores = []
        cpu_available = True
        try:
            cpu = psutil.cpu_times()
            cores = list(psutil.cpu_times(percpu=True) or [])
        except Exception:
            cpu_available = False
        prev = _cpu_previous
        prev_cpu, prev_cores, prev_t = None, [], None
        if isinstance(prev, tuple) and len(prev) >= 2:
            prev_cpu, prev_cores = prev[0], prev[1]
            if len(prev) >= 3:
                prev_t = prev[2]
        # A long gap between samples means the machine was suspended; the
        # first sample after resume is unknown, not a misleading number.
        resumed = prev_t is not None and (now - prev_t) > 120
        cpu_pct = None
        if prev_cpu is not None and cpu is not None and not resumed:
            cpu_pct = cpu_load(prev_cpu, cpu)
        percpu = []
        for i, core in enumerate(cores):
            if prev_cores and i < len(prev_cores) and not resumed:
                percpu.append(cpu_load(prev_cores[i], core))
            else:
                percpu.append(None)
        d = {"cpu": cpu_pct,
             "percpu": percpu,
             "cpuReady": cpu_pct is not None,
             "cpuAvailable": cpu_available,
             "ioReady": bool(_prev_io.get("t"))}
        if cpu is not None:
            _cpu_previous = (cpu, cores, now)
        try:
            io = psutil.disk_io_counters()
        except Exception:
            io = None
        try:
            net = psutil.net_io_counters()
        except Exception:
            net = None
        vm = psutil.virtual_memory()
        d["mem"] = {"used": vm.total - vm.available, "total": vm.total, "percent": vm.percent}
        sw = psutil.swap_memory()
        d["swap"] = {"used": sw.used, "total": sw.total}
        if _prev_io.get("t"):
            dt = max(0.1, now - _prev_io["t"])
            d["diskRead"] = max(0, io.read_bytes - _prev_io["r"]) / dt if (io and _prev_io.get("io_ok", True)) else None
            d["diskWrite"] = max(0, io.write_bytes - _prev_io["w"]) / dt if (io and _prev_io.get("io_ok", True)) else None
            d["netRecv"] = max(0, net.bytes_recv - _prev_io["nr"]) / dt if (net and _prev_io.get("net_ok", True)) else None
            d["netSent"] = max(0, net.bytes_sent - _prev_io["ns"]) / dt if (net and _prev_io.get("net_ok", True)) else None
        else:
            d.update(diskRead=None, diskWrite=None, netRecv=None, netSent=None)
        _prev_io.update(t=now, r=io.read_bytes if io else 0, w=io.write_bytes if io else 0,
                        nr=net.bytes_recv if net else 0, ns=net.bytes_sent if net else 0,
                        io_ok=bool(io), net_ok=bool(net))
        du = shutil.disk_usage("/")
        d["disk"] = {"used": du.used, "total": du.total}
        d["procs"] = len(psutil.pids())
        d["uptime"] = time.time() - psutil.boot_time()
        try:
            fr = psutil.cpu_freq()
            d["freq"] = getattr(fr, "current", None) if fr is not None else None
        except Exception:
            d["freq"] = None
        # Battery and thermal readings are optional: desktops, VMs and older
        # psutil builds may not expose them.  Only real numbers are published.
        try:
            bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
            if bat is not None:
                pct = getattr(bat, "percent", None)
                if isinstance(pct, (int, float)):
                    entry = {"percent": round(float(pct), 1),
                             "plugged": bool(getattr(bat, "power_plugged", False))}
                    secs = getattr(bat, "secsleft", None)
                    # psutil returns a large sentinel for unknown/unlimited; only
                    # publish a remaining-time estimate when it is a real value.
                    if isinstance(secs, int) and 0 <= secs < 7 * 24 * 3600:
                        entry["remainingSeconds"] = secs
                    d["battery"] = entry
        except Exception:
            pass
        try:
            temps = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else None
            if isinstance(temps, dict):
                for entries in temps.values():
                    if not entries:
                        continue
                    cur = getattr(entries[0], "current", None)
                    if isinstance(cur, (int, float)):
                        d["temp"] = round(float(cur), 1)
                        break
        except Exception:
            pass
        _stats_cache, _stats_time = d, now
        return d

_proc_cache = {}

def processes(window_pids):
    out = []
    cores = max(1, psutil.cpu_count() or 1)
    for p in psutil.process_iter(["pid", "name", "username", "memory_info", "status", "cmdline", "nice", "ppid"]):
        try:
            info = p.info
            cpu = _proc_cache.get(p.pid)
            if cpu is None:
                _proc_cache[p.pid] = p
                c = p.cpu_percent(None)
            else:
                c = cpu.cpu_percent(None)
            try:
                io = p.io_counters()
                dio = io.read_bytes + io.write_bytes
            except Exception:
                dio = 0
            out.append({
                "pid": info["pid"], "name": info["name"], "user": info["username"],
                "mem": info["memory_info"].rss if info["memory_info"] else 0,
                "cpu": round(c / cores, 1), "status": info["status"],
                "cmd": " ".join(info["cmdline"] or [])[:300], "nice": info["nice"],
                "ppid": info["ppid"], "io": dio, "app": info["pid"] in window_pids,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    alive = {p["pid"] for p in out}
    for k in list(_proc_cache):
        if k not in alive:
            _proc_cache.pop(k, None)
    return out

def services():
    raw = sh(["systemctl", "list-units", "--type=service", "--all", "--no-pager", "--plain", "--no-legend"], 10)
    res = []
    for l in raw.splitlines():
        parts = l.split(None, 4)
        if len(parts) >= 4:
            res.append({"name": parts[0], "load": parts[1], "active": parts[2], "sub": parts[3],
                        "desc": parts[4] if len(parts) > 4 else ""})
    return res

# ----------------------------------------------------------------- autostart
# Process names behind the XDG autostart entries, so Settings -> Startup apps
# can show each entry's memory footprint and apply a toggle immediately
# (stop the running applet when turned off, start it when turned back on).
AUTOSTART_PROC = {
    "blueman.desktop": ["blueman-applet"],
    "org.kde.kdeconnect.daemon.desktop": ["kdeconnectd"],
    "nm-applet.desktop": ["nm-applet"],
    "print-applet.desktop": ["system-config-printer-applet", "applet.py"],
    "snap-userd-autostart.desktop": ["snap userd", "snap-userd"],
    "xfsettingsd.desktop": ["xfsettingsd"],
    "polkit-mate-authentication-agent-1.desktop": ["polkit-mate-authentication-agent-1"],
    "at-spi-dbus-bus.desktop": ["at-spi-bus-launcher"],
    "pulseaudio.desktop": ["start-pulseaudio-x11"],
    "org.gnome.SettingsDaemon.DiskUtilityNotify.desktop": ["gsd-disk-utility-notify"],
}


def _autostart_names(fid, exec_line=""):
    names = list(AUTOSTART_PROC.get(fid, []))
    parts = (exec_line or "").strip().split()
    if parts:
        base = os.path.basename(parts[0])
        if base and base not in names:
            names.append(base)
    return names


def _autostart_procs(names):
    out = []
    me = os.getpid()
    for pr in psutil.process_iter(["pid", "cmdline"]):
        try:
            if pr.info["pid"] == me:
                continue
            argv = pr.info["cmdline"] or []
            if not argv:
                continue
            # Match executable / script basenames only (never a substring of
            # a shell command line, which would kill unrelated terminals).
            bases = [os.path.basename(a) for a in argv[:3]]
            hit = any(b in names for b in bases)
            if not hit and "snap userd" in names:
                hit = os.path.basename(argv[0]) == "snap" and "userd" in argv
            if hit:
                out.append(pr)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return out


def autostart_list():
    items = {}
    dirs = ["/etc/xdg/autostart", os.path.join(HOME, ".config/autostart")]
    for d in dirs:
        for f in glob.glob(os.path.join(d, "*.desktop")):
            cp = configparser.RawConfigParser(strict=False)
            try:
                cp.read(f, encoding="utf-8")
                e = cp["Desktop Entry"]
            except Exception:
                continue
            b = os.path.basename(f)
            it = items.get(b, {"id": b})
            it["name"] = e.get("Name", it.get("name", b))
            it["icon"] = e.get("Icon", it.get("icon", ""))
            it["comment"] = e.get("Comment", it.get("comment", ""))
            it["_exec"] = e.get("Exec", it.get("_exec", ""))
            hidden = e.get("Hidden", "false").lower() == "true"
            it["enabled"] = not hidden
            only = e.get("OnlyShowIn", "")
            it["system"] = d.startswith("/etc")
            if only and "XFCE" not in only and "Lumina" not in only:
                continue
            items[b] = it
    for it in items.values():
        try:
            rss = sum(p.memory_info().rss for p in _autostart_procs(_autostart_names(it["id"], it.get("_exec", ""))))
            it["memory"] = int(round(rss / (1024 * 1024)))
        except Exception:
            it["memory"] = 0
        it.pop("_exec", None)
    return sorted(items.values(), key=lambda x: x["name"].lower())

def autostart_set(fid, enabled):
    user_dir = os.path.join(HOME, ".config/autostart")
    os.makedirs(user_dir, exist_ok=True)
    src = os.path.join(user_dir, fid)
    if not os.path.exists(src):
        sysf = os.path.join("/etc/xdg/autostart", fid)
        if os.path.exists(sysf):
            shutil.copy(sysf, src)
        else:
            return False
    lines = [l for l in open(src).read().splitlines() if not l.startswith("Hidden=")]
    out = []
    for l in lines:
        out.append(l)
        if l.strip() == "[Desktop Entry]":
            out.append("Hidden=%s" % ("false" if enabled else "true"))
    open(src, "w").write("\n".join(out) + "\n")
    # Apply now instead of waiting for the next sign-in: stop the running
    # applet when turned off, start it when turned back on.
    exec_line = ""
    for l in out:
        if l.startswith("Exec="):
            exec_line = l[5:]
            break
    names = _autostart_names(fid, exec_line)
    try:
        if not enabled:
            for pr in _autostart_procs(names):
                try:
                    pr.terminate()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
        elif not _autostart_procs(names):
            spawn(["dex", "-e", "Lumina", "-e", "XFCE", src])
    except Exception:
        pass
    return True

# ----------------------------------------------------------------- files
XDG_DIRS = ["DESKTOP", "DOCUMENTS", "DOWNLOAD", "PICTURES", "MUSIC", "VIDEOS"]
_PLACES_CACHE = {"t": 0.0, "data": None}


def places():
    now = time.time()
    if _PLACES_CACHE["data"] is not None and now - _PLACES_CACHE["t"] < 60:
        return [dict(p) for p in _PLACES_CACHE["data"]]
    res = [{"name": "Home", "path": HOME, "icon": "home"}]
    names = {"DESKTOP": "Desktop", "DOCUMENTS": "Documents", "DOWNLOAD": "Downloads",
             "PICTURES": "Pictures", "MUSIC": "Music", "VIDEOS": "Videos"}
    for k in XDG_DIRS:
        p = sh(["xdg-user-dir", k])
        if not p or p.rstrip("/") == HOME:
            p = os.path.join(HOME, names[k])
        if p:
            os.makedirs(p, exist_ok=True)
            res.append({"name": names[k], "path": p, "icon": k.lower()})
    trash = os.path.join(HOME, ".local/share/Trash/files")
    os.makedirs(trash, exist_ok=True)
    res.append({"name": "Trash", "path": trash, "icon": "trash"})
    _PLACES_CACHE.update(t=now, data=res)
    return [dict(p) for p in res]

def drives():
    out = []
    raw = sh(["lsblk", "-J", "-b", "-o", "NAME,PATH,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINT,RM,HOTPLUG,PARTTYPENAME"])
    try:
        data = json.loads(raw)
    except Exception:
        data = {"blockdevices": []}
    def walk(devs):
        for d in devs:
            if d.get("type") in ("part", "rom") or (d.get("type") == "disk" and d.get("fstype")):
                fs = d.get("fstype") or ""
                mp = d.get("mountpoint")
                if fs in ("", "swap", "squashfs") or (mp or "").startswith(("/boot", "/run/live", "/usr/lib/live")):
                    if not (d.get("type") == "rom" and fs):
                        pass
                if fs and fs not in ("swap", "squashfs", "LVM2_member", "crypto_LUKS") and mp != "[SWAP]":
                    label = d.get("label") or ""
                    windows = fs in ("ntfs", "ntfs3") and os.path.isdir(os.path.join(mp or "/nonexistent", "Windows"))
                    if mp == "/":
                        name = "System"
                    elif fs in ("ntfs", "ntfs3"):
                        name = (label or "Windows") + (" (C:)" if windows or not label else "")
                    else:
                        name = label or (os.path.basename(mp) if mp else d["name"])
                    used = free = 0
                    if mp:
                        try:
                            u = shutil.disk_usage(mp)
                            used, free = u.used, u.free
                        except Exception:
                            pass
                    if (mp or "").startswith(("/boot", "/run/live", "/usr/lib/live")):
                        continue
                    out.append({"name": name, "dev": d["path"], "fs": fs, "size": int(d.get("size") or 0),
                                "mount": mp, "used": used, "free": free, "removable": bool(d.get("rm") or d.get("hotplug"))})
            walk(d.get("children") or [])
    walk(data.get("blockdevices", []))
    return out

def mount_dev(dev):
    rc, out = sh_rc(["udisksctl", "mount", "-b", dev, "--no-user-interaction"], 30)
    if rc != 0:
        rc, out = sh_rc(["udisksctl", "mount", "-b", dev], 60)
    m = re.search(r" at (.+?)\.?$", out)
    path = m.group(1) if m else None
    ok = rc == 0
    return {"ok": ok, "path": path, "mount": path, "msg": out,
            "error": "" if ok else (out or "Could not mount the drive")}

def safe_path(p):
    p = os.path.abspath(os.path.expanduser(p or HOME))
    return p

def safe_name(name, default=""):
    """Validate a single file or folder name (no path separators or dot names)."""
    name = str(name if name is not None else "").strip()
    if not name and default:
        name = default
    if (not name or name in (".", "..") or re.search(r'[\\/\x00-\x1f\x7f]', name)
            or len(name.encode("utf-8")) > 255):
        raise ValueError("Invalid name")
    return name

def list_dir(path, hidden=False):
    path = safe_path(path)
    res = []
    try:
        with os.scandir(path) as it:
            for e in it:
                if not hidden and e.name.startswith("."):
                    continue
                try:
                    st = e.stat(follow_symlinks=True)
                    isdir = e.is_dir(follow_symlinks=True)
                except Exception:
                    continue
                mime = "inode/directory" if isdir else (mimetypes.guess_type(e.name)[0] or "application/octet-stream")
                desktop = desktop_entry(e.path) if e.name.lower().endswith(".desktop") else None
                res.append({"name": desktop["name"] if desktop else e.name, "path": e.path, "dir": isdir,
                            "size": st.st_size, "mtime": st.st_mtime, "mime": mime, "link": e.is_symlink(),
                            "desktopApp": desktop})
    except PermissionError:
        return {"ok": False, "error": "Permission denied", "path": path, "items": [], "status": 403}
    except FileNotFoundError:
        return {"ok": False, "error": "Folder not found", "path": path, "items": [], "status": 404}
    res.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    du = None
    try:
        u = shutil.disk_usage(path)
        du = {"free": u.free, "total": u.total}
    except Exception:
        pass
    return {"path": path, "items": res, "parent": os.path.dirname(path) if path != "/" else None, "usage": du}

_RECENT_CACHE = {"t": 0.0, "items": None}
_RECENT_TTL = 3.0


def recent_files(limit=12):
    f = os.path.join(HOME, ".local/share/recently-used.xbel")
    cache = globals().get("_RECENT_CACHE")
    now = time.time()
    if cache and cache.get("items") is not None and now - cache.get("t", 0) < globals().get("_RECENT_TTL", 3.0):
        return cache["items"][:limit]
    items = []
    try:
        data = open(f, encoding="utf-8").read()
        for m in re.finditer(r'<bookmark href="([^"]+)"[^>]*modified="([^"]+)"', data):
            u = urllib.parse.unquote(m.group(1))
            if u.startswith("file://"):
                p = u[7:]
                if os.path.exists(p) and not os.path.isdir(p):
                    items.append({"path": p, "name": os.path.basename(p), "modified": m.group(2),
                                  "mime": mimetypes.guess_type(p)[0] or ""})
    except Exception:
        pass
    items.sort(key=lambda x: x["modified"], reverse=True)
    seen, out = set(), []
    for i in items:
        if i["path"] in seen:
            continue
        seen.add(i["path"])
        out.append(i)
    out = out[:50]
    if cache is not None:
        cache.update(t=now, items=out)
    return out[:limit]

def add_recent(path):
    try:
        globals().get("_RECENT_CACHE", {}).update(t=0.0)
    except Exception:
        pass
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk, GLib
        def _add():
            Gtk.RecentManager.get_default().add_item("file://" + urllib.parse.quote(path))
            return False
        GLib.idle_add(_add)
    except Exception:
        pass

_HOME_INDEX = {"t": 0.0, "items": None}
_HOME_INDEX_TTL = 10.0


def _home_index():
    """Bounded listing of the home folder for /api/fs/search.

    Walking the home directory on every search keystroke took up to 1.5 s;
    the listing is cached for a few seconds and each query filters it in
    memory instead.
    """
    cache = globals().get("_HOME_INDEX")
    now = time.time()
    if cache and cache.get("items") is not None and now - cache.get("t", 0) < globals().get("_HOME_INDEX_TTL", 10.0):
        return cache["items"]
    items = []
    start = time.time()
    for root, dirs, files in os.walk(HOME):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__")]
        for n in dirs:
            items.append((n, os.path.join(root, n), True))
        for n in files:
            items.append((n, os.path.join(root, n), False))
        if time.time() - start > 1.5:
            break
    if cache is not None:
        cache.update(t=now, items=items)
    return items


def search_files(q, limit=40):
    q = q.lower()
    out = []
    for n, p, isdir in _home_index():
        if q in n.lower():
            out.append({"name": n, "path": p, "dir": isdir,
                        "mime": mimetypes.guess_type(n)[0] or ""})
            if len(out) >= limit:
                break
    return out

def desktop_entry(path):
    """Read a .desktop file for the custom desktop and Files app."""
    cp = configparser.RawConfigParser(strict=False)
    try:
        cp.read(path, encoding="utf-8")
        e = cp["Desktop Entry"]
        if e.get("Type", "Application") != "Application":
            return None
        name = e.get("Name", os.path.basename(path))
        icon = e.get("Icon", "")
        program = e.get("Exec", "").replace(" %f", "").replace(" %F", "").replace(" %u", "").replace(" %U", "")
        return {"id": os.path.basename(path), "name": name, "icon": icon, "exec": program.strip()}
    except Exception:
        return None


def launch_terminal(mode="standard", cwd=None):
    start = safe_path(cwd) if cwd else None
    if start and not os.path.isdir(start):
        start = None
    term_bin = "/usr/bin/lumina-terminal" if os.path.exists("/usr/bin/lumina-terminal") else (shutil.which("lumina-terminal") or "")
    if term_bin:
        argv = [term_bin, "--kali"] if mode == "kali" else [term_bin]
        spawn(argv, cwd=start or HOME)
        return {"ok": True, "mode": mode, "launcher": term_bin, "cwd": start or HOME}
    for alt in ["xfce4-terminal", "x-terminal-emulator", "gnome-terminal", "mate-terminal", "lxterminal", "xterm"]:
        if shutil.which(alt):
            argv = [alt]
            if alt in ("xfce4-terminal", "lxterminal"):
                argv += ["--working-directory=" + (start or HOME)]
            spawn(argv, cwd=start or HOME)
            return {"ok": True, "mode": mode, "fallback": alt, "cwd": start or HOME}
    return {"ok": False, "error": "No terminal emulator found"}


def open_path(path):
    path = safe_path(path)
    low = path.lower()
    if low.endswith(".desktop"):
        entry = desktop_entry(path)
        if entry and entry["exec"]:
            try:
                spawn(shlex.split(entry["exec"]), cwd=os.path.dirname(path))
                return {"ok": True, "via": "desktop"}
            except Exception as e:
                return {"ok": False, "error": str(e)}
    if low.endswith((".exe", ".msi", ".bat")):
        if shutil.which("wine"):
            argv = ["wine", "start", "/unix", path] if low.endswith(".msi") else ["wine", path]
            spawn(argv, cwd=os.path.dirname(path))
            notify(_t("notif.backend.win_start.title", "Starting Windows program"), os.path.basename(path),
                   "lumina-windows", "Windows programs")
            return {"ok": True, "via": "wine"}
        spawn(["lumina-app", "compat", "--setup-wine", path])
        notify(_t("notif.backend.win_missing.title", "Windows programs aren't set up"),
               _t("notif.backend.win_missing.body", "Opening Compatibility Wizard to set up Wine..."),
               "lumina-windows", "Windows programs")
        return {"ok": False, "error": "wine missing"}
    if low.endswith(".appimage"):
        try:
            os.chmod(path, os.stat(path).st_mode | 0o111)
            spawn([path], cwd=os.path.dirname(path))
            notify(_t("notif.backend.appimage_start.title", "Starting AppImage"), os.path.basename(path),
                   "lumina-store", "AppImage")
            return {"ok": True, "via": "appimage"}
        except Exception as e:
            notify(_t("notif.backend.appimage_error.title", "AppImage launch error"), str(e), "lumina-store", "AppImage")
            return {"ok": False, "error": str(e)}
    if low.endswith(".apk"):
        if shutil.which("waydroid") and not os.path.exists("/run/live/medium"):
            spawn(["lumina-android", "install", path] if os.path.exists("/usr/bin/lumina-android")
                  else ["waydroid", "app", "install", path])
            return {"ok": True, "via": "waydroid"}
        if shutil.which("waydroid"):
            notify(_t("notif.backend.android_live.title", "Android apps are unavailable in the live session"),
                   _t("notif.backend.android_live.body", "Install LuminaOS to disk, then open Android setup in Compatibility Wizard."),
                   "lumina-android", "Android")
            return {"ok": False, "error": "waydroid requires an installed system"}
        spawn(["lumina-app", "compat", "--setup-android"])
        notify(_t("notif.backend.android_missing.title", "Android apps aren't set up"),
               _t("notif.backend.android_missing.body", "Open Compatibility Wizard to set up Android support."),
               "lumina-android", "Android")
        return {"ok": False, "error": "waydroid missing"}
    if low.endswith((".deb", ".flatpakref", ".flatpak", ".snap", ".rpm")):
        spawn(["lumina-app", "store", "--install-file", path])
        return {"ok": True, "via": "store"}
    if low.endswith((".dmg", ".pkg")):
        notify(_t("notif.backend.macos.title", "macOS package"),
               _t("notif.backend.macos.body", "{name} (Opening Compatibility Wizard)", name=os.path.basename(path)),
               "lumina-about", "macOS")
        spawn(["lumina-app", "compat", "--mac-file", path])
        return {"ok": True, "via": "compat-mac"}
    if os.path.isdir(path):
        spawn(["lumina-app", "files", path])
        return {"ok": True}
    add_recent(path)
    spawn(["xdg-open", path])
    return {"ok": True}

HELP_DOC_DIRS = ("/usr/share/doc/lumina-os", os.path.join(ROOT, "docs"), os.path.join(os.path.dirname(ROOT), "doc", "lumina-os"))
HELP_DOCS = (
    ("guide", "USER-GUIDE.md", "LuminaOS User Guide"),
    ("guide_ur", "USER-GUIDE-UR.md", "LuminaOS User Guide (Urdu)"),
    ("ai_quick", "AI_QUICKSTART.md", "AI Quick Start"),
    ("ai_readme", "AI_ASSISTANT_README.md", "AI Assistant Manual"),
)


def help_guide():
    """Locate the installed user guides and pick the default for the UI language."""
    lang = str(get_settings().get("language") or "en")
    guides = []
    for gid, name, title in HELP_DOCS:
        for d in HELP_DOC_DIRS:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                guides.append({"id": gid, "path": p, "title": title, "language": "ur" if gid == "guide_ur" else "en"})
                break
    by_id = {g["id"]: g for g in guides}
    pick = by_id.get("guide_ur") if lang == "ur" and "guide_ur" in by_id else by_id.get("guide")
    if not pick:
        return {"ok": False, "error": "The user guide is not installed on this system.", "language": lang, "guides": guides}
    return {"ok": True, "path": pick["path"], "language": pick["language"], "guides": guides}


def trash(paths):
    ok = True
    for p in paths:
        rc, _ = sh_rc(["gio", "trash", p])
        ok = ok and rc == 0
    return ok

def empty_trash():
    rc, _out = sh_rc(["gio", "trash", "--empty"], 30)
    return rc == 0


def trash_restore(original):
    """Restore an item trashed by gio using its .trashinfo metadata."""
    original = os.path.abspath(safe_path(original))
    info_dir = os.path.join(HOME, ".local/share/Trash/info")
    files_dir = os.path.join(HOME, ".local/share/Trash/files")
    try:
        names = os.listdir(info_dir)
    except Exception:
        return False
    for name in names:
        if not name.endswith(".trashinfo"):
            continue
        try:
            data = open(os.path.join(info_dir, name), encoding="utf-8", errors="ignore").read()
            line = next((l for l in data.splitlines() if l.startswith("Path=")), "")
            if urllib.parse.unquote(line[5:]) == original:
                src = os.path.join(files_dir, name[:-10])
                os.makedirs(os.path.dirname(original), exist_ok=True)
                shutil.move(src, original)
                os.remove(os.path.join(info_dir, name))
                return True
        except Exception:
            continue
    return False

def copy_paths(paths, dest, move=False, conflict="rename"):
    dest = safe_path(dest)
    done = []
    for p in paths:
        name = os.path.basename(p.rstrip("/"))
        target = os.path.join(dest, name)
        base, ext = os.path.splitext(name)
        exists = os.path.exists(target) and os.path.abspath(p) != os.path.abspath(target)
        if conflict == "skip" and exists:
            continue
        i = 2
        while exists and conflict != "replace":
            target = os.path.join(dest, "%s (%d)%s" % (base, i, ext))
            i += 1
            exists = os.path.exists(target)
        if os.path.abspath(p) == os.path.abspath(target):
            if move:
                continue
            target = os.path.join(dest, "%s - Copy%s" % (base, ext))
        if move:
            shutil.move(p, target)
        elif os.path.isdir(p):
            shutil.copytree(p, target, symlinks=True, dirs_exist_ok=(conflict == "replace"))
        else:
            shutil.copy2(p, target)
        done.append(target)
    return done


def archive_extract(path, dest):
    path, dest = safe_path(path), safe_path(dest)
    if not os.path.isfile(path):
        raise ValueError("Archive not found")
    os.makedirs(dest, exist_ok=True)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for member in z.namelist():
                target = os.path.abspath(os.path.join(dest, member))
                if not target.startswith(os.path.abspath(dest) + os.sep) and target != os.path.abspath(dest):
                    raise ValueError("Archive contains an unsafe path")
            z.extractall(dest)
        return True
    try:
        with tarfile.open(path) as t:
            root = os.path.abspath(dest)
            for member in t.getmembers():
                target = os.path.abspath(os.path.join(root, member.name))
                if (member.issym() or member.islnk() or target != root and
                        not target.startswith(root + os.sep)):
                    raise ValueError("Archive contains an unsafe path")
            t.extractall(dest)
        return True
    except tarfile.TarError:
        raise ValueError("Unsupported archive format")


def archive_create(paths, dest, name):
    dest = safe_path(dest)
    name = os.path.basename(str(name or "Archive.zip"))
    if not name.lower().endswith(".zip"):
        name += ".zip"
    target = os.path.join(dest, name)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            p = safe_path(p)
            if os.path.isdir(p):
                for root, _dirs, files in os.walk(p):
                    for f in files:
                        full = os.path.join(root, f)
                        z.write(full, os.path.relpath(full, os.path.dirname(p)))
            elif os.path.isfile(p):
                z.write(p, os.path.basename(p))
    return target


def file_permissions(path):
    path = safe_path(path)
    st = os.stat(path)
    try:
        owner = pwd.getpwuid(st.st_uid).pw_name
    except Exception:
        owner = str(st.st_uid)
    return {"path": path, "mode": st.st_mode & 0o777, "octal": "%03o" % (st.st_mode & 0o777),
            "owner": owner, "uid": st.st_uid, "gid": st.st_gid}


def set_file_permissions(path, mode):
    path = safe_path(path)
    value = int(str(mode), 8) if isinstance(mode, str) else int(mode)
    if value < 0 or value > 0o777:
        raise ValueError("Permission mode must be between 000 and 777")
    os.chmod(path, value)
    return file_permissions(path)

# ----------------------------------------------------------------- audio / net / display
_AUDIO_CACHE = {"t": 0.0, "data": None}
_NET_CACHE = {"t": 0.0, "data": None}
_BT_CACHE = {"t": 0.0, "data": None}
_PERF_CACHE_TTL = 5.0
_BT_CACHE_TTL = 30.0


def _bt_cache_clear():
    cache = globals().get("_BT_CACHE")
    if cache is not None:
        cache.update(t=0.0, data=None)


def audio_get():
    now = time.time()
    cache = globals().get("_AUDIO_CACHE")
    if cache and cache.get("data") is not None and now - cache.get("t", 0) < globals().get("_PERF_CACHE_TTL", 5.0):
        return dict(cache["data"])
    res = {"available": False, "volume": 0, "muted": True}
    out = sh(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
    m = re.search(r"Volume:\s*([\d.]+)", out)
    if m:
        res = {"available": True, "volume": round(float(m.group(1)) * 100), "muted": "MUTED" in out}
    else:
        out = sh(["pactl", "get-sink-volume", "@DEFAULT_SINK@"], 4)
        m = re.search(r"(\d+)%", out)
        if m:
            mute = "yes" in sh(["pactl", "get-sink-mute", "@DEFAULT_SINK@"], 4)
            res = {"available": True, "volume": int(m.group(1)), "muted": mute}
    if cache is not None:
        cache.update(t=now, data=res)
    return dict(res)

def audio_set(volume=None, muted=None):
    ok = True
    err = ""
    if volume is not None:
        v = max(0, min(100, int(volume)))
        rc, out = sh_rc(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "%d%%" % v], 5)
        if rc != 0:
            rc, out = sh_rc(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "%d%%" % v], 4)
        if rc != 0:
            ok = False
            err = out or "Could not change the volume"
    if muted is not None:
        rc, out = sh_rc(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if muted else "0"], 5)
        if rc != 0:
            rc, out = sh_rc(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if muted else "0"], 4)
        if rc != 0:
            ok = False
            err = err or out or "Could not change mute"
    globals().get("_AUDIO_CACHE", {}).update(t=0.0, data=None)
    a = audio_get()
    ok = ok and bool(a.get("available"))
    a.update({"ok": ok, "error": "" if ok else (err or "No audio output is available")})
    HUB.emit("audio", a)
    return a

def net_get():
    now = time.time()
    cache = globals().get("_NET_CACHE")
    if cache and cache.get("data") is not None and now - cache.get("t", 0) < globals().get("_PERF_CACHE_TTL", 5.0):
        return dict(cache["data"])
    res = {"available": bool(shutil.which("nmcli")), "devices": [], "wifi": [], "enabled": True, "primary": None}
    if not res["available"]:
        if cache is not None:
            cache.update(t=now, data=res)
        return dict(res)
    res["enabled"] = sh(["nmcli", "networking"]) == "enabled"
    for l in sh(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev"]).splitlines():
        p = l.split(":")
        if len(p) >= 4 and p[1] in ("ethernet", "wifi"):
            d = {"device": p[0], "type": p[1], "state": p[2], "connection": p[3]}
            res["devices"].append(d)
            if p[2] == "connected" and not res["primary"]:
                res["primary"] = d
    if any(d["type"] == "wifi" for d in res["devices"]):
        for l in sh(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list"], 8).splitlines():
            p = l.split(":")
            if len(p) >= 4 and p[1]:
                res["wifi"].append({"active": p[0] == "*", "ssid": p[1], "signal": int(p[2] or 0), "secure": bool(p[3])})
    # 1.0.1 fix #6: iproute2 is optional; prefer NetworkManager, then `ip`,
    # then `hostname -I`, so the panel always shows an address.
    ip = ""
    for l in sh(["nmcli", "-g", "IP4.ADDRESS", "dev", "show"], 6).splitlines():
        if l and "/" in l:
            ip = l.split("/")[0]
            break
    if not ip:
        out = sh(["ip", "-4", "-o", "addr", "show", "scope", "global"])
        for l in out.splitlines():
            parts = l.split()
            if len(parts) > 3 and "/" in parts[3]:
                ip = parts[3].split("/")[0]
                break
    if not ip:
        out = sh(["hostname", "-I"])
        ip = out.split()[0] if out.split() else ""
    res["ip"] = ip
    if cache is not None:
        cache.update(t=now, data=res)
    return dict(res)

def bt_devices():
    """Paired Bluetooth devices from bluetoothctl (name, address, connected)."""
    if not shutil.which("bluetoothctl"):
        return []
    out = sh(["bluetoothctl", "--timeout", "2", "devices", "Paired"], 4)
    devs = []
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) >= 2 and parts[0] == "Device":
            addr = parts[1]
            name = parts[2] if len(parts) > 2 else addr
            devs.append({"address": addr, "name": name, "connected": False})
    info = sh(["bluetoothctl", "--timeout", "2", "info"], 4)
    # A single info dump lists every known device; mark connected ones.
    cur = None
    for line in info.splitlines():
        s = line.strip()
        if s.startswith("Device "):
            cur = s.split()[1]
            for d in devs:
                if d["address"] == cur:
                    break
        elif cur and s.startswith("Connected: yes"):
            for d in devs:
                if d["address"] == cur:
                    d["connected"] = True
            cur = None
    return devs

def bt_get():
    now = time.time()
    cache = globals().get("_BT_CACHE")
    if cache and cache.get("data") is not None and now - cache.get("t", 0) < globals().get("_BT_CACHE_TTL", 30.0):
        return dict(cache["data"])
    has_radio = os.path.isdir("/sys/class/bluetooth") and bool(os.listdir("/sys/class/bluetooth"))
    has_tool = bool(shutil.which("bluetoothctl"))
    res = {"available": has_radio, "enabled": False, "devices": []}
    if not has_radio:
        # No adapter: never wait on bluetoothctl (it blocks ~25 s when bluetoothd is down).
        if cache is not None:
            cache.update(t=now, data=res)
        return dict(res)
    active = True
    if shutil.which("systemctl"):
        active = sh(["systemctl", "is-active", "bluetooth"], 2).strip() == "active"
    if not active:
        if cache is not None:
            cache.update(t=now, data=res)
        return dict(res)
    enabled = False
    if shutil.which("rfkill"):
        out = sh(["rfkill", "list", "bluetooth"], 2)
        enabled = bool(out) and "Soft blocked: yes" not in out and "Hard blocked: yes" not in out
    if not enabled and has_tool:
        out = sh(["bluetoothctl", "--timeout", "2", "show"], 4)
        enabled = "Powered: yes" in out
    res["enabled"] = enabled
    res["devices"] = bt_devices()
    if cache is not None:
        cache.update(t=now, data=res)
    return dict(res)

def bt_set(enabled):
    """Power the Bluetooth radio on or off (the switch on the Bluetooth page)."""
    used = False
    last_err = ""
    if shutil.which("bluetoothctl"):
        rc, msg = sh_rc(["bluetoothctl", "power", "on" if enabled else "off"], 15)
        used = True
        if rc != 0:
            last_err = msg
    if shutil.which("rfkill"):
        rc2, msg2 = sh_rc(["rfkill", "unblock" if enabled else "block", "bluetooth"], 10)
        used = True
        if rc2 != 0 and not last_err:
            last_err = msg2
    if not used:
        return {"ok": False, "error": "BlueZ (bluetoothctl) and rfkill are not installed",
                "available": False, "enabled": False, "devices": []}
    _bt_cache_clear()
    state = bt_get()
    if state["enabled"] != bool(enabled) and os.path.exists(PKG_HELPER):
        # The radio may be soft-blocked or bluetoothd stopped; the privileged
        # helper runs the full rfkill + systemctl + bluetoothctl sequence.
        rc3, msg3 = sh_rc(priv_prefix() + ["bt-enable" if enabled else "bt-disable"], 30)
        if rc3 != 0 and not last_err:
            last_err = msg3
        _bt_cache_clear()
        state = bt_get()
    ok = state["enabled"] == bool(enabled)
    if not ok:
        # The radio did not follow the unprivileged call (for example the
        # bluetooth service is stopped): let the privileged helper start or
        # stop the service and power the adapter.
        rc3, msg3 = sh_rc(priv_prefix() + ["bt-enable" if enabled else "bt-disable"], 40)
        if rc3 == 0:
            _bt_cache_clear()
            state = bt_get()
            ok = state["enabled"] == bool(enabled)
        if not ok and not last_err:
            last_err = msg3
    state.update({"ok": ok, "error": "" if ok else (last_err or "Could not change the Bluetooth radio state")})
    return state

def bt_action(action, address=""):
    """Pair, connect, disconnect or forget a Bluetooth device via the helper."""
    address = (address or "").strip()
    valid = bool(re.fullmatch(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", address))
    cmd_map = {
        "pair": (["bt-pair", address], 90),
        "connect": (["bt-connect", address], 40),
        "disconnect": (["bt-disconnect", address], 30),
        "remove": (["bt-remove", address], 30),
    }
    if action in cmd_map:
        if not valid:
            return {"ok": False, "error": "Invalid Bluetooth address"}
        args, timeout = cmd_map[action]
        rc, out = sh_rc(priv_prefix() + args, timeout)
        _bt_cache_clear()
        ok = rc == 0
        return {"ok": ok, "msg": out, "devices": bt_devices(),
                "error": "" if ok else (out or "Bluetooth action failed")}
    if action == "scan":
        if not shutil.which("bluetoothctl"):
            return {"ok": False, "error": "BlueZ is not installed", "found": [], "available": False}
        out = sh(["bluetoothctl", "--timeout", "6", "scan", "on"], 12)
        paired = {d["address"] for d in bt_devices()}
        found, seen = [], set()
        for line in out.splitlines():
            m = re.search(r"\[NEW\] Device ([0-9A-Fa-f:]{17}) (.+)$", line)
            if m and m.group(1) not in seen and m.group(1) not in paired:
                seen.add(m.group(1))
                found.append({"address": m.group(1), "name": m.group(2).strip()})
        return {"ok": True, "found": found}
    return {"ok": False, "error": "Unknown Bluetooth action"}

def compat_info():
    """Installed compatibility layers and platform capabilities for the wizard and check page."""
    kali_repo = os.path.exists("/etc/apt/sources.list.d/kali.list")
    tools = [t for t in ("nmap", "wireshark", "metasploit-framework", "burpsuite", "john", "hydra", "aircrack-ng", "sqlmap") if shutil.which(t)]
    session = os.environ.get("XDG_SESSION_TYPE") or ("wayland" if os.environ.get("WAYLAND_DISPLAY") else "x11")
    try:
        ptr = pointer_devices()
    except Exception:
        ptr = []
    binderfs = "binder" in sh(["cat", "/proc/filesystems"], 5)
    binder_devices = [n for n in ("binder", "vndbinder", "hwbinder") if os.path.exists("/dev/" + n)]
    android_profiles = (
        {"id": "default", "name": "Default (tablet / desktop)", "width": 0, "height": 0,
         "note": "Waydroid's default window size."},
        {"id": "iphone18promax", "name": "iPhone 18 Pro Max (phone)", "width": 480, "height": 1040,
         "note": "Phone-shaped Android window (19.5:9) for Android apps. iOS (IPA) apps cannot run on LuminaOS."},
    )
    try:
        android_profile = get_settings().get("androidProfile", "default")
    except Exception:
        android_profile = "default"
    if android_profile not in [p["id"] for p in android_profiles]:
        android_profile = "default"
    return {
        "apt": bool(shutil.which("apt-get")),
        "wine": bool(shutil.which("wine")),
        "wineVersion": sh(["wine", "--version"]) if shutil.which("wine") else "",
        "winePrefix": os.path.isdir(os.path.join(HOME, ".wine")),
        "bottles": bool(shutil.which("bottles")) or os.path.exists("/var/lib/flatpak/app/com.usebottles.bottles"),
        "proton": bool(shutil.which("steam")),
        "waydroid": bool(shutil.which("waydroid")),
        "waydroidImage": os.path.exists("/var/lib/waydroid/waydroid.cfg") and os.path.isdir("/var/lib/waydroid/rootfs"),
        "waydroidLive": bool(shutil.which("waydroid")) and os.path.exists("/run/live/medium"),
        "binder": binderfs or len(binder_devices) == 3,
        "binderfs": binderfs,
        "binderDevices": binder_devices,
        "androidProfile": android_profile,
        "androidProfiles": [dict(p) for p in android_profiles],
        "flatpak": bool(shutil.which("flatpak")),
        "sessionType": session,
        "wayland": bool(os.environ.get("WAYLAND_DISPLAY")),
        "weston": bool(shutil.which("weston")),
        "snap": bool(shutil.which("snap")),
        "appimage": bool(shutil.which("appimaged")) or os.path.isdir(os.path.join(HOME, "Applications")),
        "darling": bool(shutil.which("darling")),
        "alien": bool(shutil.which("alien")),
        "kali": kali_repo or bool(tools),
        "kaliRepo": kali_repo,
        "kaliTools": tools,
        "touchpad": any(d["touchpad"] for d in ptr),
        "pointerDevices": len(ptr),
    }

def system_check():
    """Scan what this PC can do today: document, media, compatibility and system work."""
    def has(name):
        return bool(find_bin(name))
    def add(cat, name, ok, detail, hint=""):
        checks.append({"cat": cat, "name": name, "ok": bool(ok), "detail": str(detail), "hint": hint})
    checks = []
    live = os.path.exists("/run/live/medium")
    base = installed_boot_checks()
    add("System", "Installed system", not live, "Running from disk" if not live else "Running the live ISO",
        "Install LuminaOS to disk for full support")
    add("System", "Desktop shell", os.path.exists("/usr/bin/lumina-shell"), "/usr/bin/lumina-shell")
    add("System", "Core system checks", base.get("ok"), "%d/%d checks OK" % (
        sum(1 for c in base.get("checks", []) if c.get("ok")), len(base.get("checks", []))))
    # Internet + work
    browser = next((b for b in ("firefox-esr", "firefox", "chromium", "chromium-browser") if has(b)), "")
    add("Work", "Web browser", browser, browser or "No browser installed", "Get Firefox from the Store")
    add("Work", "Office suite (Writer, Calc, Impress)", has("libreoffice") or os.path.exists("/usr/bin/libreoffice"),
        "LibreOffice installed" if has("libreoffice") else "Not installed", "Install LibreOffice from the Store")
    add("Work", "Email & calendar", has("thunderbird") or has("evolution"), "Thunderbird" if has("thunderbird") else "Not installed",
        "Install Thunderbird from the Store")
    add("Work", "PDF and document viewer", has("evince") or has("okular"), "Evince" if has("evince") else "Not installed",
        "Install Document Viewer from the Store")
    add("Work", "Plain-text editor", has("lumina-app") or has("gedit") or has("mousepad"),
        "Lumina Notepad" if os.path.exists("/usr/share/lumina/ui/apps/notepad.html") else "Available",
        "Built-in Notepad opens text files")
    add("Work", "Scanner", has("simple-scan") or has("xsane") or has("scanimage"),
        "Simple Scan" if has("simple-scan") else "Not installed", "Install Document Scanner from the Store")
    add("Work", "Printer (CUPS)", has("lpstat") and has("cupsd"), "CUPS ready" if has("lpstat") else "Not installed",
        "Settings > Printers & scanners")
    # Media
    add("Media", "Video & music player", has("vlc") or has("mpv") or has("totem"),
        "VLC" if has("vlc") else "Not installed", "Install VLC from the Store")
    add("Media", "Image editor", has("gimp") or has("krita"), "GIMP" if has("gimp") else "Not installed",
        "Install GIMP from the Store")
    add("Media", "Photos viewer", os.path.exists("/usr/share/lumina/ui/apps/photos.html"), "Lumina Photos")
    # Compatibility
    compat = compat_info()
    add("Compatibility", "Windows programs (Wine)", compat["wine"], compat["wineVersion"] or "Not installed",
        "Compatibility Wizard > Set up Wine")
    add("Compatibility", "Linux apps (Flatpak / Flathub)", compat["flatpak"], "Installed" if compat["flatpak"] else "Not installed",
        "Compatibility Wizard > Configure Flatpak")
    add("Compatibility", "Portable Linux apps (AppImage)", has("fusermount3") or os.path.exists("/dev/fuse"),
        "FUSE ready" if has("fusermount3") or os.path.exists("/dev/fuse") else "FUSE missing",
        "Compatibility Wizard > Enable AppImage Runner")
    android_ready = compat["waydroid"] and compat["binder"] and compat["waydroidImage"] and not live
    android_detail = ("Ready" if android_ready else
                      "Live session" if live else
                      "Missing binder kernel support" if not compat["binder"] else
                      "Android image not downloaded" if compat["waydroid"] and not compat["waydroidImage"] else
                      "Not installed")
    add("Compatibility", "Android apps (Waydroid)", android_ready, android_detail,
        "Compatibility Wizard > Set up Android")
    add("Compatibility", "Remote desktop & SSH", has("remmina") or has("ssh"),
        "Remmina / OpenSSH" if has("remmina") or has("ssh") else "Not installed", "Install from the Store")
    # Hardware
    add("Hardware", "Bluetooth", has("bluetoothctl"), "BlueZ installed" if has("bluetoothctl") else "Not installed",
        "Compatibility Wizard or Settings > Bluetooth")
    add("Hardware", "Audio (PipeWire / PulseAudio)", has("wpctl") or has("pactl"),
        "PipeWire" if has("wpctl") else ("PulseAudio" if has("pactl") else "Not installed"))
    add("Hardware", "Display & brightness", has("xrandr"), "xrandr ready" if has("xrandr") else "Not installed")
    add("Hardware", "Wireless drivers", has("nmcli"), "NetworkManager ready" if has("nmcli") else "Not installed")
    # Security
    ufw_present = has("ufw")
    ufw_on = ufw_present and ufw_enabled()
    add("Security", "Firewall (UFW)", ufw_on,
        "Enabled" if ufw_on else ("Installed (inactive)" if ufw_present else "Not installed"),
        "" if ufw_on else ("Turn on the firewall in Settings > Security" if ufw_present else "Install ufw with: sudo apt install ufw"))
    add("Security", "Disk encryption (LUKS)", os.path.exists("/usr/sbin/cryptsetup") or has("cryptsetup"),
        "cryptsetup available" if os.path.exists("/usr/sbin/cryptsetup") or has("cryptsetup") else "Not installed",
        "Choose encryption in the installer")
    add("Security", "Automatic updates", os.path.exists("/usr/lib/systemd/system/lumina-auto-updates.timer"),
        "Timer installed" if os.path.exists("/usr/lib/systemd/system/lumina-auto-updates.timer") else "Not installed")
    cats = []
    for c in checks:
        if c["cat"] not in cats:
            cats.append(c["cat"])
    return {"ok": all(c["ok"] or not c["hint"] for c in checks), "checks": checks, "categories": cats}

def audio_outputs():
    """List PulseAudio/PipeWire output sinks and the default sink."""
    try:
        out = sh(["pactl", "list", "short", "sinks"], 6)
        desc = sh(["pactl", "list", "sinks"], 6)
    except Exception:
        return []
    names = {}
    cur, buf = None, []
    for line in desc.splitlines():
        s = line.strip()
        if s.startswith("Name:"):
            if cur:
                names[cur] = " ".join(buf).strip() or cur
            cur = s.split(":", 1)[1].strip()
            buf = []
        elif cur and s.startswith("Description:"):
            buf.append(s.split(":", 1)[1].strip())
    if cur:
        names[cur] = " ".join(buf).strip() or cur
    default = sh(["pactl", "get-default-sink"], 4)
    res = []
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) >= 2:
            res.append({"name": p[1], "description": names.get(p[1], p[1]),
                        "state": p[4] if len(p) > 4 else "", "default": p[1] == default})
    return res

def display_get():
    out = sh(["xrandr", "--query"])
    outputs = []
    cur = None
    for l in out.splitlines():
        if " connected" in l:
            m = re.search(r"(\d+)x(\d+)\+", l)
            cur = {"name": l.split()[0], "current": "%sx%s" % m.groups() if m else "", "modes": [],
                   "primary": " primary" in l}
            outputs.append(cur)
        elif cur and re.match(r"^\s+\d+x\d+", l):
            mode = l.split()[0]
            if mode not in cur["modes"]:
                cur["modes"].append(mode)
        elif not l.startswith(" "):
            cur = None
    # 1.0.1 fix #7: xrandr only sets the primary flag when it was set
    # explicitly; treat the first connected output as primary otherwise.
    if outputs and not any(o["primary"] for o in outputs):
        outputs[0]["primary"] = True
    return {"outputs": outputs}

def display_set(output, mode):
    output = str(output or "").strip()
    mode = str(mode or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", output) or not re.fullmatch(r"\d{3,5}x\d{3,5}", mode):
        return {"ok": False, "msg": "Invalid display output or mode",
                "error": "Invalid display output or mode"}
    rc, out = sh_rc(["xrandr", "--output", output, "--mode", mode])
    if rc == 0:
        try:
            set_settings({"displayOutput": output, "displayMode": mode})
        except Exception:
            pass
        # A mode change resets the output's gamma and brightness; put the
        # saved brightness and night light back on the new mode.
        try:
            apply_brightness(get_settings())
        except Exception:
            pass
    ok = rc == 0
    return {"ok": ok, "msg": out, "error": "" if ok else (out or "Could not change the display mode")}


def apply_saved_display():
    """Re-apply the persisted resolution choice when the session API starts."""
    try:
        s = get_settings()
        out = str(s.get("displayOutput") or "").strip()
        mode = str(s.get("displayMode") or "").strip()
        if not out or not mode:
            return
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", out) or not re.fullmatch(r"\d{3,5}x\d{3,5}", mode):
            return
        if shutil.which("xrandr"):
            sh_rc(["xrandr", "--output", out, "--mode", mode], 10)
    except Exception:
        pass


def _urdu_layout_available():
    """True when the image ships the LuminaOS `ur` xkb symbols wrapper."""
    return os.path.isfile("/usr/share/X11/xkb/symbols/ur")


def _normalize_layout(layout):
    """Map requested layout names to what this image's xkb-data supports."""
    layout = str(layout or "").strip()
    if layout == "us,ur":
        return "us,ur" if _urdu_layout_available() else "us,pk"
    if layout == "ur":
        return "ur" if _urdu_layout_available() else "pk"
    return layout


def apply_saved_keyboard():
    """Re-apply the persisted keyboard layout when the session API starts."""
    try:
        layout = _normalize_layout(get_settings().get("keyboardLayout"))
        if layout not in ("us", "us,ur", "ur", "us,pk", "pk"):
            return
        if shutil.which("setxkbmap"):
            sh_rc(["setxkbmap", "-layout", layout, "-option", "grp:alt_shift_toggle"], 10)
    except Exception:
        pass


def _xinput_devices():
    """Return [(id, name)] for every slave pointer device xinput reports."""
    out = sh(["xinput", "list"], 5)
    devs = []
    for line in out.splitlines():
        if "[slave  pointer" not in line and "[slave pointer" not in line:
            continue
        m = re.search(r"id=(\d+)", line)
        if not m:
            continue
        name = line.split("\u21b3", 1)[-1].split("id=", 1)[0].strip()
        devs.append((m.group(1), name))
    return devs


def _xinput_props(dev_id):
    """Parse `xinput list-props` into {property name: value string}."""
    props = {}
    for line in sh(["xinput", "list-props", str(dev_id)], 5).splitlines():
        m = re.match(r"\s*(.+?)\s*\((\d+)\):\s*(.*)$", line)
        if m:
            props[m.group(1).strip()] = m.group(3).strip()
    return props


def pointer_devices():
    """Enumerate libinput pointer devices and whether each one is a touchpad."""
    if not shutil.which("xinput"):
        return []
    devs = []
    for did, name in _xinput_devices():
        props = _xinput_props(did)
        if not props:
            continue
        touchpad = ("libinput Tapping Enabled" in props or "libinput Tapping Enabled Default" in props
                    or any(k in name.lower() for k in ("touchpad", "trackpad", "synaptics")))
        devs.append({"id": did, "name": name, "touchpad": touchpad, "props": props})
    return devs


def _xinput_set(dev_id, prop, value):
    return sh_rc(["xinput", "set-prop", str(dev_id), prop, value], 5)[0] == 0


def pointer_status():
    """Report pointer/touchpad capabilities and the effective libinput values."""
    s = get_settings()
    devs = pointer_devices()
    touchpads = [d for d in devs if d["touchpad"]]

    def _current(prop, touchpad_only=False):
        for d in (touchpads if touchpad_only else touchpads + [x for x in devs if not x["touchpad"]]):
            if prop in d["props"]:
                return d["props"][prop]
        return None

    try:
        ptr_val = int(s.get("pointer", 0) or 0)
    except (TypeError, ValueError):
        ptr_val = 0
    return {
        "ok": True,
        "available": bool(devs),
        "touchpad": bool(touchpads),
        "devices": [{"id": d["id"], "name": d["name"], "touchpad": d["touchpad"]} for d in devs],
        "pointer": ptr_val,
        "tapToClick": bool(s.get("touchpadTap", True)),
        "naturalScroll": bool(s.get("touchpadNaturalScroll", False)),
        "disableWhileTyping": bool(s.get("touchpadDwt", True)),
        "scrollMethod": str(s.get("touchpadScrollMethod") or "twofinger"),
        "current": {
            "accelSpeed": _current("libinput Accel Speed"),
            "tapping": _current("libinput Tapping Enabled", True),
            "naturalScrolling": _current("libinput Natural Scrolling Enabled"),
            "disableWhileTyping": _current("libinput Disable While Typing Enabled", True),
            "scrollMethod": _current("libinput Scroll Method Enabled", True),
        },
    }


def apply_pointer_settings(settings=None):
    """Apply persisted pointer speed and touchpad options to libinput devices."""
    s = settings if settings is not None else get_settings()
    if not shutil.which("xinput"):
        return {"ok": False, "error": "xinput is not installed", "applied": 0}
    devs = pointer_devices()
    if not devs:
        return {"ok": False, "error": "No pointer devices were found", "applied": 0}
    try:
        speed = max(-10, min(10, int(s.get("pointer", 0) or 0))) / 10.0
    except (TypeError, ValueError):
        speed = 0.0
    tap = bool(s.get("touchpadTap", True))
    natural = bool(s.get("touchpadNaturalScroll", False))
    dwt = bool(s.get("touchpadDwt", True))
    scroll = {"twofinger": "1 0 0", "edge": "0 1 0", "both": "1 1 0"}.get(
        str(s.get("touchpadScrollMethod") or "twofinger"), "1 0 0")
    applied = 0
    for d in devs:
        props = d["props"]
        if "libinput Accel Speed" in props and _xinput_set(d["id"], "libinput Accel Speed", "%.2f" % speed):
            applied += 1
        if "libinput Natural Scrolling Enabled" in props and _xinput_set(
                d["id"], "libinput Natural Scrolling Enabled", "1" if natural else "0"):
            applied += 1
        if not d["touchpad"]:
            continue
        if "libinput Tapping Enabled" in props:
            _xinput_set(d["id"], "libinput Tapping Enabled", "1" if tap else "0")
        if "libinput Disable While Typing Enabled" in props:
            _xinput_set(d["id"], "libinput Disable While Typing Enabled", "1" if dwt else "0")
        if "libinput Scroll Method Enabled" in props:
            _xinput_set(d["id"], "libinput Scroll Method Enabled", scroll)
    return {"ok": bool(applied), "applied": applied, "devices": len(devs),
            "touchpads": len([d for d in devs if d["touchpad"]])}


def apply_saved_pointer():
    """Re-apply the persisted pointer speed and touchpad options at API start."""
    try:
        apply_pointer_settings(get_settings())
    except Exception:
        pass


def _cpu_governor(gov):
    """Pick the closest available cpufreq governor for the requested one."""
    try:
        avail = open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors").read().split()
    except Exception:
        avail = []
    if avail and gov not in avail:
        for alt in {"schedutil": ("ondemand", "conservative", "powersave"),
                    "powersave": ("powersave", "ondemand"),
                    "performance": ("performance", "schedutil")}.get(gov, ()):
            if alt in avail:
                return alt
    return gov


def _set_cpu_governor(gov):
    """Set the CPU frequency governor via cpupower, falling back to sysfs."""
    gov = _cpu_governor(gov)
    if shutil.which("cpupower"):
        rc, _ = sh_rc(["cpupower", "frequency-set", "-g", gov], 10)
        if rc == 0:
            return True, "cpupower", gov
    wrote = False
    for path in glob.glob("/sys/devices/system/cpu/cpu*/cpufreq/scaling_governor"):
        try:
            with open(path, "w") as f:
                f.write(gov)
            wrote = True
        except Exception:
            pass
    return wrote, ("sysfs" if wrote else ""), gov


def _cpu_governor_current():
    """The live CPU frequency governor, or "" when the CPU exposes none."""
    try:
        return open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").read().strip()
    except Exception:
        return ""


def apply_saved_governor():
    """Re-apply the CPU governor for the saved power profile at API start."""
    try:
        gov = {"balanced": "schedutil", "low-power": "powersave"}.get(get_settings().get("performancePreset"))
        if gov:
            _set_cpu_governor(gov)
    except Exception:
        pass


def apply_saved_brightness():
    """Re-apply the saved brightness level when the session API starts."""
    try:
        s = get_settings()
        level = int(s.get("brightness", 100))
        if 0 <= level <= 100:
            apply_brightness({"brightness": level, "nightLight": s.get("nightLight")})
    except Exception:
        pass

# ----------------------------------------------------------------- store
STORE_JOBS = {}
_STORE_CATALOG_CACHE = {"t": 0.0, "data": None, "refreshing": False}
_STORE_CATALOG_TTL = 30.0


def _build_store_catalog():
    cat = read_json(os.path.join(ROOT, "data", "store.json"), {"apps": [], "categories": []})
    if not isinstance(cat, dict) or not isinstance(cat.get("apps"), list):
        cat = {"apps": [], "categories": []}
    pkgs = [a["pkg"] for a in cat["apps"] if isinstance(a, dict) and a.get("kind") == "apt" and a.get("pkg")]
    installed = set()
    if pkgs:
        out = sh(["dpkg-query", "-W", "-f=${Package} ${Status}\n"] + pkgs)
        for l in out.splitlines():
            p = l.split()
            if len(p) >= 4 and p[-1] == "installed":
                installed.add(p[0])
    flat = set()
    has_flat = any(isinstance(a, dict) and a.get("kind") == "flatpak" for a in cat["apps"])
    if has_flat and shutil.which("flatpak"):
        flat = set(sh(["flatpak", "list", "--app", "--columns=application"]).split())
    for a in cat["apps"]:
        if not isinstance(a, dict):
            continue
        if a.get("kind") == "apt":
            a["installed"] = a.get("pkg") in installed
        elif a.get("kind") == "flatpak":
            a["installed"] = a.get("pkg") in flat
        elif a.get("kind") == "android":
            a["installed"] = bool(shutil.which("waydroid"))
        else:
            a["installed"] = False
    return cat


def _refresh_store_catalog():
    cache = globals().get("_STORE_CATALOG_CACHE")
    try:
        cat = _build_store_catalog()
        if cache is not None:
            cache.update(t=time.time(), data=cat, refreshing=False)
    except Exception:
        if cache is not None:
            cache["refreshing"] = False


def store_catalog():
    """Store catalogue with installed flags.

    Building it spawns dpkg-query and flatpak list (~0.3 s on a cold cache).
    Search calls this on every keystroke, so a stale catalogue is served
    immediately while a background thread refreshes it: the first keystroke
    after the TTL never waits for the package managers.
    """
    now = time.time()
    cache = globals().get("_STORE_CATALOG_CACHE")
    ttl = globals().get("_STORE_CATALOG_TTL", 30.0)
    if cache and cache.get("data") is not None:
        if now - cache.get("t", 0) >= ttl and not cache.get("refreshing"):
            cache["refreshing"] = True
            threading.Thread(target=_refresh_store_catalog, daemon=True).start()
        return cache["data"]
    cat = _build_store_catalog()
    if cache is not None:
        cache.update(t=now, data=cat)
    return cat


_STORE_COMPAT_KEYS = {
    "Native Linux": "store.compat.native_linux",
    "Verified on LuminaOS": "store.compat.verified",
    "Flatpak": "store.compat.flatpak",
    "Windows compatibility": "store.compat.windows",
    "Experimental": "store.compat.experimental",
    "Unsupported": "store.compat.unsupported",
    "Unknown": "store.compat.unknown",
    "Mostly functional": "store.compat.mostly",
    "Partial": "store.compat.partial",
}
_STORE_PUBLISHER_KEYS = {
    "Flathub community / upstream project": "store.publisher.flathub",
    "Debian maintainers / upstream project": "store.publisher.debian",
}
_STORE_SOURCE_KEYS = {
    "Debian 13 signed APT repository": "store.source.debian",
    "Flathub (Flatpak)": "store.source.flathub",
    "Waydroid community image": "store.source.waydroid",
}
_STORE_LIMIT_KEYS = {
    "Experimental: requires a kernel with binder support, Weston and an installed Waydroid image; unavailable in the live session.": "store.limit.android",
    "Requires Flatpak and the Flathub remote; sandbox permissions are managed by Flatpak.": "store.limit.flatpak",
    "Waydroid cannot run in the live ISO session. Install LuminaOS to disk first.": "store.limit.android_live",
}


def localize_store_catalog(cat, lang=None):
    """Return a copy of the Store catalogue with descriptions and verification
    labels in the chosen language.  The cached English catalogue is untouched;
    every app also keeps its English description in ``descEn`` so search still
    matches English words while the UI is in Urdu."""
    lang = lang or current_language()
    if not isinstance(cat, dict):
        return cat
    out = dict(cat)
    apps = []
    for a in cat.get("apps") or []:
        if not isinstance(a, dict):
            apps.append(a)
            continue
        e = dict(a)
        desc = e.get("desc", "")
        e["descEn"] = desc
        e["desc"] = _i18n.translate(lang, "store.app.%s.desc" % e.get("id", ""), desc)
        v = e.get("verification")
        if isinstance(v, dict):
            v = dict(v)
            comp = v.get("compatibility")
            if comp in _STORE_COMPAT_KEYS:
                v["compatibility"] = _i18n.translate(lang, _STORE_COMPAT_KEYS[comp], comp)
            pub = v.get("publisher")
            if pub in _STORE_PUBLISHER_KEYS:
                v["publisher"] = _i18n.translate(lang, _STORE_PUBLISHER_KEYS[pub], pub)
            src = v.get("source")
            if src in _STORE_SOURCE_KEYS:
                v["source"] = _i18n.translate(lang, _STORE_SOURCE_KEYS[src], src)
            lim = v.get("knownLimitations")
            if lim in _STORE_LIMIT_KEYS:
                v["knownLimitations"] = _i18n.translate(lang, _STORE_LIMIT_KEYS[lim], lim)
            e["verification"] = v
        apps.append(e)
    out["apps"] = apps
    cats = []
    for c in out.get("categories") or []:
        if isinstance(c, dict):
            e = dict(c)
            e["name"] = _i18n.translate(lang, "store.cat_%s" % e.get("id", ""), e.get("name", ""))
            cats.append(e)
        else:
            cats.append(c)
    out["categories"] = cats
    policy = out.get("verificationPolicy")
    if isinstance(policy, str):
        out["verificationPolicy"] = _i18n.translate(lang, "store.verification_policy", policy)
    return out


def localize_privacy_report(rep, lang=None):
    """Translate the Privacy Centre report labels, notes and text."""
    lang = lang or current_language()
    if not isinstance(rep, dict):
        return rep
    out = dict(rep)
    items = []
    for it in rep.get("items") or []:
        if not isinstance(it, dict):
            items.append(it)
            continue
        e = dict(it)
        key = e.get("key", "")
        label = e.get("label", "")
        desc = e.get("description", "")
        note = e.get("note", "")
        e["notStored"] = (note == "Not stored")
        e["label"] = _i18n.translate(lang, "privacy.item.%s.label" % key, label)
        e["description"] = _i18n.translate(lang, "privacy.item.%s.description" % key, desc)
        if note:
            e["note"] = _i18n.translate(lang, "privacy.note.%s" % key, note)
        items.append(e)
    out["items"] = items
    controls = []
    for c in rep.get("controls") or []:
        if not isinstance(c, dict):
            controls.append(c)
            continue
        e = dict(c)
        key = e.get("key", "")
        e["label"] = _i18n.translate(lang, "privacy.control.%s.label" % key, e.get("label", ""))
        e["description"] = _i18n.translate(lang, "privacy.control.%s.description" % key, e.get("description", ""))
        controls.append(e)
    out["controls"] = controls
    if isinstance(out.get("notAvailable"), str):
        out["notAvailable"] = _i18n.translate(lang, "privacy.not_available", out["notAvailable"])
    return out


_PRIVACY_CLEAR_KEYS = {
    "Recent documents list cleared.": "privacy.clear.recent_files",
    "Clipboard history cleared.": "privacy.clear.clipboard",
    "Notification history cleared.": "privacy.clear.notifications",
    "Recovery drafts cleared.": "privacy.clear.drafts",
    "Thumbnail and preview cache cleared.": "privacy.clear.thumbnails",
    "Store history cleared.": "privacy.clear.store_history",
    "Update history cleared (recovery journal kept).": "privacy.clear.update_history",
    "Security audit log cleared.": "privacy.clear.audit_log",
    "Shell logs and crash reports cleared.": "privacy.clear.crash_logs",
}


def localize_privacy_clear_result(r, lang=None):
    """Translate the confirmation message returned by privacy.clear_trace."""
    if not isinstance(r, dict) or not r.get("ok") or not r.get("message"):
        return r
    lang = lang or current_language()
    msg = r["message"]
    out = dict(r)
    if msg in _PRIVACY_CLEAR_KEYS:
        out["message"] = _i18n.translate(lang, _PRIVACY_CLEAR_KEYS[msg], msg)
    else:
        m = re.match(r"Removed (\d+) diagnostics export\(s\)\.$", msg)
        if m:
            out["message"] = _i18n.translate(lang, "privacy.clear.diagnostics_exports", msg, {"count": m.group(1)})
    return out


def _stream_command(argv, log_fp, job, total_timeout=1800, idle_timeout=600):
    """Run argv, streaming output into log_fp/job with idle and total timeouts.

    Returns (returncode, last_line, error).  A hung apt/pkexec is killed after
    idle_timeout seconds without output (or total_timeout overall) so a job can
    never stay "running" forever.
    """
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    q = queue.Queue()

    def _reader():
        try:
            for line in p.stdout:
                q.put(line)
        except Exception:
            pass
        finally:
            try:
                p.stdout.close()
            except Exception:
                pass
            q.put(None)

    threading.Thread(target=_reader, daemon=True).start()
    started = time.time()
    last_activity = started
    last = ""
    while True:
        try:
            line = q.get(timeout=1.0)
        except queue.Empty:
            now = time.time()
            if now - last_activity > idle_timeout or now - started > total_timeout:
                try:
                    p.kill()
                except Exception:
                    pass
                return 124, last, "Command timed out"
            if p.poll() is not None:
                try:
                    line = q.get(timeout=0.5)
                except queue.Empty:
                    break
            else:
                continue
        if line is None:
            break
        last_activity = time.time()
        if log_fp is not None:
            log_fp.write(line)
            log_fp.flush()
        m = (re.search(r"(?:pmstatus|dlstatus):[^:]*:(\d+(?:\.\d+)?):", line) or
             re.search(r"(\d+(?:\.\d+)?)%", line))
        if m:
            try:
                job["progress"] = float(m.group(1))
            except ValueError:
                pass
        last = line.strip()[-160:]
        job["last"] = last
        HUB.emit("job", {k: v for k, v in job.items() if k != "log"})
    try:
        rc = p.wait(timeout=10)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass
        rc = 1
    return rc, last, ""


def _prune_store_jobs(keep=50):
    """Keep STORE_JOBS bounded (in-memory, returned by /api/store/jobs)."""
    try:
        if len(STORE_JOBS) <= keep:
            return
        done = [j for j in STORE_JOBS.values() if isinstance(j, dict) and j.get("state") != "running"]
        done.sort(key=lambda j: j.get("started", 0))
        for j in done[:max(0, len(STORE_JOBS) - keep)]:
            STORE_JOBS.pop(j.get("id"), None)
    except Exception:
        pass


def store_install(ids, remove=False, file=None, pkgs=None):
    ids = ids if isinstance(ids, list) else []
    pkgs = pkgs if isinstance(pkgs, list) else []
    if file and str(file).lower().endswith((".exe", ".msi", ".bat")):
        res = open_path(str(file))
        jid = uuid.uuid4().hex[:8]
        job = {"id": jid, "names": [os.path.basename(str(file))],
               "state": "done" if res.get("ok") else "failed",
               "progress": 100 if res.get("ok") else 0, "remove": False, "started": time.time(),
               "last": res.get("via", "") or res.get("error", "")}
        if not res.get("ok"):
            job["error"] = res.get("error", "Could not start Windows program")
        STORE_JOBS[jid] = job
        try:
            store_history_add(job, job["state"], job.get("last", ""))
        except Exception:
            pass
        HUB.emit("job", job)
        return job
    cat_list = store_catalog()["apps"]
    cat = {a["id"]: a for a in cat_list if isinstance(a, dict) and a.get("id")}
    by_pkg = {a.get("pkg"): a for a in cat_list if isinstance(a, dict) and a.get("pkg")}
    apt, flat, names, android = [], [], [], False
    for pk in pkgs:
        if isinstance(pk, str) and len(pk) <= 128 and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+_-]*", pk):
            kind = (by_pkg.get(pk) or {}).get("kind")
            if kind == "apt":
                apt.append(pk)
            elif kind == "flatpak":
                flat.append(pk)
            else:
                (flat if pk.count(".") >= 2 else apt).append(pk)
            names.append(pk)
    for i in ids:
        a = cat.get(i)
        if not a:
            continue
        names.append(a["name"])
        if a["kind"] == "android":
            if remove:
                apt.append("waydroid")
            else:
                android = True
            continue
        (apt if a["kind"] == "apt" else flat).append(a["pkg"])
    jid = uuid.uuid4().hex[:8]
    log = os.path.join(CACHE, "job-%s.log" % jid)
    job = {"id": jid, "names": names, "state": "running", "progress": 0, "log": log, "remove": remove,
           "started": time.time()}
    STORE_JOBS[jid] = job
    def run():
        helper = "/usr/libexec/lumina/lumina-pkg"
        steps = []
        if file:
            steps.append(["install-file", file])
        if android:
            steps.append(["android-setup"])
        if apt:
            if remove:
                steps.append(["remove"] + apt)
            else:
                # Install apt packages one-by-one so one bad entry cannot abort the batch.
                for pkg in apt:
                    steps.append(["install", pkg])
        if flat:
            steps.append(["flatpak-remove" if remove else "flatpak-install"] + flat)
        rc = 0
        try:
            with open(log, "w") as lf:
                for st in steps:
                    argv = priv_prefix(helper) + st
                    step_rc, step_last, err = _stream_command(argv, lf, job)
                    if step_last:
                        job["last"] = step_last
                    if err:
                        job["last"] = err
                    if step_rc != 0 and rc == 0:
                        rc = step_rc
        except Exception as e:
            rc = rc or 1
            job["last"] = str(e)[-160:]
        job["state"] = "done" if rc == 0 else "failed"
        job["progress"] = 100 if rc == 0 else job["progress"]
        if rc != 0:
            job["error"] = job.get("last", "") or "Install failed"
        try:
            store_history_add(job, job["state"], job.get("last", "") if rc else "")
        except Exception:
            pass
        HUB.emit("job", {k: v for k, v in job.items() if k != "log"})
        HUB.emit("apps-changed", None)
        globals().get("_STORE_CATALOG_CACHE", {}).update(t=0.0, data=None)
        verb = "removed" if remove else "installed"
        try:
            if rc == 0:
                label = ", ".join(names) or os.path.basename(file or _t("notif.backend.store.package", "Package"))
                title = (_t("notif.backend.store.removed.title", "{names} removed", names=label) if remove
                         else _t("notif.backend.store.installed.title", "{names} installed", names=label))
                notify(title, "" if remove else _t("notif.backend.store.installed.body", "Find it in Start and Launchpad."),
                       "lumina-store", "Lumina Store")
            else:
                label = ", ".join(names or [os.path.basename(file or "")])
                notify(_t("notif.backend.store.failed.title", "Couldn't finish: {names}", names=label),
                       job.get("last", _t("notif.backend.store.failed.body", "Check your internet connection and try again.")),
                       "lumina-store", "Lumina Store")
        except Exception:
            pass
    try:
        _prune_store_jobs()
    except Exception:
        pass
    threading.Thread(target=run, daemon=True).start()
    return job

def updates_check():
    jid = uuid.uuid4().hex[:8]
    job = {"id": jid, "names": ["System update"], "state": "running", "progress": 0, "kind": "update"}
    STORE_JOBS[jid] = job
    def run():
        try:
            p = subprocess.Popen(priv_prefix() + ["check"], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
            try:
                out = p.communicate(timeout=180)[0] or ""
            except subprocess.TimeoutExpired:
                try:
                    p.kill()
                except Exception:
                    pass
                out = p.communicate()[0] or ""
                job["state"] = "failed"
                job["error"] = "Update check timed out"
                job["last"] = job["error"]
                job["progress"] = 100
                try:
                    update_history_add("failed", "check", "Update check timed out")
                except Exception as e:
                    log_error("update history write failed (check timeout)", e)
                HUB.emit("job", job)
                return
            warn = ""
            for line in out.splitlines():
                if line.startswith("WARN:"):
                    warn = line[5:].strip()
            ups = [l for l in out.splitlines() if l.startswith("Inst ")]
            job["state"] = "done" if p.returncode == 0 else "failed"
            job["updates"] = [l.split()[1] for l in ups if len(l.split()) > 1]
            job["progress"] = 100
            if warn:
                job["offline"] = "offline" in warn.lower()
                job["warning"] = warn
            if p.returncode == 0:
                try:
                    update_history_add("checked", "check",
                                       ("%d update(s) available" % len(job["updates"])) + (" (cached)" if warn else ""),
                                       updates=len(job["updates"]))
                except Exception as e:
                    log_error("update history write failed (check result)", e)
            else:
                job["error"] = (out.strip().splitlines()[-1] if out.strip() else "Update check failed")[:200]
                job["last"] = job["error"]
                try:
                    update_history_add("failed", "check", "Update check failed")
                except Exception as e:
                    log_error("update history write failed (check failure)", e)
        except Exception as e:
            job["state"] = "failed"
            job["error"] = str(e)[:200]
            job["last"] = job["error"]
            job["progress"] = 100
            try:
                update_history_add("failed", "check", "Update check failed: %s" % str(e)[:160])
            except Exception as he:
                log_error("update history write failed (check error)", he)
        HUB.emit("job", job)
    try:
        _prune_store_jobs()
    except Exception:
        pass
    threading.Thread(target=run, daemon=True).start()
    return job

def updates_install():
    jid = uuid.uuid4().hex[:8]
    job = {"id": jid, "names": ["System update"], "state": "running", "progress": 0, "kind": "update"}
    STORE_JOBS[jid] = job
    started = time.time()
    try:
        update_journal_write({"id": jid, "state": "running", "started": started, "kind": "update"})
        update_history_add("started", "update", "Update installation started")
    except Exception as e:
        log_error("update journal/history write failed (install start)", e)
    def run():
        rc = 1
        last = ""
        try:
            rc, last, err = _stream_command(priv_prefix() + ["upgrade"], None, job,
                                            total_timeout=3600, idle_timeout=900)
            if err:
                last = err
                job["last"] = err
        except Exception as e:
            last = str(e)[-160:]
            job["last"] = last
        job["state"] = "done" if rc == 0 else "failed"
        if rc != 0:
            job["error"] = last or "Update failed"
        state = "done" if rc == 0 else "failed"
        try:
            update_journal_write({"id": jid, "state": state, "started": started, "finished": time.time(),
                                  "kind": "update", "detail": "" if rc == 0 else last})
            update_history_add(state, "update", "System updated" if rc == 0 else (last or "Update failed"))
        except Exception as e:
            log_error("update journal/history write failed (install finish)", e)
        HUB.emit("job", job)
        try:
            notify(_t("notif.backend.updates.installed.title", "Updates installed") if rc == 0
                   else _t("notif.backend.updates.failed.title", "Update failed"),
                   "" if rc == 0 else last, "lumina-settings", "Update Centre")
        except Exception:
            pass
    try:
        _prune_store_jobs()
    except Exception:
        pass
    threading.Thread(target=run, daemon=True).start()
    return job

# ----------------------------------------------------------------- history / journal / drafts / security
STORE_HISTORY_FILE = os.path.join(CACHE, "store-history.json")
UPDATE_HISTORY_FILE = os.path.join(CACHE, "update-history.json")
UPDATE_JOURNAL_FILE = os.path.join(CACHE, "update-journal.json")
DRAFTS_FILE = os.path.join(CONF_DIR, "drafts.json")
DRAFT_MAX_BYTES = 256 * 1024
DRAFT_MAX = 20
_history_lock = threading.Lock()
_drafts_lock = threading.Lock()


def _history_append(path, entry, cap):
    with _history_lock:
        items = read_json(path, [])
        if not isinstance(items, list):
            items = []
        items.insert(0, entry)
        write_json(path, items[:cap])


def store_history_add(job, state, detail=""):
    try:
        _history_append(STORE_HISTORY_FILE, {
            "time": time.time(), "state": state, "kind": "remove" if job.get("remove") else "install",
            "names": list(job.get("names") or []), "detail": str(detail or "")[:300],
        }, 50)
    except Exception:
        pass


def update_history_add(state, kind="update", detail="", **extra):
    entry = {"time": time.time(), "state": state, "kind": kind, "detail": str(detail or "")[:300]}
    for key, value in extra.items():
        if isinstance(key, str) and isinstance(value, (str, int, float, bool)):
            entry[key] = value
    try:
        _history_append(UPDATE_HISTORY_FILE, entry, 30)
    except Exception as e:
        log_error("update history write failed", e)


def update_journal_write(data):
    with _history_lock:
        write_json(UPDATE_JOURNAL_FILE, data)


def update_journal_read():
    data = read_json(UPDATE_JOURNAL_FILE, None)
    return data if isinstance(data, dict) else None


def update_recovery_needed():
    journal = update_journal_read()
    if not journal or journal.get("state") != "running":
        return False, journal
    live = any(j.get("kind") == "update" and j.get("state") == "running" and j.get("id") == journal.get("id")
               for j in list(STORE_JOBS.values()))
    return (not live), journal


def cursor_size_state():
    """Current pointer size: Xfce xsettings (what the session uses), then gsettings."""
    if shutil.which("xfconf-query"):
        v = sh(["xfconf-query", "-c", "xsettings", "-p", "/Gtk/CursorThemeSize"], 3).strip()
        if v.isdigit():
            return v
    if shutil.which("gsettings"):
        return sh(["gsettings", "get", "org.gnome.desktop.interface", "cursor-size"], 3).strip()
    return "Unavailable"


def accessibility_status():
    """Report real accessibility backends and running state (never fake switches)."""
    _running = _proc_running
    onboard = shutil.which("onboard")
    xkbset = shutil.which("xkbset")
    xmag = shutil.which("xmag")
    xkb = _xkbset_state()
    keyboard = sh(["setxkbmap", "-query"], 3)
    layout = ""
    for line in keyboard.splitlines():
        if line.lower().startswith("layout:"):
            layout = line.split(":", 1)[1].strip()
    s = get_settings()
    toolkit = None
    if shutil.which("gsettings"):
        toolkit = sh(["gsettings", "get", "org.gnome.desktop.interface", "toolkit-accessibility"], 3).strip() == "true"
    bus_enabled = _a11y_bus_get("IsEnabled")
    atspi_available = bool(shutil.which("at-spi-bus-launcher") or os.path.exists("/usr/libexec/at-spi-bus-launcher"))
    xkb_note = "" if xkbset else "xkbset is not installed (install the xkbset package)"
    return {
        "ok": True,
        "screenReader": bool(s.get("screenReader")),
        "highContrast": bool(s.get("highContrast")),
        "strongFocus": bool(s.get("strongFocus")),
        "reduceMotion": bool(s.get("reduceMotion")),
        "transparency": bool(s.get("transparency", True)),
        "uiScale": s.get("uiScale", 100),
        "onboard": {"available": bool(onboard), "running": _running("onboard")},
        "orca": {"available": bool(shutil.which("orca")), "running": _running("orca")},
        "atspi": {"available": atspi_available, "toolkitAccessibility": bool(toolkit),
                  "busEnabled": bus_enabled,
                  "note": "AT-SPI bridge is enabled with the screen-reader switch."},
        "stickyKeys": {"available": bool(xkbset), "enabled": xkb["sticky"], "note": xkb_note,
                       "shortcut": "Press Shift five times to toggle"},
        "slowKeys": {"available": bool(xkbset), "enabled": xkb["slow"], "note": xkb_note,
                     "shortcut": "Hold a key to accept it (300 ms default)"},
        "mouseKeys": {"available": bool(xkbset), "enabled": xkb["mouse"], "note": xkb_note,
                      "shortcut": "Use the numeric keypad to move the pointer"},
        "bounceKeys": {"available": bool(xkbset), "enabled": xkb["bounce"], "note": xkb_note,
                       "shortcut": "Ignore repeated key presses within 300 ms"},
        "magnifier": {"available": bool(xmag), "running": _running("xmag"),
                      "note": "xmag provides a standalone magnifier window; full-screen magnification is not yet implemented."},
        "keyboard": {"layout": layout, "toggle": "Alt+Shift when us,pk is active",
                     "layouts": (["us", "us,ur", "ur"] if _urdu_layout_available() else ["us", "us,pk", "pk"]),
                     "urduSymbols": _urdu_layout_available(), "variant": "urd-phonetic"},
        "cursorSize": cursor_size_state(),
        "accessibilityIndependentOfPower": True,
        "note": "Accessibility preferences stay independent of power profiles.",
    }


def security_status():
    """Verified, read-only security posture with honest status fields.

    Every check reports status, what it means, why it matters, how it was
    determined and what the user can do next (Master Plan section 22).
    No arbitrary "security percentage" is produced.
    """
    lang = current_language()

    def T(key, default=None, **vars):
        return _i18n.translate(lang, key, default, vars or None)

    _status_en = {
        "ok": "OK", "issue": "Issue", "current": "Current", "pending": "Pending",
        "attention": "Requires attention", "enabled": "Enabled", "disabled": "Disabled",
        "unsupported": "Unsupported", "unknown": "Unknown", "available": "Available",
        "not_configured": "Not configured", "live": "Live session", "trusted": "Trusted",
        "review": "Requires review", "recent": "Recent", "outdated": "Outdated",
        "not_enabled": "Not enabled",
    }

    def S(name):
        return T("security.status." + name, _status_en.get(name, name))

    checks = []

    def add(name, ok, detail="", level="ok", status=None, meaning="", why="", how="", action="", admin=False):
        level = "ok" if ok else level
        checks.append({
            "name": name, "ok": bool(ok), "detail": detail, "level": level,
            "status": status or (S("ok") if ok else (S("attention") if level == "warn" else S("issue"))),
            "meaning": meaning, "why": why, "how": how or detail,
            "action": action, "admin": bool(admin),
        })

    tok = api_token()
    try:
        mode = os.stat(TOKEN_FILE).st_mode & 0o777
    except Exception:
        mode = None
    add(T("security.check.api_token.name", "API token"), bool(tok),
        T("security.check.api_token.detail.ok", "Per-session token is present") if tok
        else T("security.check.api_token.detail.missing", "Token has not been created yet"),
        status=S("current") if tok else S("pending"),
        meaning=T("security.check.api_token.meaning", "A random per-session token authenticates every data request and state-changing action."),
        why=T("security.check.api_token.why", "Stops other local processes and other logged-in users from controlling your desktop session."),
        how=T("security.check.api_token.how", "Read from ~/.cache/lumina/api-token (mode 0600), rotated each session."),
        action=T("security.action.none", "None.") if tok
        else T("security.check.api_token.action", "Restart the desktop session if the token is missing."))
    if os.name == "posix" and mode is not None:
        world_safe = (mode & 0o077) == 0
        add(T("security.check.token_perms.name", "Token file permissions"), world_safe,
            T("security.check.token_perms.detail.ok", "Mode {mode} - only your account can read it", mode="%03o" % mode)
            if world_safe else
            T("security.check.token_perms.detail.bad", "Mode {mode} - other accounts can read the token", mode="%03o" % mode),
            status=S("current") if world_safe else S("attention"),
            meaning=T("security.check.token_perms.meaning", "Only your user account may read the session token file."),
            why=T("security.check.token_perms.why", "A world-readable token would let another local user take over your session."),
            how=T("security.check.token_perms.how", "stat() on ~/.cache/lumina/api-token."),
            action=T("security.action.none", "None.") if world_safe
            else T("security.check.token_perms.action", "Run: chmod 600 ~/.cache/lumina/api-token"))
    gate_ok = False
    if tok:
        try:
            gate_ok = (not token_ok({})) and token_ok({"X-Lumina-Token": tok})
        except Exception:
            gate_ok = False
    add(T("security.check.token_gate.name", "Mutation token gate"), gate_ok,
        T("security.check.token_gate.detail.ok", "POST requests without the token are refused") if gate_ok
        else T("security.check.token_gate.detail.fail", "Token gate did not verify"),
        status=S("enabled") if gate_ok else S("attention"),
        meaning=T("security.check.token_gate.meaning", "Every state-changing API request must carry the session token."),
        why=T("security.check.token_gate.why", "Prevents unauthorised local or cross-site changes to settings, files and packages."),
        how=T("security.check.token_gate.how", "Verified in-process: token_ok({}) must be false and token_ok(valid) must be true."),
        action=T("security.action.none", "None.") if gate_ok
        else T("security.check.token_gate.action", "Restart the desktop session; if it persists, report a bug."))
    try:
        if not os.path.exists(AUDIT_FILE):
            open(AUDIT_FILE, "a").close()
        audit_ok = os.access(AUDIT_FILE, os.W_OK)
        add(T("security.check.audit_log.name", "Audit log"), audit_ok,
            T("security.check.audit_log.detail.ok", "Recording to ~/.cache/lumina/audit.log"),
            status=S("current") if audit_ok else S("attention"),
            meaning=T("security.check.audit_log.meaning", "API access events are recorded locally (no passwords or request bodies)."),
            why=T("security.check.audit_log.why", "Helps you understand and investigate suspicious activity."),
            how=T("security.check.audit_log.how", "Checks ~/.cache/lumina/audit.log is writable."),
            action=T("security.action.none", "None.") if audit_ok
            else T("security.check.audit_log.action", "Check free space and permissions on ~/.cache/lumina."))
    except Exception as e:
        add(T("security.check.audit_log.name", "Audit log"), False,
            T("security.check.audit_log.detail.fail", "Not writable: {error}", error=e), status=S("attention"),
            meaning=T("security.check.audit_log.meaning.fail", "API access events are recorded locally."),
            why=T("security.check.audit_log.why.fail", "Supports investigation of suspicious activity."),
            how=T("security.check.audit_log.how.fail", "Attempted to open ~/.cache/lumina/audit.log for writing."),
            action=T("security.check.audit_log.action", "Check free space and permissions on ~/.cache/lumina."))

    # ---- system security updates
    timer = sh(["systemctl", "is-enabled", "lumina-auto-updates.timer"], 5).strip()
    timer_ok = timer == "enabled"
    add(T("security.check.updates.name", "System security updates"), timer_ok,
        T("security.check.updates.detail.ok", "lumina-auto-updates.timer is enabled (daily)") if timer_ok
        else T("security.check.updates.detail.off", "Automatic security updates are not enabled (timer: {timer})",
               timer=timer or T("security.check.updates.timer_missing", "not available")),
        level="warn", status=S("enabled") if timer_ok else S("disabled"),
        meaning=T("security.check.updates.meaning", "Security updates are installed automatically once a day."),
        why=T("security.check.updates.why", "Unpatched packages are the most common way a system is compromised."),
        how=T("security.check.updates.how", "systemctl is-enabled lumina-auto-updates.timer."),
        action=T("security.action.none", "None.") if timer_ok
        else T("security.check.updates.action", "Enable 'Automatic security updates' in Settings > Backup or Maintenance & Recovery."),
        admin=True)

    # ---- firewall
    if find_bin("ufw"):
        fw_ok = ufw_enabled()
        add(T("security.check.firewall.name", "Firewall (UFW)"), fw_ok,
            T("security.check.firewall.detail.ok", "UFW is active") if fw_ok
            else T("security.check.firewall.detail.inactive", "UFW is installed but inactive"),
            level="warn", status=S("enabled") if fw_ok else S("disabled"),
            meaning=T("security.check.firewall.meaning", "A host firewall filters incoming network connections."),
            why=T("security.check.firewall.why", "Reduces exposure of local services on shared or untrusted networks."),
            how=T("security.check.firewall.how", "Located ufw in the system directories and read /etc/ufw/ufw.conf (ENABLED=yes)."),
            action=T("security.action.none", "None.") if fw_ok
            else T("security.check.firewall.action", "Turn on the firewall in Settings > Security (requires administrator authentication)."),
            admin=True)
    else:
        add(T("security.check.firewall.name", "Firewall (UFW)"), False,
            T("security.check.firewall.detail.missing", "ufw is not installed on this system"),
            level="warn", status=S("unsupported"),
            meaning=T("security.check.firewall.meaning", "A host firewall filters incoming network connections."),
            why=T("security.check.firewall.why.short", "Reduces exposure on shared or untrusted networks."),
            how=T("security.check.firewall.how.missing", "Checked /usr/sbin, /sbin, /usr/bin and /bin for ufw."),
            action=T("security.check.firewall.action.missing", "Install ufw with: sudo apt install ufw"), admin=True)

    # ---- disk encryption
    encrypted = False
    try:
        root_src = sh(["findmnt", "-no", "SOURCE", "/"], 5).strip()
        encrypted = root_src.startswith("/dev/mapper/")
        if not encrypted and shutil.which("lsblk"):
            def crypt_path(nodes, under=False):
                for n in nodes or []:
                    is_crypt = under or n.get("type") == "crypt"
                    if n.get("mountpoint") == "/" and is_crypt:
                        return True
                    if crypt_path(n.get("children"), is_crypt):
                        return True
                return False
            raw = sh(["lsblk", "-J", "-o", "NAME,TYPE,MOUNTPOINT,CHILDREN"], 8)
            if raw:
                encrypted = crypt_path(json.loads(raw).get("blockdevices", []))
    except Exception:
        encrypted = False
    add(T("security.check.encryption.name", "Disk encryption"), encrypted,
        T("security.check.encryption.detail.ok", "Root filesystem sits on an encrypted (LUKS) device") if encrypted
        else T("security.check.encryption.detail.off", "Root filesystem is not on a LUKS/crypt device"),
        level="warn", status=S("enabled") if encrypted else S("not_enabled"),
        meaning=T("security.check.encryption.meaning", "The root filesystem is encrypted at rest with LUKS."),
        why=T("security.check.encryption.why", "Protects your files if the computer or disk is lost or stolen."),
        how=T("security.check.encryption.how", "findmnt source for / and lsblk crypt parent check."),
        action=T("security.action.none", "None.") if encrypted
        else T("security.check.encryption.action", "Choose encryption in the installer when reinstalling; it cannot be added to an existing root without reinstalling."),
        admin=True)

    # ---- session lock (trusted external locker)
    locker = find_bin("light-locker-command") or find_bin("dm-tool")
    lock_ok = bool(locker) and bool(find_bin("light-locker") or find_bin("dm-tool"))
    add(T("security.check.lock.name", "Session lock"), lock_ok,
        T("security.check.lock.detail.ok", "Trusted locker available ({locker} via LightDM greeter); survives a shell crash",
          locker=os.path.basename(locker)) if lock_ok
        else T("security.check.lock.detail.missing", "No trusted session locker found (light-locker is not installed)"),
        level="warn", status=S("available") if lock_ok else S("attention"),
        meaning=T("security.check.lock.meaning", "Locking uses light-locker and the LightDM greeter (PAM) — a separate process from the desktop shell."),
        why=T("security.check.lock.why", "The old in-shell lock overlay died with lumina-shell and was not a security boundary."),
        how=T("security.check.lock.how", "Checked /usr/sbin, /sbin, /usr/bin and /bin for light-locker-command / dm-tool and light-locker."),
        action=T("security.action.none", "None.") if lock_ok
        else T("security.check.lock.action", "Install light-locker with: sudo apt install light-locker."),
        admin=True)

    # ---- Secure Boot
    efi = os.path.isdir("/sys/firmware/efi")
    if not efi:
        add(T("security.check.secure_boot.name", "Secure Boot"), True,
            T("security.check.secure_boot.detail.bios", "Legacy BIOS boot: UEFI Secure Boot is not applicable on this system"),
            status=S("unsupported"),
            meaning=T("security.check.secure_boot.meaning", "Secure Boot verifies the bootloader signature under UEFI."),
            why=T("security.check.secure_boot.why", "Helps prevent tampered boot code on UEFI systems."),
            how=T("security.check.secure_boot.how", "Checked for /sys/firmware/efi."),
            action=T("security.check.secure_boot.action.bios", "No action needed on BIOS systems."))
    else:
        sb = None
        try:
            import glob as _g
            for f in _g.glob("/sys/firmware/efi/efivars/SecureBoot-*"):
                with open(f, "rb") as fh:
                    data = fh.read()
                if data:
                    sb = (data[-1] == 1)
                break
        except Exception:
            sb = None
        if sb is None and shutil.which("mokutil"):
            out = sh(["mokutil", "--sb-state"], 5).lower()
            if "secureboot enabled" in out:
                sb = True
            elif "secureboot disabled" in out:
                sb = False
        if sb is True:
            add(T("security.check.secure_boot.name", "Secure Boot"), True,
                T("security.check.secure_boot.detail.enabled", "UEFI Secure Boot is enabled"), status=S("enabled"),
                meaning=T("security.check.secure_boot.meaning.enabled", "The firmware verifies bootloader signatures."),
                why=T("security.check.secure_boot.why.enabled", "Helps prevent boot-level tampering."),
                how=T("security.check.secure_boot.how.enabled", "Read SecureBoot EFI variable / mokutil --sb-state."),
                action=T("security.check.secure_boot.action.none", "None."))
        elif sb is False:
            add(T("security.check.secure_boot.name", "Secure Boot"), False,
                T("security.check.secure_boot.detail.disabled", "UEFI Secure Boot is disabled"), level="warn", status=S("disabled"),
                meaning=T("security.check.secure_boot.meaning.enabled", "The firmware verifies bootloader signatures."),
                why=T("security.check.secure_boot.why.enabled", "Helps prevent boot-level tampering."),
                how=T("security.check.secure_boot.how.enabled", "Read SecureBoot EFI variable / mokutil --sb-state."),
                action=T("security.check.secure_boot.action.disabled", "Enable Secure Boot in firmware if you rely on it; note LuminaOS does not yet claim tested Secure Boot support."),
                admin=True)
        else:
            add(T("security.check.secure_boot.name", "Secure Boot"), False,
                T("security.check.secure_boot.detail.unknown", "Could not determine Secure Boot state"), level="warn", status=S("unknown"),
                meaning=T("security.check.secure_boot.meaning.enabled", "The firmware verifies bootloader signatures."),
                why=T("security.check.secure_boot.why.enabled", "Helps prevent boot-level tampering."),
                how=T("security.check.secure_boot.how.unknown", "EFI variable and mokutil were both unavailable."),
                action=T("security.check.secure_boot.action.unknown", "Check firmware settings."))

    # ---- software sources
    insecure_hits = []
    sources_seen = 0
    sources_error = ""
    try:
        files = ["/etc/apt/sources.list"] + glob.glob("/etc/apt/sources.list.d/*.list") + glob.glob("/etc/apt/sources.list.d/*.sources")
        for f in files:
            try:
                txt = open(f, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for line in txt.splitlines():
                ls = line.strip()
                if not ls or ls.startswith("#"):
                    continue
                if ls.startswith(("deb ", "deb-sbom", "Types:", "URIs:")):
                    sources_seen += 1
                if re.search(r"(trusted\s*=\s*yes|allow-insecure|allow-unauthenticated)", ls, re.I):
                    insecure_hits.append("%s: %s" % (os.path.basename(f), ls[:120]))
        for f in glob.glob("/etc/apt/apt.conf.d/*"):
            try:
                txt = open(f, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for m in re.finditer(r'Acquire::(AllowInsecureRepositories|AllowDowngradeToInsecureRepositories)\s+"true"', txt, re.I):
                insecure_hits.append("%s: %s" % (os.path.basename(f), m.group(0)))
    except Exception as e:
        sources_error = str(e)[:200] or type(e).__name__
        try:
            log_error("security_status: APT sources scan failed", e)
        except Exception:
            pass
    if insecure_hits:
        add(T("security.check.sources.name", "Software sources"), False,
            T("security.check.sources.detail.insecure", "Sources or APT options weaken signature checks: {hits}",
              hits="; ".join(insecure_hits[:2])),
            level="issue", status=S("review"),
            meaning=T("security.check.sources.meaning", "Software sources should be authenticated with signed repository metadata."),
            why=T("security.check.sources.why", "Unsigned or trusted=yes repositories can deliver tampered packages."),
            how=T("security.check.sources.how", "Scanned /etc/apt/sources.list*, sources.list.d and apt.conf.d for trusted=yes / allow-insecure."),
            action=T("security.check.sources.action.insecure", "Remove trusted=yes / allow-insecure entries and use signed-by keyrings."), admin=True)
    elif sources_error:
        add(T("security.check.sources.name", "Software sources"), False,
            _i18n.translate(lang, "security.check.sources.detail.unknown",
                            "Could not scan APT sources: {error}", {"error": sources_error}),
            level="warn", status=S("unknown"),
            meaning=T("security.check.sources.meaning", "Software sources should be authenticated with signed repository metadata."),
            why=T("security.check.sources.why", "Unsigned or trusted=yes repositories can deliver tampered packages."),
            how=_i18n.translate(lang, "security.check.sources.how.unknown",
                                "Attempted to scan /etc/apt/sources.list*, sources.list.d and apt.conf.d; the scan failed.", {}),
            action=T("security.check.sources.action.insecure", "Remove trusted=yes / allow-insecure entries and use signed-by keyrings."), admin=True)
    elif sources_seen:
        add(T("security.check.sources.name", "Software sources"), True,
            T("security.check.sources.detail.ok", "{count} repository entries configured with signature checks", count=sources_seen),
            status=S("trusted"),
            meaning=T("security.check.sources.meaning.ok", "Software sources are authenticated with signed repository metadata."),
            why=T("security.check.sources.why.ok", "Signed metadata protects package integrity."),
            how=T("security.check.sources.how.ok", "Scanned APT source files for insecure options (none found)."),
            action=T("security.check.sources.action.none", "None."))
    else:
        add(T("security.check.sources.name", "Software sources"), False,
            T("security.check.sources.detail.none", "No APT software sources were found"), level="warn", status=S("unknown"),
            meaning=T("security.check.sources.meaning", "Software sources should be authenticated with signed repository metadata."),
            why=T("security.check.sources.why.ok", "Signed metadata protects package integrity."),
            how=T("security.check.sources.how.none", "Scanned /etc/apt/sources.list*."),
            action=T("security.check.sources.action.none_found", "Add a signed Debian repository or local signed LuminaOS repository."), admin=True)

    # ---- backups (personal backup registry)
    last_backup = None
    try:
        reg = _backup.read_registry(HOME)
        last_backup = reg.get("lastBackup")
        if not last_backup:
            newest = None
            for f in glob.glob(os.path.join(HOME, "lumina-backup*.tar.gz")):
                try:
                    m = os.path.getmtime(f)
                    newest = m if newest is None else max(newest, m)
                except OSError:
                    pass
            last_backup = newest
    except Exception:
        last_backup = None
    if not last_backup:
        add(T("security.check.backups.name", "Backups"), False,
            T("security.check.backups.detail.none", "No personal backup has been created yet"), level="warn", status=S("not_configured"),
            meaning=T("security.check.backups.meaning", "A personal backup saves your selected folders to a verified archive."),
            why=T("security.check.backups.why", "Hardware failure or accidental deletion is unrecoverable without a backup."),
            how=T("security.check.backups.how.none", "Checked the backup registry and ~/lumina-backup*.tar.gz."),
            action=T("security.check.backups.action.none", "Create a personal backup in Maintenance & Recovery (optionally include Documents and Pictures)."))
    else:
        age_days = max(0, int((time.time() - float(last_backup)) // 86400))
        recent = age_days <= 14
        add(T("security.check.backups.name", "Backups"), recent,
            T("security.check.backups.detail.recent", "Last personal backup: {days} day(s) ago", days=age_days),
            level="warn", status=S("recent") if recent else S("outdated"),
            meaning=T("security.check.backups.meaning", "A personal backup saves your selected folders to a verified archive."),
            why=T("security.check.backups.why", "Hardware failure or accidental deletion is unrecoverable without a backup."),
            how=T("security.check.backups.how.ok", "Read the last backup timestamp from ~/.config/lumina/backups.json or backup file times."),
            action=T("security.action.none", "None.") if recent
            else T("security.check.backups.action.ok", "Create a fresh backup in Maintenance & Recovery."))

    # ---- recovery
    rec_script = "/etc/grub.d/45_lumina_recovery"
    rec_ok = os.path.isfile(rec_script) and os.access(rec_script, os.X_OK)
    snap_supported = False
    try:
        snap_supported = bool(snapshots_info().get("supported"))
    except Exception:
        snap_supported = False
    add(T("security.check.recovery.name", "Recovery"), rec_ok,
        (T("security.check.recovery.detail.ok_snap", "GRUB safe-graphics recovery entry is installed; btrfs snapshots supported")
         if snap_supported else T("security.check.recovery.detail.ok", "GRUB safe-graphics recovery entry is installed"))
        if rec_ok else T("security.check.recovery.detail.missing", "GRUB recovery entry is not installed in this environment"),
        level="warn", status=S("available") if rec_ok else S("not_configured"),
        meaning=T("security.check.recovery.meaning", "Recovery tools let you repair the desktop, roll back the OS, and restore personal backups."),
        why=T("security.check.recovery.why", "A system you can recover is a system you can trust with daily work."),
        how=T("security.check.recovery.how", "Checked /etc/grub.d/45_lumina_recovery and snapshot support."),
        action=T("security.action.none", "None.") if rec_ok
        else T("security.check.recovery.action", "Use Lumina Rescue (Maintenance & Recovery) for interface, session and data recovery."))

    # ---- installed vs live
    live = is_live_session()
    add(T("security.check.installed.name", "Installed system"), not live,
        T("security.check.installed.detail.ok", "Running from the installed disk") if not live
        else T("security.check.installed.detail.live", "Live ISO session: changes are not saved and demo sign-in is allowed"),
        level="warn", status=S("current") if not live else S("live"),
        meaning=T("security.check.installed.meaning", "An installed system keeps your files, accounts and security settings between reboots."),
        why=T("security.check.installed.why", "Live sessions intentionally use temporary credentials and must never be treated as secure storage."),
        how=T("security.check.installed.how", "Checked for /run/live/medium."),
        action=T("security.action.none", "None.") if not live
        else T("security.check.installed.action", "Install LuminaOS to disk for daily use."))

    # ---- privilege helper policy
    polkit_action = "/usr/share/polkit-1/actions/org.luminaos.pkg.policy"
    polkit_ok = False
    try:
        polkit_ok = ("auth_admin" in open(polkit_action, encoding="utf-8", errors="replace").read())
    except OSError:
        polkit_ok = False
    nopasswd = []
    for f in ("/etc/sudoers.d/lumina", "/etc/sudoers.d/lumina-live"):
        try:
            txt = open(f, encoding="utf-8", errors="replace").read()
            if "NOPASSWD" in txt:
                nopasswd.append(f)
        except OSError:
            pass
    if live:
        add(T("security.check.polkit.name", "Privilege helper policy"), True,
            T("security.check.polkit.detail.live", "Live session uses a temporary passwordless helper (removed on installation); polkit action present: {polkit}", polkit=polkit_ok),
            status=S("live"),
            meaning=T("security.check.polkit.meaning", "Package operations in the live demo run without a password; installed systems ask for authentication."),
            why=T("security.check.polkit.why", "Temporary demo convenience must not become a permanent privilege escalation."),
            how=T("security.check.polkit.how", "Checked live session marker and sudoers/polkit files."),
            action=T("security.check.polkit.action.live", "None in the live session."))
    else:
        ok = polkit_ok and not nopasswd
        detail = (T("security.check.polkit.detail.ok", "polkit action requires administrator authentication; no passwordless package rule present")
                  if ok else
                  (T("security.check.polkit.detail.nopasswd", "Passwordless package rule present: {files}", files=", ".join(nopasswd)) if nopasswd
                   else T("security.check.polkit.detail.missing", "polkit action org.luminaos.pkg with auth_admin was not found")))
        add(T("security.check.polkit.name", "Privilege helper policy"), ok, detail, level="issue" if not ok else "ok",
            status=S("current") if ok else S("attention"),
            meaning=T("security.check.polkit.meaning.installed", "Installing or removing software requires administrator authentication through polkit (auth_admin)."),
            why=T("security.check.polkit.why.installed", "A passwordless root package helper would let any local process install software silently."),
            how=T("security.check.polkit.how.installed", "Checked the polkit action defaults and /etc/sudoers.d for NOPASSWD lumina-pkg rules."),
            action=T("security.action.none", "None.") if ok
            else T("security.check.polkit.action.installed", "Remove passwordless sudoers rules and keep org.luminaos.pkg.policy with auth_admin."),
            admin=True)

    return {"ok": all(c["ok"] for c in checks), "checks": checks, "live": live,
            "time": time.time(), "version": "1.1",
            "passed": sum(1 for c in checks if c["ok"]), "total": len(checks),
            "note": T("security.note", "Verified list of conditions — no arbitrary security percentage is produced.")}

def diagnostics_export():
    """Write a local diagnostics bundle the user can attach to a bug report."""
    s = get_settings()
    keys = ("theme", "language", "motionLevel", "performancePreset", "transparency", "perfShadows",
            "dockSize", "dockMagnify", "widgets", "highContrast", "strongFocus", "screenReader", "uiScale")
    include_logs = bool(s.get("privacyDiagnostics", False))
    report = {
        "format": "lumina-diagnostics", "version": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "system": sysinfo(),
        "stats": stats(),
        "settings": {k: s.get(k) for k in keys},
        "security": security_status(),
        "logsIncluded": include_logs,
        "auditTail": tail_text(AUDIT_FILE) if include_logs else None,
        "shellLogTail": tail_text(os.path.join(HOME, ".cache", "lumina-shell.log")) if include_logs else None,
        "note": ("Logs were included because 'Include logs in diagnostics exports' is enabled in Privacy settings."
                 if include_logs else
                 "Logs were NOT included. Enable 'Include logs in diagnostics exports' in Settings > Privacy to attach them."),
    }
    name = "lumina-diagnostics-%s.json" % time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(HOME, name)
    write_json(path, report)
    return {"ok": True, "path": path}


def tail_text(path, limit=6000):
    try:
        if os.path.getsize(path) > limit:
            with open(path, "rb") as f:
                f.seek(-limit, os.SEEK_END)
                return f.read().decode("utf-8", "replace")
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


# ----------------------------------------------------------------- HTTP
CSP_VALUE = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
             "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
             "connect-src 'self'; font-src 'self' data:; media-src 'self' blob:; "
             "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self';")
_WINTHUMB_CACHE = {}
PORT = int(os.environ.get("LUMINA_PORT", "7700"))
MAX_BODY_BYTES = 4 * 1024 * 1024
ALLOWED_HOSTS = {"127.0.0.1:%d" % PORT, "localhost:%d" % PORT, "[::1]:%d" % PORT}
ALLOWED_ORIGINS = {"http://127.0.0.1:%d" % PORT, "http://localhost:%d" % PORT,
                   "http://[::1]:%d" % PORT}

# ----------------------------------------------------------------- bounded request server
# ThreadingHTTPServer spawns an unbounded thread per connection: a stuck
# handler (subprocess.run on a hung mount, a slow ImageMagick convert, an SSE
# stream) could pile up threads until the process hits its limit and the API
# stops answering.  BoundedThreadingHTTPServer caps concurrent handlers with a
# semaphore.  The accept loop never waits: when every slot is busy the new
# connection gets an immediate 503 JSON response instead of another thread.
# Handlers always run on their own worker thread (never on the accept thread),
# and Handler.timeout bounds how long a stalled client can hold a slot.
try:
    MAX_WORKERS = max(4, min(128, int(os.environ.get("LUMINA_API_MAX_WORKERS", "32"))))
except (TypeError, ValueError):
    MAX_WORKERS = 32
REQUEST_TIMEOUT = 30.0


class BoundedThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64
    reject_queue_size = 64

    def __init__(self, server_address, handler_cls, max_workers=None):
        self.max_workers = max(1, int(max_workers or MAX_WORKERS))
        self._slots = threading.BoundedSemaphore(self.max_workers)
        self._active = 0
        self._rejected = 0
        self._stats_lock = threading.Lock()
        self._reject_queue = queue.Queue(maxsize=self.reject_queue_size)
        super().__init__(server_address, handler_cls)
        self._reject_thread = threading.Thread(target=self._reject_loop,
                                               name="lumina-api-reject", daemon=True)
        self._reject_thread.start()

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            with self._stats_lock:
                self._rejected += 1
            try:
                self._reject_queue.put_nowait(request)
            except queue.Full:
                self._close_quietly(request)
            return
        with self._stats_lock:
            self._active += 1
        try:
            super().process_request(request, client_address)
        except Exception:
            with self._stats_lock:
                self._active -= 1
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._stats_lock:
                self._active -= 1
            self._slots.release()

    def _reject_loop(self):
        while True:
            request = self._reject_queue.get()
            if request is None:
                return
            try:
                self._reject_saturated(request)
            except Exception:
                self._close_quietly(request)

    def server_close(self):
        super().server_close()
        try:
            self._reject_queue.put_nowait(None)
        except queue.Full:
            pass

    def _reject_saturated(self, request):
        body = json.dumps({"ok": False, "error": "server busy: too many concurrent requests"}).encode("utf-8")
        head = ("HTTP/1.1 503 Service Unavailable\r\n"
                "Content-Type: application/json\r\n"
                "Content-Length: %d\r\n"
                "Cache-Control: no-store\r\n"
                "X-Content-Type-Options: nosniff\r\n"
                "Retry-After: 1\r\n"
                "Connection: close\r\n\r\n" % len(body)).encode("ascii")
        try:
            # Wait briefly for the request bytes: closing a socket while the
            # request is still unread makes the kernel send RST, which can
            # discard the 503 before the client reads it.  This runs on the
            # reject worker, never on the accept thread.
            request.settimeout(0.05)
            try:
                request.recv(4096)
            except OSError:
                pass
            request.settimeout(1.0)
            request.sendall(head + body)
            try:
                request.shutdown(socket.SHUT_WR)
            except OSError:
                pass
        except OSError:
            pass
        finally:
            self._close_quietly(request)

    def _close_quietly(self, request):
        try:
            self.shutdown_request(request)
        except Exception:
            pass


class Handler(BaseHTTPRequestHandler):
    server_version = "LuminaAPI/1.0"
    shell = None  # set by lumina-shell
    timeout = REQUEST_TIMEOUT  # bound slow/stalled clients holding a worker slot

    def log_message(self, fmt, *args):
        # Never log query strings: the SSE endpoint accepts the per-boot API
        # token as ?token=, and the default logger would write it to stderr.
        # Per-request logging is opt-in (LUMINA_API_LOG=1): printing every poll
        # filled ~/.cache/lumina-shell.log with one line per request.
        if os.environ.get("LUMINA_API_LOG") != "1":
            return
        try:
            path = self.path.split("?", 1)[0]
        except Exception:
            path = "?"
        print("[api] %s %s" % (self.command, path), flush=True)

    # ---- access control -------------------------------------------------
    def _origin_allowed(self):
        """Reject DNS-rebinding and cross-site browser requests (1.0.1 fix #4).

        - Host must be a loopback name with our port (kills DNS rebinding).
        - Origin, when present (browser requests), must be our own http origin.
        - Sec-Fetch-Site: cross-site is rejected outright.
        - POST/PUT/DELETE bodies must be JSON, so a plain HTML form post from
          any web page can never mutate state (a 'simple' form post carries no
          preflight).
        """
        host = (self.headers.get("Host") or "").strip().lower()
        if host and host not in ALLOWED_HOSTS:
            return False
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in ALLOWED_ORIGINS:
            return False
        if (self.headers.get("Sec-Fetch-Site") or "").lower() == "cross-site":
            return False
        ctype = (self.headers.get("Content-Type") or "").lower()
        if self.command in ("POST", "PUT", "DELETE") and ctype and not ctype.startswith("application/json"):
            return False
        return True

    def _deny(self):
        return self._send(403, {"error": "forbidden origin"})

    def _cors_headers(self):
        origin = (self.headers.get("Origin") or "").strip().lower()
        return {"Access-Control-Allow-Origin": origin} if origin in ALLOWED_ORIGINS else {}

    def _browser_same_origin(self):
        """True only for browser requests coming from our own WebKit pages.

        Used for the tokenless pixel routes (icons, wallpapers, thumbnails)
        that <img>/CSS consumers load without headers.  The headers are
        forgeable by a local process, so those routes expose only confined
        pixel data; data GETs and all POSTs require the session token.
        """
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "same-origin":
            return True
        ref = (self.headers.get("Referer") or "").strip()
        if not ref:
            return False
        for origin in ALLOWED_ORIGINS:
            if ref == origin or ref.startswith(origin + "/"):
                return True
        return False

    def _token_ok(self, q=None):
        """Token check that also accepts ?token= (EventSource cannot set headers)."""
        if token_ok(self.headers):
            return True
        tok = str((q or {}).get("token", "") or "")
        cached = api_token()
        return bool(tok) and bool(cached) and hmac.compare_digest(tok.encode("utf-8"), cached.encode("utf-8"))

    def _rate_key(self, q=None):
        """Rate-limit key for this request: token digest when authenticated."""
        tok = (self.headers.get("X-Lumina-Token") or "").strip() or str((q or {}).get("token", "") or "")
        cached = api_token()
        if tok and cached and hmac.compare_digest(tok.encode("utf-8"), cached.encode("utf-8")):
            return rate_key(tok, self.client_address[0])
        return rate_key(None, self.client_address[0])

    def _send(self, code, body, ctype="application/json", extra=None):
        self._last_status = code
        if code >= 400 and isinstance(body, dict):
            body = error_payload(code, body)
        if isinstance(body, (dict, list)) or body is None:
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store" if ctype == "application/json" else "max-age=60")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if ctype == "text/html":
            self.send_header("Content-Security-Policy", CSP_VALUE)
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _file(self, path, ctype=None, cache=True):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except Exception:
            return self._send(404, {"error": "not found"})
        ctype = ctype or mimetypes.guess_type(path)[0] or "application/octet-stream"
        self._last_status = 200
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if path.endswith(".html") or (ctype and ctype.startswith("text/html")):
            self.send_header("Content-Security-Policy", CSP_VALUE)
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            raise ValueError("Invalid Content-Length")
        if n < 0:
            raise ValueError("Invalid Content-Length")
        if n == 0:
            return {}
        if n > MAX_BODY_BYTES:
            raise ValueError("Request body too large")
        raw = self.rfile.read(n)
        try:
            data = json.loads(raw)
        except Exception:
            raise ValueError("Invalid JSON body")
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def do_OPTIONS(self):
        if not self._origin_allowed():
            return self._deny()
        self.send_response(204)
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Lumina-Token")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    # Endpoints that stay readable without a token.  Binary/image routes are
    # consumed from <img> tags and CSS url() (which cannot set headers), carry
    # no personal data beyond pixels, and the same-origin CORS policy already
    # stops foreign pages from *reading* them.  /ui/* is the shell itself.
    # Every open asset route resolves only inside its own asset roots:
    # wallpapers -> bundled + user: wallpapers, icon -> theme icons,
    # fs/thumb -> image files under the user's home.  winthumb needs the token.
    # There is no token bootstrap endpoint: the shell injects the token into
    # its own WebKit pages, so a process that cannot read the 0600 token file
    # cannot obtain it.
    OPEN_GET = frozenset((
        "/api/health",
        "/api/icon", "/api/fs/thumb", "/api/winicon",
        "/api/wallpaper/blur", "/api/wallpaper/file", "/api/wallpaper/preview", "/api/wallpaper/sized",
    ))

    def do_GET(self):
        self._last_status = 200
        if not self._origin_allowed():
            audit_log(self.client_address[0], "GET", self.path.split("?")[0], False, "forbidden origin")
            return self._deny()
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        p = u.path
        ip = self.client_address[0]
        # The old token bootstrap is gone: the token is injected into the
        # shell's own WebKit pages by lumina-shell/lumina-app, never served
        # over HTTP.  Keep an explicit 404 so no request can obtain it.
        if p == "/api/auth/token":
            audit_log(ip, "GET", p, False, "removed endpoint")
            return self._send(404, {"error": "not found"})
        if p == "/" or p == "":
            p = "/ui/desktop.html"
        # The shell's own HTML/CSS/JS is not data: serving it is bounded by the
        # files on disk and it is what the session needs to start at all, so it
        # must never be throttled (a 429 here is a black desktop).
        if p.startswith("/ui/"):
            f = os.path.realpath(os.path.join(UI, p[4:]))
            if not f.startswith(UI + os.sep) and f != os.path.realpath(UI):
                audit_log(ip, "GET", p, False, "forbidden")
                return self._send(403, {"error": "forbidden"})
            return self._file(f, cache=False)
        if not p.startswith("/api/"):
            return self._send(404, {"error": "not found"})
        # Icons, wallpapers, thumbnails and the event stream draw from their
        # own budget so a screenful of <img> tags can never starve the data
        # endpoints -- or be starved by them.  Heavy endpoints (search,
        # thumbnails, metrics) have dedicated buckets (see RATE_BUCKETS) and
        # concurrency caps so a stuck search cannot occupy every worker slot.
        # Authenticated requests are keyed by token so unauthenticated local
        # clients cannot 429 the desktop UI.
        authed = self._token_ok(q)
        bucket = rate_bucket(p)
        if not rate_check(self._rate_key(q), bucket):
            audit_log(ip, "GET", p, False, "rate limited")
            return self._send(429, {"error": "rate limited"})
        # Every data endpoint requires the per-session token (headers or
        # ?token=).  The shell and app hosts inject it into their WebKit pages
        # at load; there is no HTTP token bootstrap.
        if not authed:
            if p not in self.OPEN_GET or (p != "/api/health" and not self._browser_same_origin()):
                audit_log(ip, "GET", p, False, "unauthorized")
                return self._send(401, {"error": "authentication required"})
        slot = acquire_heavy_slot(bucket)
        if slot is False:
            audit_log(ip, "GET", p, False, "busy")
            return self._send(503, {"ok": False, "error": "server busy: too many concurrent %s requests" % bucket},
                              extra={"Retry-After": "1"})
        try:
            result = self.route_get(p, q)
            code = getattr(self, "_last_status", 200)
            if code >= 400:
                audit_log(ip, "GET", p, False, "status %d" % code)
            else:
                audit_log(ip, "GET", p, True, "")
            return result
        except Exception as e:
            import traceback; traceback.print_exc()
            audit_log(ip, "GET", p, False, str(e))
            return self._send(500, {"ok": False, "error": str(e)})
        finally:
            release_heavy_slot(slot)

    def do_POST(self):
        self._last_status = 200
        if not self._origin_allowed():
            audit_log(self.client_address[0], "POST", self.path.split("?")[0], False, "forbidden origin")
            return self._deny()
        u = urllib.parse.urlparse(self.path)
        ip = self.client_address[0]
        p = u.path
        bucket = "auth" if p in ("/api/auth", "/api/password", "/api/users/password",
                                 "/api/users/add", "/api/users/remove") else "mutating"
        if not rate_check(self._rate_key(), bucket):
            audit_log(ip, "POST", p, False, "rate limited")
            return self._send(429, {"error": "rate limited"})
        try:
            body = self._body()
        except ValueError as e:
            audit_log(ip, "POST", p, False, str(e))
            return self._send(400, {"ok": False, "error": str(e)})
        try:
            result = self.route_post(u.path, body)
            code = getattr(self, "_last_status", 200)
            if code >= 400:
                audit_log(ip, "POST", p, False, "status %d" % code)
            else:
                audit_log(ip, "POST", p, True, "")
            return result
        except ValueError as e:
            audit_log(ip, "POST", p, False, str(e))
            return self._send(400, {"ok": False, "error": str(e) or "Invalid request"})
        except Exception as e:
            import traceback; traceback.print_exc()
            audit_log(ip, "POST", p, False, str(e))
            return self._send(500, {"ok": False, "error": str(e)})

    # ---- GET routes
    def route_get(self, p, q):
        S = Handler.shell
        if p == "/api/health":
            return self._send(200, {"ok": True, "service": "lumina-api", "version": "1.0"})
        if p == "/api/events":
            # Token comes as ?token= because EventSource cannot set headers;
            # the generic do_GET gate already validated it before routing.
            qq = HUB.add()
            if qq is None:
                return self._send(503, {"ok": False, "error": "server busy: too many event streams"},
                                  extra={"Retry-After": "1"})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in self._cors_headers().items():
                self.send_header(k, v)
            self.end_headers()
            try:
                try:
                    self.connection.settimeout(SSE_WRITE_TIMEOUT)
                except OSError:
                    pass
                self.wfile.write(b": hello\n\n"); self.wfile.flush()
                HUB.touch(qq)
                while True:
                    try:
                        msg = qq.get(timeout=SSE_PING_SECS)
                        self.wfile.write(("data: %s\n\n" % msg).encode())
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    HUB.touch(qq)
            except Exception:
                pass
            finally:
                HUB.remove(qq)
            return
        if p == "/api/settings":
            return self._send(200, get_settings())
        if p == "/api/settings/export":
            return self._send(200, {"format": "lumina-settings", "version": 1,
                                    "exported": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                    "settings": get_settings()})
        if p == "/api/drafts":
            items = read_json(DRAFTS_FILE, [])
            return self._send(200, {"items": items if isinstance(items, list) else []})
        if p == "/api/first-run/status":
            return self._send(200, first_run_status())
        if p == "/api/system/check":
            return self._send(200, installed_boot_checks())
        if p == "/api/readiness":
            return self._send(200, system_check())
        if p == "/api/sys":
            return self._send(200, sysinfo())
        if p == "/api/stats":
            return self._send(200, stats())
        if p == "/api/apps":
            return self._send(200, (S.apps() if S else []) or [])
        if p == "/api/icon":
            name = str(q.get("name", "")).strip()
            try:
                size = max(16, min(512, int(q.get("size", 64))))
            except (TypeError, ValueError):
                size = 64
            f = None
            if S and _icon_name_allowed(name):
                try:
                    f = S.icon_file(name, size)
                except Exception:
                    f = None
            if f and _icon_path_allowed(f):
                return self._file(f)
            return self._file(os.path.join(UI, "img", "app-generic.svg"))
        if p == "/api/windows":
            return self._send(200, (S.windows() if S else []) or [])
        if p == "/api/winicon":
            xid = str(q.get("xid", "0")).strip()
            data = None
            if S and re.fullmatch(r"\d{1,12}", xid):
                try:
                    data = S.window_icon_png(int(xid))
                except Exception:
                    data = None
            if data:
                return self._send(200, data, "image/png")
            return self._file(os.path.join(UI, "img", "app-generic.svg"))
        if p == "/api/winthumb":
            xid = str(q.get("xid", "0")).strip()
            if not re.fullmatch(r"\d{1,12}", xid):
                return self._send(400, {"error": "invalid window id"})
            try:
                w = max(32, min(1024, int(q.get("w", "480"))))
            except (TypeError, ValueError):
                w = 480
            now = time.time()
            # Geometry (g=x,y,w,h from the window list) is part of the key so a
            # moved or resized window captures a fresh thumbnail immediately;
            # an unchanged window keeps hitting the cache for 5s.
            g = str(q.get("g", ""))[:40]
            key = (xid, w, g)
            cached = _WINTHUMB_CACHE.get(key)
            if cached and now - cached[0] < 5.0:
                return self._send(200, cached[1], "image/jpeg")
            try:
                out = subprocess.run(["import", "-silent", "-window", xid, "-resize", "%dx" % w, "jpg:-"],
                                     capture_output=True, timeout=2).stdout
            except Exception:
                out = b""
            if out:
                if len(_WINTHUMB_CACHE) >= 64:
                    _WINTHUMB_CACHE.clear()
                _WINTHUMB_CACHE[key] = (now, out)
                return self._send(200, out, "image/jpeg")
            return self._send(404, {"error": "no thumb"})
        if p == "/api/workspaces":
            return self._send(200, (S.workspaces() if S else None) or {"count": 1, "active": 0})
        if p == "/api/procs":
            pids = S.window_pids() if S else set()
            return self._send(200, processes(pids))
        if p == "/api/services":
            return self._send(200, services())
        if p == "/api/startup":
            return self._send(200, autostart_list())
        if p == "/api/users":
            users = []
            for u in psutil.users():
                users.append({"name": u.name, "terminal": u.terminal, "host": u.host, "started": u.started})
            me = pwd.getpwuid(os.getuid()).pw_name
            if not any(x["name"] == me for x in users):
                users.insert(0, {"name": me, "terminal": "Lumina session", "host": "", "started": psutil.boot_time()})
            for u in users:
                ps = [x for x in psutil.process_iter(["username", "memory_info"]) if x.info["username"] == u["name"]]
                u["mem"] = sum((x.info["memory_info"].rss if x.info["memory_info"] else 0) for x in ps)
                u["procs"] = len(ps)
            return self._send(200, users)
        if p == "/api/fs/list":
            r = list_dir(q.get("path"), q.get("hidden") == "1")
            if isinstance(r, dict) and r.get("ok") is False:
                return self._send(int(r.pop("status", 400)), r)
            return self._send(200, r)
        if p == "/api/fs/places":
            return self._send(200, {"places": places(), "drives": drives(), "home": HOME})
        if p == "/api/fs/recent":
            return self._send(200, recent_files(int(q.get("limit", 12))))
        if p == "/api/fs/search":
            return self._send(200, search_files(q.get("q", "")))
        if p == "/api/fs/raw":
            return self._file(safe_path(q.get("path")), cache=False)
        if p == "/api/fs/thumb":
            if not get_settings().get("privacyThumbnails", True):
                return self._send(404, {"error": "Thumbnails are turned off in Privacy settings"})
            src = thumb_source(q.get("path"))
            if not src:
                return self._send(404, {"error": "not found"})
            try:
                key = re.sub(r"[^A-Za-z0-9]", "_", src)[-120:] + "_%d" % int(os.path.getmtime(src))
            except OSError:
                return self._send(404, {"error": "not found"})
            dst = os.path.join(CACHE, "thumbs", key + ".jpg")
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                sh(["convert", src + "[0]", "-thumbnail", "256x256", "-quality", "80", dst], 15)
            return self._file(dst if os.path.exists(dst) else os.path.join(UI, "img", "app-generic.svg"))
        if p == "/api/fs/read":
            path = safe_path(q.get("path"))
            try:
                if not os.path.isfile(path):
                    return self._send(404, {"error": "not found"})
                if os.path.getsize(path) > 8 * 1024 * 1024:
                    return self._send(413, {"error": "File too large"})
                with open(path, "rb") as f:
                    data = f.read()
            except OSError:
                return self._send(404, {"error": "not found"})
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                text = data.decode("latin-1")
            add_recent(path)
            return self._send(200, {"path": path, "text": text})
        if p == "/api/audio":
            return self._send(200, audio_get())
        if p == "/api/net":
            return self._send(200, net_get())
        if p == "/api/bt":
            return self._send(200, bt_get())
        if p == "/api/display":
            return self._send(200, display_get())
        if p == "/api/notifications":
            return self._send(200, _notifs)
        if p == "/api/wallpapers":
            d = os.path.join(UI, "img", "wallpapers")
            user_d = os.path.join(HOME, ".local/share/lumina/wallpapers")
            items = [{"name": f, "url": "/ui/img/wallpapers/" + f} for f in sorted(os.listdir(d)) if f.endswith(".jpg")]
            if os.path.isdir(user_d):
                items += [{"name": "user:" + f,
                           "url": "/api/wallpaper/preview?name=" + urllib.parse.quote("user:" + f)}
                          for f in sorted(os.listdir(user_d)) if _is_image_name(f)]
            return self._send(200, {"items": items, "credits": read_json(os.path.join(d, "credits.json"), [])})
        if p == "/api/wallpaper/preview":
            # A small, cached picture for the Background grid.  This has to be
            # an open asset endpoint: the grid paints it from an <img> tag,
            # which cannot send the API token, and /api/fs/raw requires one --
            # that made every user wallpaper look like a broken image.
            name = q.get("name") or ""
            src = wallpaper_file(name)
            if not src or not os.path.isfile(src):
                return self._send(404, {"error": "not found"})
            if not get_settings().get("privacyThumbnails", True):
                return self._file(src, cache=True)
            key = re.sub(r"[^A-Za-z0-9]", "_", name)[-100:] + "_%d" % int(os.path.getmtime(src))
            dst = os.path.join(CACHE, "wallpreviews", key + ".jpg")
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                sh(["convert", src + "[0]", "-thumbnail", "520x360^", "-gravity", "center",
                    "-extent", "520x360", "-quality", "82", dst], 20)
            return self._file(dst if os.path.exists(dst) else src, cache=True)
        if p == "/api/wallpaper/blur":
            name = q.get("name") or get_settings()["wallpaper"]
            # Glass surfaces paint this image at screen size; a 640px source was
            # upscaled 3x on every repaint (slow on software rendering), so
            # render it at the requested screen size instead.  The blur radius
            # scales with the width to keep the same look.
            try:
                bw = max(320, min(3840, int(q.get("w", 640))))
                bh = max(180, min(2160, int(q.get("h", 360))))
            except Exception:
                bw, bh = 640, 360
            # no-store: a changed wallpaper must show up on the next paint, not
            # an hour later from the image cache (that was "set wallpaper, nothing happened")
            bp = blur_wallpaper(name, bw, bh, q.get("theme") or "dark")
            if not bp or not os.path.isfile(bp):
                return self._send(404, {"error": "not found"})
            return self._file(bp, cache=False)
        if p == "/api/wallpaper/file":
            return self._file(self.wall_path(q.get("name") or get_settings()["wallpaper"]), cache=False)
        if p == "/api/wallpaper/sized":
            # Screen-sized copy of the wallpaper: the originals are 2560x1440 or
            # larger, and scaling one down on every repaint (software rendering)
            # made every animation that touches the desktop crawl.  Cached per
            # size and regenerated when the source changes.
            name = q.get("name") or get_settings()["wallpaper"]
            try:
                w = max(320, min(3840, int(q.get("w", 1920))))
                h = max(240, min(2160, int(q.get("h", 1080))))
            except Exception:
                w, h = 1920, 1080
            sp = sized_wallpaper(name, w, h)
            if not sp or not os.path.isfile(sp):
                return self._send(404, {"error": "not found"})
            return self._file(sp, cache=False)
        if p == "/api/store":
            return self._send(200, localize_store_catalog(
                _catalog.enrich_catalog(store_catalog(), CONF_DIR, is_live_session())))
        if p == "/api/store/owner":
            d = os.path.basename(q.get("desktop", "").strip())
            info = {"desktop": d, "pkg": None, "kind": None, "name": d}
            if not d.endswith(".desktop"):
                return self._send(200, info)
            for base in ["/usr/share/applications", "/usr/local/share/applications", os.path.join(HOME, ".local/share/applications"),
                         "/var/lib/flatpak/exports/share/applications"]:
                f = os.path.join(base, d)
                if os.path.isfile(f):
                    for l in open(f, errors="ignore"):
                        if l.startswith("Name="):
                            info["name"] = l[5:].strip(); break
                    if "flatpak" in base:
                        info.update(pkg=d[:-8], kind="flatpak")
                    else:
                        out = sh(["dpkg-query", "-S", os.path.realpath(f)])
                        if ":" in out:
                            info.update(pkg=out.split(":")[0].strip(), kind="apt")
                    break
            return self._send(200, info)
        if p == "/api/store/jobs":
            return self._send(200, [{k: v for k, v in j.items() if k != "log"} for j in STORE_JOBS.values()])
        if p == "/api/store/history":
            hist = read_json(STORE_HISTORY_FILE, [])
            return self._send(200, {"items": hist[:50] if isinstance(hist, list) else []})
        if p == "/api/update/history":
            hist = read_json(UPDATE_HISTORY_FILE, [])
            need, journal = update_recovery_needed()
            return self._send(200, {"history": hist[:30] if isinstance(hist, list) else [],
                                    "journal": journal, "recoveryNeeded": bool(need)})
        if p == "/api/backup/list":
            extra = get_settings().get("backupDir")
            return self._send(200, _backup.list_backups(HOME, extra))
        if p == "/api/updates/check":
            return self._send(200, _updates.check_updates(sh, sh_rc, force=q.get("refresh") == "1",
                                                          settings=get_settings()))
        if p == "/api/updates/info":
            return self._send(200, _updates.channel_info(get_settings()))
        # ---------------------------------------------------------------- i18n / Spaces / Lens / Data Saver / Accessibility
        if p.startswith("/api/i18n"):
            lang = p.split("/")[-1] if p != "/api/i18n" else "all"
            if lang == "all":
                return self._send(200, {"ok": True, "rtl": ["ur"], "languages": _i18n.bundle()})
            return self._send(200, {"ok": True, "language": lang, "rtl": _i18n.rtl(lang),
                                    "translations": _i18n.load(lang)})
        if p == "/api/spaces":
            return self._send(200, _spaces.get_state(CONF_DIR))
        if p == "/api/help/guide":
            r = help_guide()
            return self._send(200 if r.get("ok") else 404, r)
        if p == "/api/lens/status":
            return self._send(200, _lens.status(get_settings(), CONF_DIR, cache_dir=CACHE))
        if p == "/api/lens/search":
            q_lens = q.get("q", "")
            st = get_settings()
            apps_fn = (lambda: S.apps() if S else []) if hasattr(S, "apps") else None
            return self._send(200, _lens.query(
                q_lens, HOME, st, recent_fn=recent_files,
                catalog_fn=store_catalog,
                apps_fn=apps_fn, conf=CONF_DIR, history_dir=CACHE))
        if p == "/api/data-saver":
            return self._send(200, _ds.report(get_settings(), sh, timer_fn=auto_update_timer_state))
        if p == "/api/data-saver/traffic":
            return self._send(200, _ds.traffic_counters())
        if p == "/api/accessibility/status":
            return self._send(200, accessibility_status())
        if p == "/api/input/touchpad":
            return self._send(200, pointer_status())
        if p == "/api/security/status":
            return self._send(200, security_status())
        if p == "/api/timezones":
            zones = sh(["timedatectl", "list-timezones"]).split()
            cur = sh(["timedatectl", "show", "-p", "Timezone", "--value"]) or time.tzname[0]
            return self._send(200, {"zones": zones, "current": cur})
        if p == "/api/snapshots":
            return self._send(200, snapshots_info())
        if p == "/api/compat":
            return self._send(200, compat_info())
        if p == "/api/drivers":
            return self._send(200, drivers_status())
        if p == "/api/compat/centre":
            return self._send(200, _catalog.compat_overview(compat_info(), CONF_DIR, is_live_session()))
        if p == "/api/compat/report":
            return self._send(200, _catalog.compat_report(compat_info(), CONF_DIR))
        if p == "/api/hardware/certification":
            return self._send(200, _catalog.load_hw_db(CONF_DIR))
        if p == "/api/terminal/status":
            terms = [t for t in ("xfce4-terminal", "gnome-terminal", "xterm", "lxterminal", "mate-terminal", "alacritty", "kitty") if shutil.which(t)]
            return self._send(200, {
                "ok": True,
                "installed": terms,
                "kaliProfile": os.path.exists(os.path.expanduser("~/.lumina-kali-profile")),
                "kaliRepo": os.path.exists("/etc/apt/sources.list.d/kali.list")
            })
        if p == "/api/power/profile/get":
            return self._send(200, {"profile": get_settings().get("performancePreset", "balanced")})
        if p == "/api/power/capabilities":
            ok, reason = hibernate_capability()
            return self._send(200, {"hibernate": ok, "reason": reason})
        if p == "/api/display/brightness/get":
            saved = get_settings().get("brightness", 100)
            st = brightness_state()
            return self._send(200, {"level": st["level"] if st.get("level") is not None else saved,
                                    "saved": saved, "supported": st["supported"], "mechanism": st["mechanism"]})
        if p == "/api/policy":
            return self._send(200, _lifecycle.compute_policy(get_settings(), stats(), locked=session_locked()))
        if p == "/api/settings/revisions":
            revs = _load_revisions()
            return self._send(200, {"ok": True, "current": _current_revision(),
                                    "items": [{"rev": r.get("rev"), "time": r.get("time"),
                                               "changed": r.get("changed", [])} for r in revs
                                              if isinstance(r, dict)]})
        if p == "/api/settings/state":
            cur = get_settings()
            return self._send(200, {"ok": True, "requested": {k: cur.get(k) for k in DEFAULTS},
                                    "saved": cur, "revision": cur.get("revision"),
                                    "effective": {"policy": _lifecycle.compute_policy(cur, stats(), locked=session_locked()),
                                                  "brightness": brightness_state()}})
        if p == "/api/display/capabilities":
            return self._send(200, _display.describe(get_settings(), shell=S))
        if p == "/api/audio/input":
            return self._send(200, {"devices": audio_inputs()})
        if p == "/api/firewall/status":
            ufw_bin = find_bin("ufw")
            rules = ""
            if ufw_bin:
                try:
                    import subprocess as _sp
                    r = _sp.run([ufw_bin, "status"], capture_output=True, text=True, timeout=5)
                    rules = r.stdout if "Status:" in r.stdout else ""
                except Exception:
                    rules = ""
            return self._send(200, {"installed": bool(ufw_bin), "enabled": ufw_enabled(), "rules": rules})
        if p == "/api/update/auto/get":
            timer = auto_update_timer_state()
            enabled = timer == "enabled"
            st = get_settings()
            paused = bool(st.get("dataSaver", False)) and bool(st.get("dsPausedAutoUpdates", False)) and not enabled
            return self._send(200, {"ok": True, "enabled": enabled, "effective": enabled,
                                    "mechanism": _ds.AUTO_UPDATE_TIMER, "raw": timer,
                                    "pausedByDataSaver": paused})
        if p == "/api/users/list":
            users = []
            try:
                import pwd as _pwd
                for ent in _pwd.getpwall():
                    if ent.pw_uid >= 1000:
                        users.append({"name": ent.pw_name, "uid": ent.pw_uid, "home": ent.pw_dir,
                                      "shell": ent.pw_shell,
                                      "fullname": (ent.pw_gecos.split(",")[0] or ent.pw_name)})
            except Exception:
                pass
            return self._send(200, {"users": users})
        if p == "/api/audio/outputs":
            return self._send(200, {"outputs": audio_outputs()})
        if p == "/api/printers/list":
            printers = []
            default = ""
            try:
                import subprocess as _sp
                r = _sp.run(["lpstat", "-d", "-p"], capture_output=True, text=True, timeout=5)
                for line in r.stdout.splitlines():
                    if line.startswith("system default destination:"):
                        default = line.split(":", 1)[1].strip()
                    elif line.startswith("printer "):
                        parts = line.split(None, 2)
                        raw = parts[2] if len(parts) > 2 else ""
                        low = raw.lower()
                        if "now printing" in low:
                            status = "Printing"
                        elif "is idle" in low:
                            status = "Idle"
                        elif "disabled" in low:
                            status = "Disabled"
                        else:
                            status = raw
                        printers.append({"name": parts[1], "default": parts[1] == default,
                                         "status": status})
            except Exception:
                pass
            return self._send(200, {"printers": printers, "available": bool(shutil.which("lpstat")),
                                    "default": default})
        if p == "/api/clipboard/history":
            return self._send(200, {"items": clipboard_history()})
        # ---------------------------------------------------------------- AI (in-process, token-gated)
        if p == "/api/ai/status":
            return self._send(200, _ai.status(probe=q.get("probe") == "1"))
        if p == "/api/ai/models":
            lm = _ai.list_models(force=q.get("refresh") == "1")
            code = int(lm.pop("status", 200))
            return self._send(code, lm)
        if p == "/api/ai/config":
            return self._send(200, _ai.get_config())
        # ---------------------------------------------------------------- Operation Manager (Activity Centre)
        if p == "/api/ops":
            oid = q.get("id")
            if oid:
                rec = OPS.get(oid)
                if not rec:
                    return self._send(404, {"ok": False, "error": "Operation not found"})
                return self._send(200, {"ok": True, "operation": rec})
            lim = int(q.get("limit") or 100)
            inc = q.get("all", "1") != "0"
            return self._send(200, OPS.list(include_finished=inc, limit=lim))
        if p == "/api/ops/summary":
            return self._send(200, dict(OPS.summary(), ok=True))
        # ---------------------------------------------------------------- Privacy Centre
        if p == "/api/privacy/report":
            return self._send(200, localize_privacy_report(
                _privacy.build_report(HOME, CACHE, CONF_DIR, get_settings())))
        if p == "/api/live-policy":
            return self._send(200, {"ok": True, "live": is_live_session(), **_live_policy.describe()})
        if p == "/api/rescue/overview":
            need, _journal = update_recovery_needed()
            return self._send(200, _rescue.overview(
                HOME, CONF_DIR, CACHE, hooks={
                    "backups": _backup.list_backups(HOME, get_settings().get("backupDir"))["items"],
                    "drafts": read_json(DRAFTS_FILE, []),
                    "privacy": localize_privacy_report(_privacy.build_report(HOME, CACHE, CONF_DIR, get_settings())),
                    "snapshots": snapshots_info(),
                    "recoveryNeeded": need,
                }))
        return self._send(404, {"error": "unknown endpoint " + p})

    def wall_path(self, name):
        return wallpaper_file(name)

    # ---- POST routes
    def route_post(self, p, b):
        S = Handler.shell
        # Default-deny: every mutating endpoint requires a valid per-session
        # API token (X-Lumina-Token header).  lumina-shell and lumina-app
        # inject it into their own WebKit pages; lumina-ctl and other native
        # clients read it from the 0600 token file.  Unlike the old allowlist,
        # new endpoints are safe by default.
        if not token_ok(self.headers):
            return self._send(401, {"error": "authentication required"})
        if p == "/api/settings":
            try:
                return self._send(200, set_settings(b))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
        if p == "/api/first-run/complete":
            if is_live_session():
                return self._send(400, {"ok": False, "error": "Setup is available only after installation."})
            res = complete_first_run()
            return self._send(200 if res.get("ok") else 500, res)
        if p == "/api/launch":
            ok = bool(S.launch(b.get("id"), b.get("args") or [])) if S else False
            if ok:
                return self._send(200, {"ok": True})
            if not S:
                return self._send(503, {"ok": False, "error": "The desktop shell is not running."})
            return self._send(404, {"ok": False, "error": "App not found or could not be started"})
        if p == "/api/app/open":
            # Launches built-in apps: the id is validated against the known app
            # list and the command is passed to execve directly, so no shell is
            # involved.
            aid = b.get("id", "")
            if not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", aid):
                return self._send(400, {"ok": False, "error": "invalid app id"})
            if not os.path.isfile(os.path.join(UI, "apps", aid + ".html")):
                return self._send(404, {"ok": False, "error": "unknown app"})
            args = [str(a) for a in (b.get("args") or [])][:16]
            try:
                spawn(["lumina-app", aid] + args)
            except Exception as e:
                return self._send(503, {"ok": False, "error": "Could not start %s: %s" % (aid, e)})
            return self._send(200, {"ok": True})
        if p == "/api/open-url":
            url = str(b.get("url", "")).strip()
            if len(url) > 2048 or not re.match(r"^https?://", url, re.I) or re.search(r"[\s\x00-\x1f\x7f]", url):
                return self._send(400, {"ok": False, "error": "Only http and https links can be opened"})
            try:
                parsed = urllib.parse.urlparse(url)
                if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
                    raise ValueError("bad url")
            except Exception:
                return self._send(400, {"ok": False, "error": "Only http and https links can be opened"})
            spawn(["xdg-open", url])
            return self._send(200, {"ok": True})
        if p == "/api/install/launch":
            if not (shutil.which("lumina-install") or os.path.exists("/usr/bin/lumina-install")):
                return self._send(503, {"ok": False, "error": "The installer is not available in this session"})
            spawn(["lumina-install"])
            return self._send(200, {"ok": True})
        if p == "/api/clipboard/image":
            src = safe_path(str(b.get("path") or ""))
            mime = mimetypes.guess_type(src)[0] or ""
            if not b.get("path") or not os.path.isfile(src) or not mime.startswith("image/"):
                return self._send(400, {"ok": False, "error": "That picture could not be found"})
            if not shutil.which("xclip"):
                return self._send(503, {"ok": False, "error": "xclip is not installed"})
            spawn(["xclip", "-selection", "clipboard", "-t", mime, "-i", src])
            return self._send(200, {"ok": True})
        if p == "/api/input/accel":
            try:
                value = int(b.get("value", 0))
            except (TypeError, ValueError):
                value = 999
            if value < -10 or value > 10:
                return self._send(400, {"ok": False, "error": "Pointer speed must be between -10 and 10"})
            if not shutil.which("xinput"):
                return self._send(503, {"ok": False, "error": "xinput is not installed"})
            speed = value / 10.0
            applied = 0
            for dev in sh(["xinput", "list", "--id-only"]).split():
                if re.fullmatch(r"\d+", dev):
                    if sh_rc(["xinput", "set-prop", dev, "libinput Accel Speed", "%.2f" % speed])[0] == 0:
                        applied += 1
            persist_error = ""
            if applied:
                try:
                    set_settings({"pointer": value})
                except Exception as e:
                    persist_error = str(e)[:200] or type(e).__name__
                    log_error("pointer speed applied but not saved", e)
            ok = bool(applied) and not persist_error
            error = ""
            if not applied:
                error = "No pointer devices accepted the setting"
            elif persist_error:
                error = "Pointer speed was applied but could not be saved: %s" % persist_error
            code = 200 if ok else (500 if persist_error else 400)
            return self._send(code, {"ok": ok, "value": value, "devices": applied,
                                     "error": error, "persisted": not persist_error})
        if p == "/api/input/touchpad":
            patch = {}
            for key, setting in (("tapToClick", "touchpadTap"), ("naturalScroll", "touchpadNaturalScroll"),
                                 ("disableWhileTyping", "touchpadDwt")):
                if key in b:
                    patch[setting] = bool(b[key])
            if "scrollMethod" in b:
                method = str(b.get("scrollMethod") or "").strip()
                if method not in ("twofinger", "edge", "both"):
                    return self._send(400, {"ok": False, "error": "scrollMethod must be twofinger, edge or both"})
                patch["touchpadScrollMethod"] = method
            if "pointer" in b:
                try:
                    pv = int(b.get("pointer"))
                except (TypeError, ValueError):
                    pv = 999
                if pv < -10 or pv > 10:
                    return self._send(400, {"ok": False, "error": "Pointer speed must be between -10 and 10"})
                patch["pointer"] = pv
            if not patch:
                return self._send(400, {"ok": False, "error": "No touchpad setting provided"})
            s = set_settings(patch)
            res = apply_pointer_settings(s)
            st = pointer_status()
            st.update({"ok": bool(res.get("ok")), "applied": res.get("applied", 0),
                       "error": "" if res.get("ok") else res.get("error", "No pointer devices accepted the setting")})
            return self._send(200 if res.get("ok") else 400, st)
        if p == "/api/network/editor":
            if not shutil.which("nm-connection-editor"):
                return self._send(503, {"ok": False, "error": "Network connection editor is not installed"})
            spawn(["nm-connection-editor"])
            return self._send(200, {"ok": True})
        if p == "/api/settings/reset":
            s = set_settings(dict(DEFAULTS))
            return self._send(200, {"ok": True, "settings": s,
                                    "message": "All settings restored to defaults (previous configuration saved as a revision)."})
        if p == "/api/settings/import":
            if b.get("format") != "lumina-settings" or not isinstance(b.get("settings"), dict):
                return self._send(400, {"ok": False, "error": "Expected a LuminaOS settings export"})
            raw = b["settings"]
            clean = {}
            for key, value in raw.items():
                if key not in DEFAULTS:
                    continue
                default = DEFAULTS[key]
                if key in ("pinned", "startPinned"):
                    if isinstance(value, list) and all(isinstance(x, str) and len(x) <= 128 for x in value):
                        clean[key] = value[:64]
                elif key == "notificationRules":
                    if isinstance(value, dict) and all(
                            isinstance(k, str) and len(k) <= 128 and v in ("normal", "silent", "off")
                            for k, v in value.items()):
                        clean[key] = value
                elif key == "theme":
                    if value in ("dark", "light"):
                        clean[key] = value
                elif key == "language":
                    if value in ("en", "ur"):
                        clean[key] = value
                elif key == "motionLevel":
                    if value in ("full", "subtle", "off"):
                        clean[key] = value
                elif key == "performancePreset":
                    if value in ("custom", "balanced", "low-power"):
                        clean[key] = value
                elif key == "wallpaper":
                    if isinstance(value, str) and len(value) <= 256 and os.path.isfile(wallpaper_file(value)):
                        clean[key] = value
                elif isinstance(default, bool):
                    if isinstance(value, bool):
                        clean[key] = value
                elif isinstance(default, int):
                    if isinstance(value, int) and not isinstance(value, bool):
                        clean[key] = value
                elif isinstance(default, float):
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        clean[key] = float(value)
                elif isinstance(default, str):
                    if isinstance(value, str) and len(value) <= 256:
                        clean[key] = value
                elif isinstance(default, dict):
                    if isinstance(value, dict):
                        clean[key] = value
            if not clean:
                return self._send(400, {"ok": False, "error": "No valid settings found"})
            try:
                s = set_settings(clean)
            except ValueError as e:
                return self._send(400, {"ok": False, "error": str(e)})
            return self._send(200, {"ok": True, "settings": s, "applied": sorted(clean)})
        if p == "/api/drafts":
            action = b.get("action", "save")
            with _drafts_lock:
                items = read_json(DRAFTS_FILE, [])
                if not isinstance(items, list):
                    items = []
                items = [d for d in items if isinstance(d, dict)]
                if action == "save":
                    did = str(b.get("id") or b.get("path") or "untitled")[:512] or "untitled"
                    text = b.get("text", "")
                    if not isinstance(text, str):
                        return self._send(400, {"ok": False, "error": "Draft text must be a string"})
                    if len(text.encode("utf-8")) > DRAFT_MAX_BYTES:
                        return self._send(400, {"ok": False, "error": "Draft is too large to save"})
                    items = [d for d in items if d.get("id") != did]
                    if text.strip():
                        items.insert(0, {"id": did, "path": str(b.get("path") or "")[:1024],
                                         "text": text, "updated": time.time()})
                    items = items[:DRAFT_MAX]
                    write_json(DRAFTS_FILE, items)
                    return self._send(200, {"ok": True, "id": did, "count": len(items)})
                if action == "delete":
                    did = str(b.get("id") or "")
                    items = [d for d in items if d.get("id") != did]
                    write_json(DRAFTS_FILE, items)
                    return self._send(200, {"ok": True, "count": len(items)})
                if action == "clear":
                    write_json(DRAFTS_FILE, [])
                    return self._send(200, {"ok": True, "count": 0})
                return self._send(400, {"ok": False, "error": "Unknown draft action"})
        if p == "/api/diagnostics/export":
            try:
                return self._send(200, diagnostics_export())
            except Exception as e:
                return self._send(500, {"ok": False, "error": str(e) or type(e).__name__})
        if p == "/api/window":
            xid = int(b.get("xid", 0))
            action = b.get("action")
            if action == "close":
                for k in [k for k in _WINTHUMB_CACHE if k[0] == str(xid)]:
                    _WINTHUMB_CACHE.pop(k, None)
            ok = bool(S.window_action(xid, action)) if S else False
            if ok:
                return self._send(200, {"ok": True})
            if not S:
                return self._send(503, {"ok": False, "error": "The desktop shell is not running."})
            return self._send(404, {"ok": False, "error": "Window not found"})
        if p == "/api/workspace":
            S.set_workspace(int(b.get("n", 0)))
            return self._send(200, {"ok": True})
        if p == "/api/ui":
            HUB.emit("ui", b)
            return self._send(200, {"ok": True})
        if p == "/api/proc/kill":
            try:
                pr = psutil.Process(int(b["pid"]))
                pr.terminate() if not b.get("force") else pr.kill()
                return self._send(200, {"ok": True})
            except Exception as e:
                return self._send(exception_status(e), {"ok": False, "error": str(e) or type(e).__name__})
        if p == "/api/proc/efficiency":
            try:
                pr = psutil.Process(int(b["pid"]))
                pr.nice(19 if b.get("on", True) else 0)
                return self._send(200, {"ok": True})
            except Exception as e:
                return self._send(exception_status(e), {"ok": False, "error": str(e) or type(e).__name__})
        if p == "/api/startup":
            ok = autostart_set(b["id"], bool(b["enabled"]))
            return self._send(200 if ok else 404, {"ok": ok,
                                                   "error": "" if ok else "Startup app not found or could not be changed"})
        if p == "/api/service":
            action = str(b.get("action", "")).strip()
            name = str(b.get("name", "")).strip()
            if action not in ("start", "stop", "restart", "reload", "enable", "disable", "status"):
                return self._send(400, {"ok": False, "error": "Invalid service action"})
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9@_.:-]{0,127}", name):
                return self._send(400, {"ok": False, "error": "Invalid service name"})
            rc, out = sh_rc(["systemctl", action, name], 30)
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Service action failed")})
        if p == "/api/fs/open":
            r = open_path(b.get("path"))
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/fs/write":
            path = safe_path(b["path"])
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(b.get("text", ""))
            add_recent(path)
            return self._send(200, {"ok": True, "path": path})
        if p == "/api/fs/mkdir":
            base = safe_path(b["path"])
            name = safe_name(b.get("name") or "", "New folder")
            target = os.path.join(base, name)
            i = 2
            while os.path.exists(target):
                target = os.path.join(base, "%s (%d)" % (name, i)); i += 1
            os.makedirs(target)
            return self._send(200, {"ok": True, "path": target})
        if p == "/api/fs/newfile":
            base = safe_path(b["path"])
            name = safe_name(b.get("name") or "", "New text document.txt")
            target = os.path.join(base, name)
            stem, ext = os.path.splitext(name)
            i = 2
            while os.path.exists(target):
                target = os.path.join(base, "%s (%d)%s" % (stem, i, ext)); i += 1
            open(target, "w").close()
            return self._send(200, {"ok": True, "path": target})
        if p == "/api/fs/rename":
            src = safe_path(b["path"])
            dst = os.path.join(os.path.dirname(src), safe_name(b.get("name") or ""))
            if os.path.exists(dst):
                return self._send(409, {"ok": False, "error": "A file with that name already exists."})
            os.rename(src, dst)
            return self._send(200, {"ok": True, "path": dst})
        if p == "/api/fs/trash":
            ok = trash([safe_path(x) for x in b["paths"]])
            return self._send(200 if ok else 500, {"ok": ok,
                                                   "error": "" if ok else "Could not move the items to the Trash"})
        if p == "/api/fs/delete":
            for x in b["paths"]:
                x = safe_path(x)
                shutil.rmtree(x) if os.path.isdir(x) and not os.path.islink(x) else os.remove(x)
            return self._send(200, {"ok": True})
        if p == "/api/fs/emptytrash":
            ok = empty_trash()
            return self._send(200 if ok else 500, {"ok": ok,
                                                   "error": "" if ok else "The Trash could not be emptied"})
        if p == "/api/fs/restore":
            try:
                ok = trash_restore(b["path"])
                return self._send(200 if ok else 404, {"ok": ok,
                                                       "error": "" if ok else "Item not found in the Trash"})
            except Exception as e:
                return self._send(exception_status(e), {"ok": False, "error": str(e) or type(e).__name__})
        if p == "/api/fs/copy":
            try:
                return self._send(200, {"ok": True, "paths": copy_paths(b["paths"], b["dest"], b.get("move"), b.get("conflict", "rename"))})
            except Exception as e:
                return self._send(exception_status(e), {"ok": False, "error": str(e) or type(e).__name__})
        if p == "/api/fs/archive/extract":
            try:
                return self._send(200, {"ok": archive_extract(b["path"], b.get("dest", os.path.dirname(safe_path(b["path"]))))})
            except Exception as e:
                return self._send(exception_status(e), {"ok": False, "error": str(e) or type(e).__name__})
        if p == "/api/fs/archive/create":
            try:
                target = archive_create(b["paths"], b.get("dest"), b.get("name", "Archive.zip"))
                return self._send(200, {"ok": True, "path": target})
            except Exception as e:
                return self._send(exception_status(e), {"ok": False, "error": str(e) or type(e).__name__})
        if p == "/api/fs/permissions":
            try:
                if "mode" in b:
                    return self._send(200, {"ok": True, "info": set_file_permissions(b["path"], b["mode"])})
                return self._send(200, {"ok": True, "info": file_permissions(b["path"])})
            except Exception as e:
                return self._send(exception_status(e), {"ok": False, "error": str(e) or type(e).__name__})
        if p == "/api/fs/mount":
            r = mount_dev(b["dev"])
            return self._send(200 if r.get("ok") else 500, r)
        if p == "/api/audio":
            r = audio_set(b.get("volume"), b.get("muted"))
            return self._send(200 if r.get("ok") else 503, r)
        if p == "/api/audio/output/set":
            sink = str(b.get("device", "")).strip()
            if sink and any(s["name"] == sink for s in audio_outputs()):
                rc, out = sh_rc(priv_prefix() + ["audio-sink", sink], 20)
                if rc != 0:
                    rc, out = sh_rc(["pactl", "set-default-sink", sink], 10)
                ok = rc == 0
                return self._send(200 if ok else 500, {"ok": ok, "msg": out, "outputs": audio_outputs(),
                                                       "error": "" if ok else (out or "Could not switch output device")})
            return self._send(400, {"ok": False, "error": "Unknown output device", "outputs": audio_outputs()})
        if p == "/api/bt":
            if b.get("action"):
                r = bt_action(b.get("action"), b.get("address", ""))
            else:
                r = bt_set(bool(b.get("enabled")))
            if r.get("ok"):
                return self._send(200, r)
            return self._send(503 if r.get("available") is False else 400, r)
        if p == "/api/net":
            want = None
            out = ""
            if "enabled" in b:
                want = bool(b["enabled"])
                _rc, out = sh_rc(["nmcli", "networking", "on" if want else "off"], 15)
            if "airplane" in b:
                # Airplane mode stops all communication: networking and the
                # Bluetooth radio. Turning it off restores both.
                on = bool(b["airplane"])
                want = not on
                _rc, out = sh_rc(["nmcli", "networking", "on" if want else "off"], 15)
                if shutil.which("rfkill"):
                    sh_rc(["rfkill", "block" if on else "unblock", "bluetooth"], 10)
                elif shutil.which("bluetoothctl"):
                    sh_rc(["bluetoothctl", "power", "off" if on else "on"], 10)
                _bt_cache_clear()
            if b.get("connect"):
                args = ["nmcli", "dev", "wifi", "connect", b["connect"]]
                if b.get("password"):
                    args += ["password", b["password"]]
                rc, out = sh_rc(args, 40)
                ok = rc == 0
                return self._send(200 if ok else 400, {"ok": ok, "msg": out,
                                                       "error": "" if ok else (out or "Could not connect to the network")})
            globals().get("_NET_CACHE", {}).update(t=0.0, data=None)
            r = net_get()
            if want is not None:
                r["ok"] = bool(r.get("available")) and (bool(r.get("enabled")) == want)
                r["error"] = "" if r["ok"] else (
                    out or ("NetworkManager (nmcli) is not installed" if not r.get("available")
                            else "Could not change the network state"))
            HUB.emit("net", r)
            return self._send(200 if r.get("ok", True) else 400, r)
        if p == "/api/display":
            r = display_set(b["output"], b["mode"])
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/power":
            a = b.get("action")
            if a == "lock":
                ok, mech = real_session_lock()
                return self._send(200 if ok else 503, {
                    "ok": ok, "mechanism": mech,
                    "error": "" if ok else "No trusted session locker is available (install light-locker)."})
            elif a == "shutdown":
                try:
                    spawn(["systemctl", "poweroff"])
                except Exception as e:
                    return self._send(503, {"ok": False, "error": "Could not shut down: %s" % e})
            elif a == "reboot":
                try:
                    spawn(["systemctl", "reboot"])
                except Exception as e:
                    return self._send(503, {"ok": False, "error": "Could not restart: %s" % e})
            elif a == "suspend":
                ok, mech = real_session_lock()
                if not ok:
                    return self._send(503, {"ok": False, "error": "Cannot lock the session before suspending (no trusted locker)."})
                def _suspend():
                    try:
                        spawn(["systemctl", "suspend"])
                    except Exception as e:
                        _power_failed("suspend", e)
                threading.Timer(1.0, _suspend).start()
            elif a == "hibernate":
                ok, reason = hibernate_capability()
                if not ok:
                    return self._send(503, {"ok": False, "error": reason})
                ok, mech = real_session_lock()
                if not ok:
                    return self._send(503, {"ok": False, "error": "Cannot lock the session before hibernating (no trusted locker)."})
                def _hibernate():
                    try:
                        spawn(["systemctl", "hibernate"])
                    except Exception as e:
                        _power_failed("hibernate", e)
                threading.Timer(1.0, _hibernate).start()
            elif a == "logout":
                sid = os.environ.get("XDG_SESSION_ID", "").strip()
                if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", sid):
                    spawn(["loginctl", "terminate-session", sid])
                else:
                    spawn(["pkill", "-u", str(os.getuid()), "lumina-session"])
            return self._send(200, {"ok": True})
        if p == "/api/password":
            user = pwd.getpwuid(os.getuid()).pw_name
            if not pam_auth(user, b.get("old", "")):
                return self._send(400, {"ok": False, "error": "Current password is wrong."})
            new = str(b.get("new", ""))
            if not _valid_password(new):
                return self._send(400, {"ok": False, "error": "Enter a valid new password."})
            rc, out = sh_rc(priv_prefix() + ["user-passwd", user], 30, inp=new + "\n")
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok,
                                                   "error": "" if ok else (out or "Could not change the password")})
        if p == "/api/notify":
            return self._send(200, notify(b.get("title", ""), b.get("body", ""), b.get("icon", ""), b.get("app", "LuminaOS")))
        if p == "/api/clipboard/copy":
            r = clipboard_copy(b.get("index", 0))
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/clipboard/clear":
            ok = clipboard_clear(b.get("index"), b.get("all", False))
            return self._send(200 if ok else 400, {"ok": ok,
                                                   "error": "" if ok else "Could not clear the clipboard history"})
        if p == "/api/notifications/action":
            HUB.emit("notification-action", b)
            cmd = b.get("cmd")
            try:
                argv = shlex.split(cmd) if isinstance(cmd, str) else []
            except ValueError:
                argv = []
            spawn_error = ""
            if argv and argv[0] in ("lumina-app", "lumina-ctl", "/usr/bin/lumina-app", "/usr/bin/lumina-ctl"):
                if all(re.fullmatch(r"[A-Za-z0-9_./:@?=&%+-]{1,512}", a) for a in argv[1:]):
                    try:
                        spawn(argv)
                    except Exception as e:
                        spawn_error = str(e)[:200] or type(e).__name__
                        log_error("notification action could not start: %s" % " ".join(argv[:3]), e)
            if spawn_error:
                return self._send(500, {"ok": False, "error": "Could not start the notification action: %s" % spawn_error})
            return self._send(200, {"ok": True})
        if p == "/api/notifications/snooze":
            minutes = max(1, min(1440, int(b.get("minutes", 15))))
            set_settings({"focusUntil": time.time() + minutes * 60})
            return self._send(200, {"ok": True, "until": get_settings().get("focusUntil")})
        if p == "/api/notifications/clear":
            global _notifs
            persist_error = ""
            with _notif_lock:
                if not isinstance(_notifs, list):
                    _notifs = []
                if b.get("id"):
                    _notifs[:] = [n for n in _notifs if isinstance(n, dict) and n.get("id") != b["id"]]
                else:
                    _notifs.clear()
                try:
                    write_json(NOTIF_FILE, _notifs)
                except Exception as e:
                    persist_error = str(e)[:200] or type(e).__name__
                    log_error("notifications could not be saved after clear", e)
            HUB.emit("notifications-changed", None)
            if persist_error:
                return self._send(500, {"ok": False, "persisted": False,
                                        "error": "Notifications were cleared for this session but could not be saved: %s" % persist_error})
            return self._send(200, {"ok": True, "persisted": True})
        if p == "/api/snip":
            if not S:
                return self._send(503, {"ok": False, "error": "The desktop shell is not running."})
            try:
                return self._send(200, S.snip(b.get("mode", "full"), float(b.get("delay", 0))))
            except Exception as e:
                return self._send(500, {"ok": False, "error": "Could not start the screenshot: %s" % e})
        if p == "/api/wallpaper/upload":
            src = safe_path(str(b.get("path") or ""))
            if not os.path.isfile(src):
                return self._send(400, {"ok": False, "error": "That picture is no longer there"})
            if not (mimetypes.guess_type(src)[0] or "").startswith("image/"):
                return self._send(400, {"ok": False, "error": "Only images can be set as the wallpaper"})
            d = os.path.join(HOME, ".local/share/lumina/wallpapers")
            try:
                os.makedirs(d, exist_ok=True)
                # keep the name stable so a re-set picture replaces the old copy,
                # but strip anything that could escape the wallpaper directory
                name = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(src)).strip("-") or "wallpaper"
                shutil.copyfile(src, os.path.join(d, name))
            except Exception as e:
                return self._send(500, {"ok": False, "error": "Could not copy that picture: %s" % e})
            set_settings({"wallpaper": "user:" + name})
            return self._send(200, {"ok": True, "wallpaper": "user:" + name})
        if p == "/api/store/install":
            return self._send(200, store_install(b.get("ids", []), b.get("remove", False), b.get("file"), b.get("pkgs")))
        if p == "/api/update/check":
            return self._send(200, updates_check())
        if p == "/api/update/install":
            return self._send(200, updates_install())
        if p == "/api/snapshots":
            action = b.get("action", "")
            name = str(b.get("name", "")).strip()
            if name and (name.startswith(".") or not SNAPSHOT_NAME_RE.fullmatch(name)):
                return self._send(400, {"ok": False, "error": "Invalid snapshot name"})
            if action == "create":
                cmd = priv_prefix() + ["snapshot-create"] + ([name] if name else [])
            elif action == "delete":
                if not name:
                    return self._send(400, {"ok": False, "error": "Snapshot name is required"})
                cmd = priv_prefix() + ["snapshot-delete", name]
            else:
                return self._send(400, {"ok": False, "error": "Unknown snapshot action"})
            rc, out = sh_rc(cmd, 120)
            ok = rc == 0
            return self._send(200 if ok else 500,
                              {"ok": ok, "msg": out, "snapshots": snapshots_info(),
                               "error": "" if ok else (out or "Snapshot action failed")})
        if p == "/api/timezone":
            zone = str(b.get("zone", "")).strip()
            if not re.fullmatch(r"[A-Za-z0-9_+\-/]{1,64}", zone) or ".." in zone:
                return self._send(400, {"ok": False, "error": "Invalid timezone"})
            rc, out = sh_rc(["timedatectl", "set-timezone", zone], 30)
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Could not set the time zone")})
        if p == "/api/hostname":
            name = str(b.get("name", "")).strip()
            if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", name):
                return self._send(400, {"ok": False, "error": "Use letters, digits and hyphens (1-63 characters)"})
            rc, out = sh_rc(["hostnamectl", "set-hostname", name], 30)
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Could not change the device name")})
        if p == "/api/terminal":
            mode = b.get("mode", "standard")
            if mode not in ("standard", "kali"):
                return self._send(400, {"ok": False, "error": "Unknown terminal mode"})
            cwd = b.get("cwd") or b.get("path")
            if cwd:
                cwd = safe_path(str(cwd))
                if not os.path.isdir(cwd):
                    return self._send(400, {"ok": False, "error": "Folder not found"})
            r = launch_terminal(mode, cwd)
            return self._send(200 if r.get("ok") else 503, r)
        if p == "/api/terminal/kali":
            r = launch_terminal("kali")
            return self._send(200 if r.get("ok") else 503, r)
        if p == "/api/compat/setup":
            what = b.get("what")
            sudo_cmd = priv_prefix("/usr/libexec/lumina/lumina-pkg")
            _setup_labels = {
                "Wine configuration": "compat.setup.winecfg",
                "Winetricks": "compat.setup.winetricks",
                "Wine installation": "compat.setup.wine_install",
                "Flatpak setup": "compat.setup.flatpak_setup",
                "AppImage setup": "compat.setup.appimage_setup",
                "Snap setup": "compat.setup.snap_setup",
                "Kali repository setup": "compat.setup.kali_setup",
                "Kali tools installation": "compat.setup.kali_top10",
                "Terminal repair": "compat.setup.terminal_fix",
                "Printer setup": "compat.setup.printer_setup",
                "Bluetooth setup": "compat.setup.bt_setup",
            }

            def _start(argv, label):
                if label in _setup_labels:
                    label = _t(_setup_labels[label], label)
                try:
                    proc = spawn(argv)
                except Exception as e:
                    return {"ok": False, "error": _t("compat.setup.start_failed", "Could not start {label}: {error}",
                                                      label=label, error=e)}

                def _watch():
                    rc = proc.wait()
                    if rc != 0:
                        notify(_t("notif.backend.setup.failed.title", "{label} did not finish", label=label),
                               _t("notif.backend.setup.failed.body",
                                  "The command exited with code {code}. Administrator permission may have been cancelled.",
                                  code=rc),
                               "lumina-about", "LuminaOS")
                threading.Thread(target=_watch, daemon=True).start()
                return {"ok": True, "started": True,
                        "message": _t("compat.setup.started",
                                      "{label} started. Enter your administrator password if prompted; you will be notified when it finishes.",
                                      label=label)}

            def _started(argv, label):
                r = _start(argv, label)
                return self._send(200 if r.get("ok") else 503, r)

            if what == "wine":
                def _wine_boot():
                    rc = 1
                    try:
                        rc = subprocess.run(["env", "WINEDEBUG=-all", "wineboot", "-u"],
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120).returncode
                    except Exception:
                        rc = 1
                    if rc == 0:
                        time.sleep(2)
                        notify(_t("notif.backend.wine.ready.title", "Windows programs ready"),
                               _t("notif.backend.wine.ready.body", "Double-click any .exe or .msi file to run it."),
                               "lumina-windows", "Windows programs")
                    else:
                        notify(_t("notif.backend.wine.failed.title", "Wine setup did not finish"),
                               _t("notif.backend.wine.failed.body", "Wine prefix initialisation failed. Check that Wine is installed."),
                               "lumina-windows", "Windows programs")
                threading.Thread(target=_wine_boot, daemon=True).start()
                return self._send(200, {"ok": True, "started": True,
                                        "message": _t("compat.setup.wine_started",
                                                      "Wine prefix initialisation started. You will be notified when it is ready.")})
            if what == "winecfg":
                return _started(["winecfg"], "Wine configuration")
            if what == "winetricks":
                return _started(["winetricks"], "Winetricks")
            if what == "wine-install":
                return _started(sudo_cmd + ["wine-setup"], "Wine installation")
            if what == "flatpak-setup":
                return _started(sudo_cmd + ["flatpak-setup"], "Flatpak setup")
            if what == "appimage-setup":
                return _started(sudo_cmd + ["appimage-setup"], "AppImage setup")
            if what == "snap-setup":
                return _started(sudo_cmd + ["snap-setup"], "Snap setup")
            if what == "kali-setup":
                return _started(sudo_cmd + ["kali-setup"], "Kali repository setup")
            if what == "kali-top10":
                return _started(sudo_cmd + ["kali-install", "nmap", "wireshark", "john", "aircrack-ng", "sqlmap", "hydra"], "Kali tools installation")
            if what == "terminal-fix":
                return _started(sudo_cmd + ["terminal-fix"], "Terminal repair")
            if what == "android":
                def _android_setup():
                    rc = 1
                    log = "/tmp/lumina-android-setup.log"
                    try:
                        with open(log, "w") as lf:
                            p = subprocess.Popen(sudo_cmd + ["android-setup"], stdout=lf,
                                                 stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
                            rc = p.wait()
                    except Exception as e:
                        try:
                            with open(log, "a") as lf:
                                lf.write(str(e) + "\n")
                        except Exception:
                            pass
                    if rc == 0:
                        notify(_t("notif.backend.android.ready.title", "Android support ready"),
                               _t("notif.backend.android.ready.body", "Open Android apps from the Start menu."),
                               "lumina-about", "Android")
                    else:
                        lines = tail_text(log).strip().splitlines()
                        notify(_t("notif.backend.android.setup.title", "Android setup"),
                               lines[-1] if lines else _t("notif.backend.android.setup.body", "Android setup did not finish."),
                               "lumina-about", "Android")
                threading.Thread(target=_android_setup, daemon=True).start()
                return self._send(200, {"ok": True, "started": True,
                                        "message": _t("compat.setup.android_started",
                                                      "Android setup started. Enter your administrator password if prompted; you will be notified when it finishes.")})
            if what == "printer-setup":
                return _started(sudo_cmd + ["printer-setup"], "Printer setup")
            if what == "bt-setup":
                return _started(sudo_cmd + ["bt-setup"], "Bluetooth setup")
            if what == "darling":
                return self._send(400, {"ok": False,
                                        "error": "Darling is not bundled with LuminaOS; no macOS runtime is installed. Use native alternatives or inspect DMG archives."})
            return self._send(400, {"ok": False, "error": "Unknown compatibility setup action."})
        # ---------------------------------------------------------------- power profiles (5.1)
        if p == "/api/power/profile":
            prof = b.get("profile", "balanced")
            target = {"powersaver": "low-power", "performance": "custom"}.get(prof, prof)
            if target not in ("custom", "balanced", "low-power"):
                return self._send(400, {"ok": False, "error": "unknown profile"})
            patch = {"performancePreset": target}
            if prof == "performance":
                patch.update({"reduceMotion": False, "motionLevel": "full", "transparency": True,
                              "dockMagnify": True, "perfShadows": True})
            set_settings(patch)
            gov = {"powersaver": "powersave", "low-power": "powersave",
                   "performance": "performance", "balanced": "schedutil"}.get(prof)
            if gov:
                _set_cpu_governor(gov)
                cur = _cpu_governor_current()
                gov_ok = bool(cur) and cur == _cpu_governor(gov)
                gov_eff = cur or gov
                gov_mech = "cpufreq" if cur else ""
            else:
                # Custom keeps the current CPU governor; only the preset label
                # and visual effects are saved.
                gov_ok, gov_eff, gov_mech = False, _cpu_governor_current(), ""
            HUB.emit("power-profile", {"profile": prof})
            return self._send(200, {"ok": True, "profile": prof, "governor": gov_eff,
                                    "governorApplied": gov_ok, "governorMechanism": gov_mech})
        # ---------------------------------------------------------------- display brightness (5.3)
        if p == "/api/display/brightness":
            try:
                level = max(0, min(100, int(b.get("level", 100))))
            except (TypeError, ValueError):
                return self._send(400, {"ok": False, "error": "level must be a number from 0 to 100"})
            cur = get_settings()
            night = cur.get("nightLight")
            if "nightLight" in b:
                night = bool(b.get("nightLight"))
            res = apply_brightness({"brightness": level, "nightLight": night})
            if res.get("ok") and "nightLight" in b and res.get("gammaApplied") is False:
                # Brightness may have changed, but the requested night-light
                # state did not reach the display: do not save it as applied.
                res = dict(res, ok=False,
                           error="This display does not support colour temperature control (xrandr gamma).")
            if res.get("ok"):
                patch = {"brightness": level}
                if "nightLight" in b:
                    patch["nightLight"] = night
                set_settings(patch)
                HUB.emit("brightness", {"level": res.get("effective", level), "mechanism": res.get("mechanism")})
                res["level"] = res.get("effective", level)
                return self._send(200, res)
            return self._send(400, res)
        # ---------------------------------------------------------------- sound input devices (5.2)
        if p == "/api/audio/input/set":
            name = str(b.get("device", "")).strip()
            if not re.fullmatch(r"[A-Za-z0-9_.:@+-]{1,256}", name):
                return self._send(400, {"ok": False, "error": "Invalid input device"})
            try:
                rc, out = sh_rc(["pactl", "set-default-source", name], 10)
            except Exception as e:
                return self._send(500, {"ok": False, "error": str(e) or type(e).__name__})
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": "" if ok else out,
                                                   "error": "" if ok else (out or "Could not set the input device")})
        # ---------------------------------------------------------------- firewall (5.4)
        if p == "/api/firewall/toggle":
            raw_on = b.get("on", True)
            on = raw_on if isinstance(raw_on, bool) else str(raw_on).strip().lower() in ("1", "true", "yes", "on")
            if not find_bin("ufw"):
                return self._send(400, {
                    "ok": False, "enabled": False, "effective": False, "requested": on,
                    "msg": "", "error": "ufw is not installed"})
            rc, out = sh_rc(priv_prefix() + ["firewall-enable" if on else "firewall-disable"], 45)
            actual = ufw_enabled()
            ok = (rc == 0 and actual == on)
            return self._send(200 if ok else 400, {
                "ok": ok, "enabled": actual, "effective": actual, "requested": on,
                "msg": out.strip(), "error": "" if ok else (out.strip() or "Could not change firewall state")})
        # ---------------------------------------------------------------- backup / restore (Activity Centre jobs)
        if p == "/api/backup/create":
            scopes = b.get("scopes")
            if scopes is not None and not isinstance(scopes, list):
                return self._send(400, {"ok": False, "error": "scopes must be a list of strings"})
            scopes = list(scopes) if scopes is not None else ["settings"]
            for sc in scopes:
                if sc not in _backup.SCOPES:
                    return self._send(400, {"ok": False, "error": "Unknown backup scope: %s" % sc})
            dest = b.get("dest")
            if dest is not None and not isinstance(dest, str):
                return self._send(400, {"ok": False, "error": "dest must be a path string"})
            op = OPS.start("maintenance", "backup", "Creating personal backup",
                           params={"dest": dest, "scopes": scopes},
                           can_cancel=True,
                           cancel_reason="Writes to a temporary file; cancelling leaves no partial backup")
            return self._send(202, {"ok": True, "started": True, "opId": op["id"], "operation": op})
        if p == "/api/backup/restore":
            src = str(b.get("src") or "").strip()
            if not src:
                return self._send(400, {"ok": False, "error": "Choose a backup file to restore"})
            if not os.path.isfile(safe_path(src)):
                return self._send(400, {"ok": False, "error": "Backup file was not found"})
            op = OPS.start("maintenance", "restore", "Restoring personal backup",
                           params={"src": src},
                           can_cancel=True,
                           cancel_reason="Cancellable while preparing files; apply phase uses a rollback journal")
            return self._send(202, {"ok": True, "started": True, "opId": op["id"], "operation": op})
        if p == "/api/backup/verify":
            src = str(b.get("src") or "").strip()
            v = _backup.verify_backup(safe_path(src) if src else "")
            return self._send(200 if v.get("ok") else 400, v)
        if p == "/api/update/recover":
            need, journal = update_recovery_needed()
            journal = journal or {}
            rc, out = sh_rc(priv_prefix() + ["recover"], 300)
            state = "recovered" if rc == 0 else "failed"
            detail = (out.strip().splitlines()[-1] if out.strip() else "")[:300]
            update_history_add(state, "recover", detail or ("Package recovery finished" if rc == 0 else "Recovery failed"))
            update_journal_write({"id": journal.get("id", ""), "state": state,
                                  "started": journal.get("started", 0), "finished": time.time(),
                                  "kind": "update", "detail": detail})
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (detail or "Package recovery failed"),
                                                   "journal": update_journal_read()})
        # ---------------------------------------------------------------- auto-updates (5.6)
        if p == "/api/update/auto":
            enable = bool(b.get("enable", True))
            rc, out = sh_rc(priv_prefix() + ["auto-updates-enable" if enable else "auto-updates-disable"], 60)
            timer = auto_update_timer_state()
            actual = timer == "enabled"
            ok = (rc == 0 and actual == enable)
            if ok:
                # An explicit choice in Update Centre wins over Data Saver's
                # pause: turning Data Saver off later must not undo it.
                try:
                    set_settings({"dsPausedAutoUpdates": False})
                except Exception as e:
                    log_error("could not clear Data Saver auto-update flag", e)
            return self._send(200 if ok else 400, {
                "ok": ok, "enabled": actual, "effective": actual, "requested": enable,
                "msg": out.strip(), "error": "" if ok else (out.strip() or "Could not change automatic updates")})
        # ---------------------------------------------------------------- user accounts (5.7)
        if p == "/api/users/add":
            name = str(b.get("name", "")).strip()
            full = str(b.get("fullname", "")).strip()
            password = str(b.get("password", ""))
            if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", name):
                return self._send(400, {"ok": False, "error": "Use lowercase letters, digits, _ or - (max 32)."})
            if name in ("root", "lumina"):
                return self._send(400, {"ok": False, "error": "That account name is reserved."})
            if not _valid_password(password):
                return self._send(400, {"ok": False, "error": "A password is required."})
            rc, out = sh_rc(priv_prefix() + ["user-add", name, full], 60, inp=password + "\n")
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Could not create the account")})
        if p == "/api/users/remove":
            name = str(b.get("name", "")).strip()
            if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", name):
                return self._send(400, {"ok": False, "error": "Invalid username."})
            if name == session_user() or name == "lumina":
                return self._send(400, {"ok": False, "error": "You cannot remove the signed-in account."})
            rc, out = sh_rc(priv_prefix() + ["user-remove", name], 60)
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Could not remove the account")})
        if p == "/api/users/password":
            name = str(b.get("name", "")).strip()
            password = str(b.get("password", ""))
            if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", name) or not _valid_password(password):
                return self._send(400, {"ok": False, "error": "Enter a valid username and password."})
            if name == "root":
                return self._send(400, {"ok": False, "error": "The root account cannot be changed here."})
            try:
                uid = pwd.getpwnam(name).pw_uid
            except KeyError:
                return self._send(404, {"ok": False, "error": "User not found."})
            if uid < 1000:
                return self._send(400, {"ok": False, "error": "System accounts cannot be changed here."})
            rc, out = sh_rc(priv_prefix() + ["user-passwd", name], 30, inp=password + "\n")
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Could not change the password")})
        # ---------------------------------------------------------------- printers (5.8)
        if p == "/api/printers/add":
            uri = str(b.get("uri", "")).strip()
            name = str(b.get("name", "")).strip()
            rc, out = sh_rc(priv_prefix() + ["printer-add", name, uri], 60)
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Could not add the printer")})
        if p == "/api/printers/default":
            name = str(b.get("name", "")).strip()
            rc, out = sh_rc(priv_prefix() + ["printer-default", name], 30)
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Could not set the default printer")})
        if p == "/api/printers/remove":
            name = str(b.get("name", "")).strip()
            rc, out = sh_rc(priv_prefix() + ["printer-remove", name], 30)
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "msg": out,
                                                   "error": "" if ok else (out or "Could not remove the printer")})
        if p == "/api/printers/discover":
            rc, out = sh_rc(priv_prefix() + ["printer-uri", str(b.get("uri", "")).strip()], 30)
            found, capturing = [], False
            for line in out.splitlines():
                if "== Now" in line:
                    capturing = True
                elif "== Done" in line:
                    capturing = False
                elif capturing and line.strip():
                    parts = line.strip().split(None, 1)
                    if len(parts) == 2:
                        found.append({"uri": parts[1], "kind": parts[0]})
            ok = rc == 0
            return self._send(200 if ok else 500, {"ok": ok, "found": found, "msg": out if not ok else "",
                                                   "error": "" if ok else (out or "Could not discover printers")})
        # ---------------------------------------------------------------- AI POST routes (in-process)
        if p == "/api/ai/chat":
            code, out = _ai.chat(b)
            return self._send(code, out)
        if p == "/api/ai/execute":
            code, out = _ai.execute(b, stats_fn=stats, security_status_fn=security_status)
            return self._send(code, out)
        if p == "/api/ai/config":
            code, out = _ai.set_config(b)
            return self._send(code, out)
        # ---------------------------------------------------------------- Operation Manager controls
        if p == "/api/settings/restore":
            try:
                rev = int(b.get("rev"))
            except (TypeError, ValueError):
                return self._send(400, {"ok": False, "error": "A numeric revision is required"})
            restored = _restore_revision(rev)
            if restored is None:
                return self._send(404, {"ok": False, "error": "Revision not found"})
            return self._send(200, {"ok": True, "settings": restored, "restoredFrom": rev})
        if p == "/api/rescue/interface":
            patch = _rescue.interface_recovery(CONF_DIR)
            s = set_settings(patch)
            return self._send(200, {"ok": True, "revision": s.get("revision"), "applied": sorted(patch),
                                    "message": "Interface reset to safe defaults. Restore the previous settings revision if needed."})
        if p == "/api/rescue/session":
            if str(b.get("action") or "") == "clear":
                rep = _rescue.clear_minimal_session(HOME, CONF_DIR, CACHE)
            else:
                rep = _rescue.session_recovery(HOME, CONF_DIR, CACHE)
            return self._send(200 if rep.get("ok") else 500, rep)
        if p == "/api/rescue/os":
            act = str(b.get("action") or "")
            if act == "repair-packages":
                rc, out = sh_rc(priv_prefix() + ["recover"], 300)
                return self._send(200 if rc == 0 else 500, {"ok": rc == 0, "msg": out.strip(),
                                                            "error": "" if rc == 0 else "Package repair failed; check the details."})
            if act == "kernels":
                return self._send(200, {"ok": True, **_rescue.installed_kernels()})
            if act == "snapshot-info":
                info = snapshots_info()
                info["ok"] = True
                info["note"] = ("System snapshots protect OS files, NOT personal Documents/Pictures. "
                                "Restoring a snapshot requires administrator authentication and is not "
                                "automated in 1.1; use btrfs tooling or Lumina Rescue CLI.")
                return self._send(200, info)
            return self._send(400, {"ok": False, "error": "Unknown OS recovery action"})
        if p == "/api/rescue/reinstall":
            phrase = str(b.get("confirm") or "")
            if phrase != _rescue.REINSTALL_CONFIRM:
                return self._send(400, {"ok": False, "error": "Exact confirmation phrase is required before launching the installer; nothing was started."})
            spawn(["lumina-install"])
            return self._send(200, {"ok": True, "launched": True,
                                    "message": "Installer launched. Verify your backup before making any destructive choice."})
        if p == "/api/compat/profiles":
            r = _catalog.add_compat_profile(b, CONF_DIR)
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/hardware/certification":
            r = _catalog.add_hw_record(b, CONF_DIR)
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/spaces/activate":
            r = _spaces.plan_activate(str(b.get("id") or ""), CONF_DIR)
            if not r.get("ok"):
                return self._send(400, r)
            prev = _spaces.desktop_snapshot(get_settings(), _spaces.get_state(CONF_DIR)["active"])
            try:
                r["settings"] = set_settings(r["settingsPatch"])
            except ValueError as e:
                return self._send(400, {"ok": False, "error": str(e) or "Could not apply this Space"})
            r = _spaces.commit_activate(r, CONF_DIR, previous=prev)
            if r.get("ok"):
                r["settings"] = get_settings()
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/spaces/restore":
            r = _spaces.plan_restore(CONF_DIR)
            if not r.get("ok"):
                return self._send(400, r)
            try:
                r["settings"] = set_settings(r["settingsPatch"])
            except ValueError as e:
                return self._send(400, {"ok": False, "error": str(e) or "Could not restore the previous desktop"})
            r = _spaces.commit_restore(r, CONF_DIR)
            if r.get("ok"):
                r["settings"] = get_settings()
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/spaces/save":
            prof = b.get("profile") or {}
            if isinstance(prof, dict) and "wallpaper" in prof:
                pic = prof.get("wallpaper")
                if not isinstance(pic, str) or not os.path.isfile(wallpaper_file(pic)):
                    return self._send(400, {"ok": False, "error": "That picture could not be found"})
            r = _spaces.save_space(str(b.get("id") or ""), prof, CONF_DIR)
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/spaces/create":
            base = _spaces.desktop_snapshot(get_settings(), None)["settings"]
            r = _spaces.create_space(b.get("name"), CONF_DIR, base=base)
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/spaces/delete":
            r = _spaces.delete_space(str(b.get("id") or ""), CONF_DIR)
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/lens/clear-history":
            removed = _lens.clear_history(CACHE)
            return self._send(200, {"ok": True, "removed": removed,
                                    "message": "Search history cleared." if removed else "No search history was stored."})
        if p == "/api/data-saver":
            allowed = {c["key"] for c in _ds.CONTROLS} | {"dataSaver"}
            patch = {k: bool(v) for k, v in b.items() if k in allowed and isinstance(v, bool)}
            if not patch:
                return self._send(400, {"ok": False, "error": "No valid Data Saver setting provided"})
            s = get_settings()
            if "dataSaver" in patch and patch["dataSaver"] != bool(s.get("dataSaver", False)):
                res = _ds.set_data_saver(patch["dataSaver"], s, timer_fn=auto_update_timer_state,
                                         run_fn=lambda args: sh_rc(priv_prefix() + args, 60))
                if not res.get("ok"):
                    if res.get("error") == "pause_failed":
                        msg = _t("settings.ds_pause_failed", "Could not pause automatic updates.")
                    else:
                        msg = _t("settings.ds_resume_failed", "Could not turn automatic updates back on.")
                    detail = str(res.get("detail") or "").strip()
                    if detail:
                        msg = msg + " " + detail
                    else:
                        msg = msg + " " + _t("settings.ds_needs_admin", "Administrator permission is required.")
                    return self._send(500, {"ok": False, "error": msg})
                patch.update(res.get("settings") or {})
            s = set_settings(patch)
            return self._send(200, {"ok": True, "settings": s,
                                    "report": _ds.report(s, sh, timer_fn=auto_update_timer_state)})
        if p == "/api/accessibility/keyboard":
            layout = _normalize_layout(b.get("layout") or "us,pk")
            if layout not in ("us", "us,ur", "ur", "us,pk", "pk"):
                return self._send(400, {"ok": False, "error": "Unsupported keyboard layout"})
            if not shutil.which("setxkbmap"):
                return self._send(400, {"ok": False, "error": "setxkbmap is not installed"})
            rc, out = sh_rc(["setxkbmap", "-layout", layout, "-option", "grp:alt_shift_toggle"], 10)
            if rc == 0:
                applied = ""
                for line in sh(["setxkbmap", "-query"], 3).splitlines():
                    if line.lower().startswith("layout:"):
                        applied = line.split(":", 1)[1].strip()
                if applied and applied != layout:
                    rc = 1
                    out = "The X server kept layout %s" % applied
            persist_error = ""
            if rc == 0:
                try:
                    set_settings({"keyboardLayout": layout})
                except Exception as e:
                    persist_error = str(e)[:200] or type(e).__name__
                    log_error("keyboard layout applied but not saved", e)
            ok = rc == 0 and not persist_error
            error = ""
            if rc != 0:
                error = out or "setxkbmap failed"
            elif persist_error:
                error = "Keyboard layout was applied but could not be saved: %s" % persist_error
            code = 200 if ok else (400 if rc != 0 else 500)
            return self._send(code, {"ok": ok, "layout": layout, "msg": out, "error": error,
                                     "persisted": not persist_error, "toggle": "Alt+Shift"})
        if p == "/api/accessibility/onboard":
            enable = bool(b.get("enable", True))
            if not shutil.which("onboard"):
                return self._send(400, {"ok": False, "error": "onboard is not installed"})
            if enable:
                proc = spawn(["onboard"])
                time.sleep(0.4)
                if proc is not None and proc.poll() is not None and not _proc_running("onboard"):
                    return self._send(500, {"ok": False, "error": "Onboard did not start"})
                return self._send(200, {"ok": True, "enabled": True, "message": "On-screen keyboard started."})
            sh(["pkill", "-x", "onboard"], 5)
            return self._send(200, {"ok": True, "enabled": False, "message": "On-screen keyboard closed."})
        if p == "/api/accessibility/sticky":
            enable = bool(b.get("enable", True))
            ok, out = apply_xkbset_feature("sticky", enable)
            if ok and _xkbset_state().get("sticky") != enable:
                ok = False
                out = out or "The X server did not apply the change"
            if ok and enable:
                notify(_t("notif.backend.sticky.title", "Sticky Keys enabled"),
                       _t("notif.backend.sticky.body", "Modifier keys stay pressed until the next key is pressed."),
                       "access", "Accessibility")
            return self._send(200 if ok else 400, {"ok": ok, "enabled": enable, "msg": out,
                                                    "error": "" if ok else (out or "Could not change Sticky Keys")})
        if p == "/api/accessibility/keys":
            feature = str(b.get("feature") or "").strip().lower()
            enable = bool(b.get("enable", True))
            ok, out = apply_xkbset_feature(feature, enable, b.get("delay"))
            state = _xkbset_state()
            if ok and feature in state and state.get(feature) != enable:
                ok = False
                out = out or "The X server did not apply the change"
            if ok and enable:
                labels = {
                    "sticky": ("notif.backend.sticky.title", "Sticky Keys enabled",
                               "notif.backend.sticky.body", "Modifier keys stay pressed until the next key is pressed."),
                    "slow": ("notif.backend.slow.title", "Slow Keys enabled",
                             "notif.backend.slow.body", "Keys are accepted only after they are held down."),
                    "mouse": ("notif.backend.mouse.title", "Mouse Keys enabled",
                              "notif.backend.mouse.body", "Use the numeric keypad to move the pointer."),
                    "bounce": ("notif.backend.bounce.title", "Bounce Keys enabled",
                               "notif.backend.bounce.body", "Repeated key presses within 300 ms are ignored."),
                }
                tk, te, bk, be = labels.get(feature, ("notif.backend.a11y.title", "Accessibility feature enabled", "", ""))
                notify(_t(tk, te), _t(bk, be) if bk else "", "access", "Accessibility")
            return self._send(200 if ok else 400, {"ok": ok, "feature": feature, "enabled": enable,
                                                    "state": state, "msg": out,
                                                    "error": "" if ok else (out or "Could not change the accessibility feature")})
        if p == "/api/accessibility/magnifier":
            enable = bool(b.get("enable", True))
            if not shutil.which("xmag"):
                return self._send(400, {"ok": False, "error": "xmag is not installed"})
            if enable:
                proc = spawn(["xmag"])
                time.sleep(0.4)
                if proc is not None and proc.poll() is not None and not _proc_running("xmag"):
                    return self._send(500, {"ok": False, "error": "xmag did not start"})
                return self._send(200, {"ok": True, "enabled": True,
                                        "note": "xmag opens a standalone magnification window (partial solution)."})
            sh(["pkill", "-x", "xmag"], 5)
            return self._send(200, {"ok": True, "enabled": False})
        if p == "/api/accessibility/cursor-size":
            try:
                size = max(16, min(96, int(b.get("size", 24))))
            except (TypeError, ValueError):
                return self._send(400, {"ok": False, "error": "size must be 16-96"})
            applied, errors = [], []
            if shutil.which("xfconf-query"):
                rc, out = sh_rc(["xfconf-query", "-c", "xsettings", "-p", "/Gtk/CursorThemeSize",
                                 "-n", "-t", "int", "-s", str(size)], 10)
                if rc == 0:
                    applied.append("xfconf")
                else:
                    errors.append(out)
            if shutil.which("gsettings"):
                rc, out = sh_rc(["gsettings", "set", "org.gnome.desktop.interface", "cursor-size", str(size)], 10)
                if rc == 0:
                    applied.append("gsettings")
                else:
                    errors.append(out)
            if shutil.which("xrdb"):
                rc, out = sh_rc(["xrdb", "-merge"], 10, inp="Xcursor.size: %d\n" % size)
                if rc == 0:
                    applied.append("xrdb")
                else:
                    errors.append(out)
            try:
                xr = os.path.join(HOME, ".Xresources")
                lines = []
                if os.path.isfile(xr):
                    with open(xr, encoding="utf-8", errors="replace") as f:
                        lines = [l for l in f.read().splitlines() if not l.strip().startswith("Xcursor.size:")]
                lines.append("Xcursor.size: %d" % size)
                with open(xr, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            except Exception as e:
                log_error("could not save Xcursor.size", e)
            ok = bool(applied)
            return self._send(200 if ok else 400, {"ok": ok, "size": size, "applied": applied,
                                                   "msg": ", ".join(applied),
                                                   "error": "" if ok else ("; ".join([e for e in errors if e]) or "Could not change the pointer size")})
        if p == "/api/ops/cancel":
            r = OPS.cancel(str(b.get("id") or ""))
            return self._send(200 if r.get("ok") else 400, r)
        if p == "/api/ops/retry":
            r = OPS.retry(str(b.get("id") or ""), params_override=b.get("params"))
            return self._send(200 if r.get("ok") else 400, r)
        # ---------------------------------------------------------------- Privacy Centre clear
        if p == "/api/privacy/clear":
            key = str(b.get("key") or "").strip()
            def _clear_clip():
                with open(CLIP_FILE, "w", encoding="utf-8") as f:
                    f.write("")
            def _clear_notifs():
                with _notif_lock:
                    _notifs.clear()
                HUB.emit("notifications-changed", None)
            def _clear_audit():
                with _AUDIT_LOCK:
                    _AUDIT_BUF.clear()
                    globals()["_AUDIT_LAST"] = time.time()
            def _clear_recent():
                _RECENT_CACHE["items"] = None
            r = _privacy.clear_trace(key, HOME, CACHE, CONF_DIR,
                                     callbacks={"clipboard": _clear_clip, "notifications": _clear_notifs,
                                                "audit_log": _clear_audit, "recent_files": _clear_recent})
            r = localize_privacy_clear_result(r)
            return self._send(200 if r.get("ok") else 400, r)
        return self._send(404, {"error": "unknown endpoint " + p})

# ----------------------------------------------------------------- clipboard history (4.5)
CLIP_DIR = os.path.join(CACHE, "clipboard")
CLIP_FILE = os.path.join(CLIP_DIR, "history")
CLIP_MAX = 100
CLIP_MAX_ENTRY = 8 * 1024  # cap a single entry at 8 KB (one huge copy must not fill the file)
CLIP_POLL = 5.0            # seconds between clipboard checks (was 1.5: ~1% of a core idle)
os.makedirs(CLIP_DIR, exist_ok=True)
if not os.path.exists(CLIP_FILE):
    with open(CLIP_FILE, "w") as f:
        pass
try:
    os.chmod(CLIP_FILE, 0o600)  # clipboard history can hold passwords
    os.chmod(CLIP_DIR, 0o700)
except OSError:
    pass


def _clip_lines(newest_first=True):
    """Read history lines; index 0 = newest entry (the UI's 'top item')."""
    with open(CLIP_FILE, "r", encoding="utf-8") as f:
        lines = [l for l in f.read().splitlines() if l.strip()]
    lines = lines[-CLIP_MAX:]
    return lines[::-1] if newest_first else lines


def _clip_write(lines):
    """Write history lines (newest first) atomically, capped, 0600."""
    lines = [l for l in lines if l.strip()][-CLIP_MAX:]
    tmp = CLIP_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(reversed(lines)) + "\n")
    os.replace(tmp, CLIP_FILE)
    try:
        os.chmod(CLIP_FILE, 0o600)
    except OSError:
        pass


def clipboard_history():
    try:
        return [{"text": l} for l in _clip_lines(newest_first=True)]
    except Exception:
        return []


def clipboard_add(text):
    """Record a clipboard entry (newest last in the file)."""
    try:
        text = str(text or "").strip()
        if not text:
            return
        text = text[:CLIP_MAX_ENTRY]
        lines = _clip_lines(newest_first=True)
        if lines and lines[0] == text:
            return  # consecutive duplicate
        _clip_write([text] + lines)
    except Exception:
        pass


def clipboard_clear(index=None, all=False):
    try:
        # the UI sends the index as a string (from a DOM id) - coerce it
        index = int(index) if index is not None else None
        lines = _clip_lines(newest_first=True)
        if all:
            lines = []
        elif index is not None and 0 <= index < len(lines):
            lines = lines[:index] + lines[index + 1:]
        _clip_write(lines)
        return True
    except (TypeError, ValueError):
        return False
    except Exception:
        return False


def clipboard_copy(index=0):
    try:
        index = int(index)
        lines = _clip_lines(newest_first=True)
        if 0 <= index < len(lines):
            subprocess.run(["xclip", "-selection", "clipboard"], input=lines[index], text=True,
                           capture_output=True)
            return {"ok": True, "text": lines[index]}
        return {"ok": False, "error": "index out of range"}
    except (TypeError, ValueError):
        return {"ok": False, "error": "invalid index"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _lens_index_loop():
    """Keep the Lens content index warm while content indexing is switched on."""
    while True:
        try:
            _lens.refresh_content_index(get_settings(), HOME)
        except Exception as e:
            log_error("Lens content index refresh failed", e)
        time.sleep(30.0)


def _clipboard_watcher():
    """Record clipboard changes (in the shell process).

    The shipped 1.1 tree never recorded anything: the API had the storage
    but nothing called clipboard_add(), and the bash 'lumina-clipboard-daemon'
    that was supposed to watch was never installed by build.sh - and it
    wiped the whole history file whenever the clipboard was empty.  The
    watch now lives here: one implementation, no second process, no
    second ordering, and the file never gets destroyed.
    """
    if not shutil.which("xclip"):
        return
    last = None
    while True:
        time.sleep(CLIP_POLL)
        try:
            r = subprocess.run(["xclip", "-selection", "clipboard", "-o"],
                               capture_output=True, text=True, timeout=5)
            if r.returncode != 0:
                continue  # empty clipboard or no owner: keep the history
            text = r.stdout
            if text and text != last:
                last = text
                try:
                    enabled = bool(get_settings().get("privacyClipboard", True))
                except Exception:
                    enabled = True
                if enabled:
                    clipboard_add(text)
        except Exception:
            pass


# ----------------------------------------------------------------- clipboard history end
def audio_inputs():
    """List PulseAudio/PipeWire input sources (Description names, monitors excluded)."""
    out = sh(["pactl", "list", "short", "sources"], 6)
    desc = sh(["pactl", "list", "sources"], 6)
    names = {}
    cur, buf = None, []
    for line in desc.splitlines():
        s = line.strip()
        if s.startswith("Name:"):
            if cur:
                names[cur] = " ".join(buf).strip() or cur
            cur = s.split(":", 1)[1].strip()
            buf = []
        elif cur and s.startswith("Description:"):
            buf.append(s.split(":", 1)[1].strip())
    if cur:
        names[cur] = " ".join(buf).strip() or cur
    srcs = []
    default = sh(["pactl", "get-default-source"], 4)
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            parts = line.split()
        if len(parts) >= 2:
            name = parts[1]
            if name.endswith(".monitor"):
                continue
            srcs.append({"name": name, "description": names.get(name, name),
                         "default": name == default})
    return srcs


OPS = _ops_mod.OperationManager(state_file=os.path.join(CACHE, "operations.json"))


def _backup_job(op_id, params, ctx):
    dest = params.get("dest") or None
    scopes = params.get("scopes") or ["settings"]

    def prog(done, total):
        ctx.progress(done=done, total=total, unit="bytes")

    res = _backup.create_backup(dest=dest, scopes=scopes, progress=prog,
                                cancel_event=ctx.cancel_event)
    if res.get("ok"):
        ctx.result({"dest": res.get("dest"), "size": res.get("size"), "files": res.get("files")})
        HUB.emit("backup-done", {"dest": res.get("dest"), "files": res.get("files")})
    res.setdefault("preserved", res.get("preserved"))
    return res


def _restore_job(op_id, params, ctx):
    unit_box = ["bytes"]

    def prog(done, total):
        ctx.progress(done=done, total=total, unit=unit_box[0])

    def on_phase(phase, can_cancel):
        if phase == "apply":
            unit_box[0] = "files"
            ctx.set_phase(False, "Applying verified files with rollback journal; this step cannot be interrupted")

    res = _backup.restore_backup(params.get("src"), progress=prog,
                                 cancel_event=ctx.cancel_event, on_phase=on_phase)
    if res.get("ok"):
        ctx.result({"src": res.get("src"), "files": res.get("files")})
        try:
            HUB.emit("settings", get_settings())
        except Exception:
            pass
    return res


OPS.register_handler("maintenance", "backup", _backup_job)
OPS.register_handler("maintenance", "restore", _restore_job)


def _write_port_file(actual_port):
    text = str(int(actual_port))
    for target in (os.path.join(CACHE, "api-port"),):
        try:
            tmp = "%s.tmp-%d" % (target, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            if os.name == "posix":
                os.chmod(tmp, 0o600)
            os.replace(tmp, target)
        except OSError:
            pass
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if xdg and os.path.isdir(xdg):
        try:
            d = os.path.join(xdg, "lumina")
            os.makedirs(d, exist_ok=True)
            if os.name == "posix":
                os.chmod(d, 0o700)
            tmp = os.path.join(d, "api-port.tmp-%d" % os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            if os.name == "posix":
                os.chmod(tmp, 0o600)
            os.replace(tmp, os.path.join(d, "api-port"))
        except OSError:
            pass


def serve(shell, port=None):
    """Start the session's API on loopback.

    Per-session ownership (Master Plan section 7): if the preferred port is
    already bound (for example by another user's session), bind a free port
    instead of failing or talking to someone else's session. The actual port is
    published to ~/.cache/lumina/api-port and exported via LUMINA_PORT for child
    processes. Each session start rotates the per-session API token.
    """
    global PORT, ALLOWED_HOSTS, ALLOWED_ORIGINS
    Handler.shell = shell
    ensure_token(rotate=True)
    try:
        OPS.load()
    except Exception as e:
        log_error("OPS.load() failed at startup; operation history may be incomplete", e)
    pref = int(port if port is not None else os.environ.get("LUMINA_PORT", "7700"))
    candidates = [pref] + list(range(pref + 1, pref + 25)) + [0]
    srv = None
    last_err = None
    for cand in candidates:
        try:
            srv = BoundedThreadingHTTPServer(("127.0.0.1", cand), Handler)
            break
        except OSError as e:
            last_err = e
            continue
    if srv is None:
        raise last_err or RuntimeError("Could not bind Lumina API server")
    actual = srv.server_address[1]
    PORT = actual
    ALLOWED_HOSTS = {"127.0.0.1:%d" % actual, "localhost:%d" % actual, "[::1]:%d" % actual}
    ALLOWED_ORIGINS = {"http://127.0.0.1:%d" % actual, "http://localhost:%d" % actual,
                       "http://[::1]:%d" % actual}
    os.environ["LUMINA_PORT"] = str(actual)
    _write_port_file(actual)
    srv.daemon_threads = True
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    OPS.on_event = lambda event, data: HUB.emit(event, data)
    # clipboard history recorder (nothing else ever recorded entries)
    if int(os.environ.get("LUMINA_CLIPBOARD", "1")):
        threading.Thread(target=_clipboard_watcher, daemon=True).start()

    def _audit_flusher():
        while True:
            time.sleep(2.0)
            _audit_flush()

    threading.Thread(target=_audit_flusher, daemon=True).start()
    threading.Thread(target=_lens_index_loop, daemon=True).start()
    threading.Thread(target=apply_saved_display, daemon=True).start()
    threading.Thread(target=apply_saved_keyboard, daemon=True).start()
    threading.Thread(target=apply_saved_pointer, daemon=True).start()
    threading.Thread(target=apply_saved_governor, daemon=True).start()
    threading.Thread(target=apply_saved_brightness, daemon=True).start()
    return srv
