"""LuminaOS AI service core (optional, permissioned, user-session only).

Implements Assessment section 17 and Master Plan sections 17/20/21:
- Completely optional: settings, search, installation, recovery never depend on AI.
- Runs as the desktop user inside the main token-authenticated API process (no root
  daemon, no wildcard CORS, no separate unauthenticated listener).
- System actions use a CLOSED allowlist of fixed argv vectors executed with
  shell=False.  LLM output is never interpolated into a shell command.
  Matching is exact (no regex substring search), so strings such as
  "apt update; rm -rf /" or "free; id" can never pass validation.
- API keys are stored in libsecret (Secret Service via secret-tool) when available,
  otherwise in a 0600 file owned by the user, and are NEVER returned by the API.
  Documentation and status report the real storage mechanism honestly.
"""
from __future__ import annotations

import hmac
import json
import os
import queue
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

NOUS_API_BASE = "https://inference-api.nousresearch.com/v1"
NOUS_PORTAL_URL = "https://portal.nousresearch.com"

# Model IDs are NOT hardcoded as "verified free" — real model IDs come from the
# provider's /models endpoint once a key is configured.  These are only shown as
# labelled suggestions before a key exists (unverified=True, never presented as
# guaranteed available or free).
CANDIDATE_MODELS = [
    {"id": "nousresearch/hermes-3-llama-3.1-70b", "name": "Hermes 3 Llama 3.1 70B (example)", "size": "Cloud"},
    {"id": "nousresearch/hermes-3-llama-3.1-405b", "name": "Hermes 3 Llama 3.1 405B (example)", "size": "Cloud"},
    {"id": "meta-llama/llama-3.1-8b-instruct", "name": "Llama 3.1 8B Instruct (example)", "size": "Cloud"},
]

# ---------------------------------------------------------------- safe actions
# Each external action has a FIXED argv list (no shell, no user interpolation).
# Internal actions run in-process Python callbacks with no subprocess at all.
SAFE_ACTIONS = {
    "memory_info": {
        "id": "memory_info",
        "type": "system_info",
        "label": "Show memory usage",
        "command": "free -m",
        "argv": ["free", "-m"],
        "timeout": 10,
        "risk": "low",
        "kind": "argv",
    },
    "disk_usage": {
        "id": "disk_usage",
        "type": "system_info",
        "label": "Show disk space usage",
        "command": "df -h /",
        "argv": ["df", "-h", "/"],
        "timeout": 10,
        "risk": "low",
        "kind": "argv",
    },
    "uptime": {
        "id": "uptime",
        "type": "system_info",
        "label": "Show uptime and load average",
        "command": "uptime",
        "argv": ["uptime"],
        "timeout": 10,
        "risk": "low",
        "kind": "argv",
    },
    "os_info": {
        "id": "os_info",
        "type": "system_info",
        "label": "Show operating system information",
        "command": "hostnamectl",
        "argv": ["hostnamectl"],
        "timeout": 10,
        "risk": "low",
        "kind": "argv",
        "fallback_argv": ["cat", "/etc/os-release"],
    },
    "top_processes": {
        "id": "top_processes",
        "type": "performance",
        "label": "Show top 20 processes by CPU usage",
        "command": "ps -eo pid,comm,%cpu,%mem --sort=-%cpu",
        "argv": ["ps", "-eo", "pid,comm,%cpu,%mem", "--sort=-%cpu"],
        "head_lines": 21,
        "timeout": 10,
        "risk": "low",
        "kind": "argv",
    },
    "update_check": {
        "id": "update_check",
        "type": "update_check",
        "label": "List available package updates (read-only)",
        "command": "apt list --upgradable",
        "argv": ["apt", "list", "--upgradable"],
        "timeout": 60,
        "risk": "low",
        "kind": "argv",
    },
    "system_info": {
        "id": "system_info",
        "type": "system_info",
        "label": "Show LuminaOS system summary",
        "command": "Lumina built-in system summary",
        "kind": "stats",
        "timeout": 10,
        "risk": "low",
    },
    "security_scan": {
        "id": "security_scan",
        "type": "security_scan",
        "label": "Run verified LuminaOS security checks",
        "command": "Lumina built-in security status",
        "kind": "security",
        "timeout": 20,
        "risk": "low",
    },
}

# Exact canonical command string -> action id.  Never regex, never prefix match.
COMMAND_INDEX = {}
for _aid, _a in SAFE_ACTIONS.items():
    COMMAND_INDEX[_a["command"]] = _aid

# Backwards-compatible descriptive groups (used by docs/tests to describe categories;
# execution NEVER uses regex patterns from here).
SAFE_COMMANDS = {
    "system_info": {"description": "View read-only system information (fixed commands only)",
                    "commands": ["free -m", "df -h /", "uptime", "hostnamectl"]},
    "update_check": {"description": "List pending updates without installing anything",
                     "commands": ["apt list --upgradable"]},
    "security_scan": {"description": "Read-only LuminaOS security posture checks",
                      "commands": ["Lumina built-in security status"]},
    "performance": {"description": "Read-only process and resource diagnostics",
                    "commands": ["ps -eo pid,comm,%cpu,%mem --sort=-%cpu"]},
}

FORBIDDEN_SHELL_CHARS = set(";&|><`$(){}\n\r\\!\x00")

MAX_OUTPUT_BYTES = 16 * 1024
MAX_CHAT_MESSAGES = 60
MAX_CHAT_CHARS = 60000
MAX_BODY_BYTES = 256 * 1024

# Hard wall-clock deadlines (seconds) for upstream AI requests.  A socket
# timeout only bounds one read/write; a hung or slow-dripping model could
# otherwise hold an API request thread far longer than the user expects.
AI_CHAT_TIMEOUT = 60.0
AI_MODELS_TIMEOUT = 15.0
AI_VERIFY_TIMEOUT = 10.0
AI_WORKERS = 4
AI_MAX_QUEUE = 8

_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


def _log(msg):
    """Write a diagnostic line to stderr (captured in ~/.cache/lumina-shell.log)."""
    try:
        sys.stderr.write("[ai] %s\n" % msg)
        sys.stderr.flush()
    except Exception:
        pass


class AIRequestTimeout(Exception):
    """An upstream AI request exceeded its hard wall-clock deadline."""


class AIRequestBusy(Exception):
    """The AI worker queue is full; the request was not started."""


class _AIWorkerPool:
    """Small bounded daemon-thread pool for upstream AI calls.

    The network call runs on a worker thread, never on the API request
    thread, and the caller waits at most the hard deadline.  A hung model
    therefore cannot pin an API request thread indefinitely or spawn
    unbounded threads: at most ``workers`` calls run at once and at most
    ``max_queue`` more wait for a worker.
    """

    def __init__(self, workers=AI_WORKERS, max_queue=AI_MAX_QUEUE):
        self._workers = max(1, int(workers))
        self._max_queue = max(0, int(max_queue))
        self._queue = queue.Queue(maxsize=self._max_queue)
        self._threads = []
        self._lock = threading.Lock()

    def _ensure_workers(self):
        with self._lock:
            self._threads = [t for t in self._threads if t.is_alive()]
            while len(self._threads) < self._workers:
                t = threading.Thread(target=self._work, name="lumina-ai-worker-%d" % (len(self._threads) + 1),
                                     daemon=True)
                t.start()
                self._threads.append(t)

    def _work(self):
        while True:
            item = self._queue.get()
            if item is None:
                return
            fn, box, done = item
            try:
                if not box.get("cancelled"):
                    box["value"] = fn()
            except BaseException as e:  # noqa: BLE001 - re-raised on the caller thread
                box["error"] = e
            finally:
                done.set()
                self._queue.task_done()

    def submit(self, fn):
        self._ensure_workers()
        box = {}
        done = threading.Event()
        try:
            self._queue.put_nowait((fn, box, done))
        except queue.Full:
            raise AIRequestBusy("AI request queue is full")
        return box, done

    def run(self, fn, timeout):
        box, done = self.submit(fn)
        if not done.wait(timeout):
            box["cancelled"] = True
            raise AIRequestTimeout("AI request exceeded %.1fs" % timeout)
        if "error" in box:
            raise box["error"]
        return box.get("value")


_AI_POOL = _AIWorkerPool()


def _run_ai_request(fn, timeout):
    """Run an upstream AI call off the caller thread with a hard deadline."""
    return _AI_POOL.run(fn, float(timeout))


def _config_dir():
    d = os.path.join(os.path.expanduser("~"), ".config", "lumina")
    try:
        os.makedirs(d, exist_ok=True)
        if os.name == "posix":
            os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _key_file():
    return os.path.join(_config_dir(), "nous.key")


def _meta_file():
    return os.path.join(_config_dir(), "ai-config.json")


def _read_meta():
    try:
        with open(_meta_file(), encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _write_meta(meta):
    path = _meta_file()
    tmp = "%s.tmp-%d" % (path, os.getpid())
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(tmp, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    if os.name == "posix":
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _run_secret_tool(args, input_text=None, timeout=4):
    tool = shutil.which("secret-tool")
    if not tool or os.name != "posix":
        return None
    action = args[0] if args else "?"
    try:
        r = subprocess.run([tool] + args, input=input_text, capture_output=True,
                           text=True, timeout=timeout)
        if r.returncode == 0:
            return r.stdout.rstrip("\n")
        _log("secret-tool %s exited %d: %s" % (action, r.returncode, (r.stderr or "").strip()[:200]))
    except Exception as e:
        _log("secret-tool %s failed: %s: %s" % (action, type(e).__name__, str(e)[:200]))
    return None


def get_api_key():
    """Return (key, storage_label). Never logs the key."""
    for env_name in ("NOUS_PORTAL_API_KEY", "NOUSRESEARCH_API_KEY"):
        k = os.environ.get(env_name, "").strip()
        if k:
            return k, "environment"

    kf = _key_file()
    # libsecret first when metadata says we stored it there, else try file and migrate.
    meta = _read_meta()
    if meta.get("storage") == "libsecret":
        k = _run_secret_tool(["lookup", "service", "lumina-ai", "account", "nous-portal"])
        if k:
            return k.strip(), "libsecret"

    # Legacy OpenCode config migration (moves plaintext config.json key -> 0600 key file).
    legacy = os.path.join(_config_dir(), "config.json")
    if os.path.isfile(legacy):
        try:
            with open(legacy, encoding="utf-8") as f:
                old = json.load(f)
            ok = isinstance(old, dict) and str(old.get("api_key") or "").strip()
            if ok and not os.path.isfile(kf):
                save_api_key(ok, verify=False, store_meta=True)
        except Exception:
            pass
        try:
            with open(legacy, encoding="utf-8") as f:
                old = json.load(f)
            if isinstance(old, dict) and "api_key" in old:
                old.pop("api_key", None)
                with open(legacy, "w", encoding="utf-8") as f:
                    json.dump(old, f)
                if os.name == "posix":
                    os.chmod(legacy, 0o600)
        except Exception:
            pass

    try:
        if os.path.isfile(kf):
            if os.name == "posix":
                mode = os.stat(kf).st_mode & 0o777
                if mode & 0o077:
                    os.chmod(kf, 0o600)
            with open(kf, encoding="utf-8") as f:
                k = f.read().strip()
            if k:
                return k, "file-0600"
    except OSError:
        pass
    return None, "none"


def save_api_key(key, verify=True, store_meta=True):
    """Validate, optionally verify remotely, and store an API key safely."""
    key = str(key or "").strip()
    if not key or len(key) < 12 or len(key) > 512 or any(c.isspace() or ord(c) < 32 for c in key):
        return {"ok": False, "status": 400, "error": "Enter a valid API key (12-512 characters, no spaces)"}
    verified = None
    warning = None
    if verify:
        verified = _test_api_key(key)
        # Offline is allowed: save the key and report honestly that it was not verified yet.

    storage = "file-0600"
    stored_in_secret_service = False
    if os.name == "posix" and shutil.which("secret-tool"):
        r = _run_secret_tool(
            ["store", "--label=LuminaOS Nous Portal API key", "service", "lumina-ai", "account", "nous-portal"],
            input_text=key, timeout=6,
        )
        # secret-tool store prints nothing on success and exits 0; _run_secret_tool returns "".
        if r is not None:
            stored_in_secret_service = True
            storage = "libsecret"

    if not stored_in_secret_service:
        path = _key_file()
        tmp = "%s.tmp-%s" % (path, secrets.token_hex(4))
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(key)
                f.flush()
                os.fsync(f.fileno())
            if os.name == "posix":
                os.chmod(tmp, 0o600)
            os.replace(tmp, path)
            if os.name == "posix":
                os.chmod(path, 0o600)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
    else:
        # Remove any leftover plaintext file when Secret Service holds the key.
        try:
            if os.path.exists(_key_file()):
                os.unlink(_key_file())
        except OSError:
            pass

    if store_meta:
        meta = _read_meta()
        meta["storage"] = storage
        meta["api_base"] = NOUS_API_BASE
        _write_meta(meta)

    msg = "API key saved"
    if stored_in_secret_service:
        msg += " in your system keyring (Secret Service)"
    else:
        msg += " in a private file readable only by your account (mode 0600)"
    if verified is True:
        msg += " and verified with Nous Portal."
    elif verified is False:
        msg += ", but verification with Nous Portal failed (check the key and your connection)."
        warning = "Key saved but could not be verified against Nous Portal"
    else:
        msg += ". It has not been verified yet (you appear to be offline)."

    out = {"ok": True, "message": msg, "storage": storage, "verified": verified}
    if warning:
        out["warning"] = warning
    return out


def clear_api_key():
    """Remove saved key from all stores and report what was cleared."""
    meta = _read_meta()
    removed = []
    r = _run_secret_tool(["clear", "service", "lumina-ai", "account", "nous-portal"])
    if r is not None or meta.get("storage") == "libsecret":
        removed.append("keyring")
    try:
        if os.path.exists(_key_file()):
            os.unlink(_key_file())
            removed.append("private key file")
    except OSError:
        pass
    meta.pop("storage", None)
    _write_meta(meta)
    env_present = bool(os.environ.get("NOUS_PORTAL_API_KEY") or os.environ.get("NOUSRESEARCH_API_KEY"))
    return {"ok": True, "cleared": removed, "stillInEnvironment": env_present,
            "message": "Saved API key removed" + (" (an environment variable key is still set)" if env_present else "")}


def get_config():
    key, storage = get_api_key()
    meta = _read_meta()
    hint = ("..." + key[-4:]) if key else None
    return {
        "ok": True,
        "has_api_key": bool(key),
        "key_hint": hint,
        "storage": storage,
        "storage_label": {
            "libsecret": "System keyring (Secret Service, encrypted at rest by your login keyring)",
            "file-0600": "Private key file (mode 0600, readable only by your user account)",
            "environment": "Environment variable for this session",
            "none": "No key saved",
        }.get(storage, storage),
        "api_base": NOUS_API_BASE,
        "portal_url": NOUS_PORTAL_URL,
        "explicit_cloud": True,
        "notice": "AI Assistant is optional and sends only the chat messages you submit to Nous Portal over HTTPS. LuminaOS features work without it.",
    }


def set_config(data):
    data = data if isinstance(data, dict) else {}
    if data.get("clear") is True:
        return 200, clear_api_key()
    if "api_key" not in data:
        return 200, get_config()
    res = save_api_key(data.get("api_key"), verify=bool(data.get("verify", True)))
    code = int(res.pop("status", 200))
    if res.get("ok"):
        cfg = get_config()
        res.update({"has_api_key": cfg["has_api_key"], "storage_label": cfg["storage_label"]})
    return code, res


def _test_api_key(api_key):
    def _probe():
        req = Request("%s/models" % NOUS_API_BASE,
                      headers={"Authorization": "Bearer %s" % api_key, "User-Agent": "LuminaOS-AI/1.1"})
        with urlopen(req, timeout=8) as resp:
            return resp.status == 200
    try:
        return bool(_run_ai_request(_probe, AI_VERIFY_TIMEOUT))
    except Exception:
        return False


_models_cache = {"t": 0.0, "data": None}
_status_cache = {"t": 0.0, "key_id": None, "ok": None}


def list_models(force=False):
    key, _storage = get_api_key()
    if not key:
        return {
            "ok": True,
            "models": [dict(m, free=None, unverified=True) for m in CANDIDATE_MODELS],
            "requires_api_key": True,
            "setup_url": NOUS_PORTAL_URL + "/api-keys",
            "message": "A Nous Portal API key is required for cloud chat. Local diagnostic checks below work without a key.",
        }
    now = time.time()
    if not force and _models_cache["data"] is not None and now - _models_cache["t"] < 300:
        return dict(_models_cache["data"], cached=True)

    def _fetch():
        req = Request("%s/models" % NOUS_API_BASE,
                      headers={"Authorization": "Bearer %s" % key, "User-Agent": "LuminaOS-AI/1.1"})
        with urlopen(req, timeout=10) as resp:
            return json.loads(resp.read(4 * 1024 * 1024).decode("utf-8", "replace"))

    try:
        data = _run_ai_request(_fetch, AI_MODELS_TIMEOUT)
        models = []
        for m in (data.get("data") or [])[:200]:
            mid = str(m.get("id") or "")
            if not _MODEL_RE.match(mid):
                continue
            pricing = m.get("pricing") if isinstance(m, dict) else None
            is_free = None
            if isinstance(pricing, dict):
                try:
                    p = float(pricing.get("prompt") or 0) + float(pricing.get("completion") or 0)
                    is_free = (p == 0.0)
                except Exception:
                    is_free = None
            if mid.endswith(":free"):
                is_free = True
            name = str(m.get("name") or mid.split("/")[-1])
            models.append({"id": mid, "name": name[:120], "size": "Cloud",
                           "description": "Nous Portal API model", "free": is_free,
                           "default": len(models) == 0})
        res = {"ok": True, "models": models, "requires_api_key": False,
               "source": "provider", "verifiedCatalogue": True}
        if not models:
            res["warning"] = "The provider returned no models for this account."
        _models_cache.update(t=now, data=res)
        return res
    except AIRequestTimeout:
        return {"ok": False, "models": [], "requires_api_key": False,
                "error": "Nous Portal did not answer in time while listing models. Try again.",
                "status": 504}
    except AIRequestBusy:
        return {"ok": False, "models": [], "requires_api_key": False,
                "error": "The AI service is busy with other requests. Wait a moment and try again.",
                "status": 503}
    except HTTPError as e:
        return {"ok": False, "models": [], "requires_api_key": False,
                "error": "Nous Portal rejected the API key (HTTP %d)" % e.code if e.code in (401, 403)
                else "Nous Portal returned HTTP %d while listing models" % e.code,
                "status": 502}
    except Exception as e:
        return {"ok": False, "models": [], "requires_api_key": False,
                "warning": "Could not reach Nous Portal to list models: %s" % str(e)[:160],
                "modelsUnavailable": True}


def status(probe=False):
    key, storage = get_api_key()
    api_working = None
    if key:
        now = time.time()
        kid = key[-8:]
        if probe or (_status_cache["key_id"] == kid and now - _status_cache["t"] < 60 and _status_cache["ok"] is not None):
            if probe or _status_cache["key_id"] == kid:
                if probe:
                    _status_cache.update(t=now, key_id=kid, ok=_test_api_key(key))
                api_working = _status_cache["ok"]
        elif _status_cache["key_id"] == kid and _status_cache["ok"] is not None:
            api_working = _status_cache["ok"]
    return {
        "ok": True,
        "api_key_configured": bool(key),
        "api_working": api_working,  # True / False / None (unknown until first verified chat or probe)
        "storage": storage,
        "service": "ready",
        "in_process": True,
        "setup_required": not bool(key),
        "local_actions_available": True,
        "setup_url": NOUS_PORTAL_URL + "/api-keys",
    }


def resolve_action(data):
    """Return (action_dict, canonical_label) or (None, reason). Exact match only."""
    data = data if isinstance(data, dict) else {}
    aid = data.get("action_id")
    cmd = data.get("command")
    if isinstance(aid, str) and aid in SAFE_ACTIONS:
        return SAFE_ACTIONS[aid], SAFE_ACTIONS[aid]["command"]
    if cmd is None and isinstance(data.get("type"), str) and data["type"] in SAFE_ACTIONS:
        aid2 = data["type"]
        return SAFE_ACTIONS[aid2], SAFE_ACTIONS[aid2]["command"]
    if isinstance(cmd, str):
        c = cmd.strip()
        # Refuse shell metacharacters explicitly (defence in depth; exact lookup below
        # would already reject them).
        if any(ch in FORBIDDEN_SHELL_CHARS for ch in c):
            return None, "Shell metacharacters are not permitted"
        aid3 = COMMAND_INDEX.get(c)
        if aid3:
            return SAFE_ACTIONS[aid3], SAFE_ACTIONS[aid3]["command"]
    return None, "Command is not in the read-only diagnostic allowlist"


def _format_stats(stats):
    try:
        cpu = stats.get("cpu") if stats.get("cpuReady", True) else None
        cpu_txt = ("%.1f%%" % cpu) if isinstance(cpu, (int, float)) else "Measuring..."
        mem = stats.get("mem") or {}
        used_g = (mem.get("used") or 0) / (1024 ** 3)
        tot_g = (mem.get("total") or 0) / (1024 ** 3)
        disk = stats.get("disk") or {}
        dused = (disk.get("used") or 0) / (1024 ** 3)
        dtot = (disk.get("total") or 0) / (1024 ** 3)
        up_h = (stats.get("uptime") or 0) / 3600.0
        return ("LuminaOS system summary\n"
                "CPU usage: %s\n"
                "Memory in use: %.1f GiB of %.1f GiB (%.1f%%)\n"
                "Root filesystem used: %.1f GiB of %.1f GiB\n"
                "Processes: %s\n"
                "Uptime: %.1f hours" % (
                    cpu_txt, used_g, tot_g, mem.get("percent") or 0,
                    dused, dtot, stats.get("procs", "?"), up_h))
    except Exception as e:
        return "Could not format system summary: %s" % e


def execute(data, stats_fn=None, security_status_fn=None):
    """Execute an allowlisted action. Returns (http_status, body_dict)."""
    action, label_or_err = resolve_action(data)
    if action is None:
        return 403, {"ok": False, "error": label_or_err}

    # Never run AI actions as root.
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return 403, {"ok": False, "error": "AI diagnostic actions never run with root privileges"}

    kind = action.get("kind")
    # Use our own description of what the action does, not LLM-supplied text,
    # so the UI and logs cannot be misled by an LLM-written "purpose".
    real_purpose = action["label"]

    if kind == "stats":
        if not stats_fn:
            return 503, {"ok": False, "error": "System statistics provider is not available"}
        try:
            txt = _format_stats(stats_fn())
            return 200, {"ok": True, "exit_code": 0, "action_id": action["id"], "command": label_or_err,
                         "purpose": real_purpose, "output": txt}
        except Exception as e:
            return 200, {"ok": False, "exit_code": -1, "action_id": action["id"], "command": label_or_err,
                         "purpose": real_purpose, "output": "", "error": str(e)[:300]}

    if kind == "security":
        if not security_status_fn:
            return 503, {"ok": False, "error": "Security status provider is not available"}
        try:
            st = security_status_fn() or {}
            lines = ["LuminaOS verified security checks:"]
            for c in (st.get("checks") or []):
                mark = "OK" if c.get("ok") else ("Attention" if c.get("level") == "warn" else "Issue")
                lines.append("[%s] %s: %s" % (mark, c.get("name"), c.get("detail") or ""))
            txt = "\n".join(lines)[:MAX_OUTPUT_BYTES]
            return 200, {"ok": True, "exit_code": 0, "action_id": action["id"], "command": label_or_err,
                         "purpose": real_purpose, "output": txt}
        except Exception as e:
            return 200, {"ok": False, "exit_code": -1, "action_id": action["id"], "command": label_or_err,
                         "purpose": real_purpose, "output": "", "error": str(e)[:300]}

    argv = list(action.get("argv") or [])
    clean_env = {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "HOME": os.path.expanduser("~"),
    }
    try:
        r = subprocess.run(argv, shell=False, capture_output=True, text=True,
                          timeout=int(action.get("timeout") or 15), env=clean_env,
                          cwd=os.path.expanduser("~"))
        out = r.stdout or ""
        err = r.stderr or ""
        if action.get("head_lines"):
            out = "\n".join(out.splitlines()[:int(action["head_lines"])])
        combined = out
        if r.returncode != 0 and err.strip():
            combined = (out + "\n" + err).strip()
        # Never echo back any accidentally present API key.
        key, _ = get_api_key()
        if key:
            combined = combined.replace(key, "[redacted]")
        combined = combined[:MAX_OUTPUT_BYTES] or "Command completed with no output."
        return 200, {
            "ok": r.returncode == 0,
            "exit_code": r.returncode,
            "action_id": action["id"],
            "command": label_or_err,
            "purpose": real_purpose,
            "output": combined,
        }
    except subprocess.TimeoutExpired:
        return 200, {"ok": False, "exit_code": -1, "action_id": action["id"], "command": label_or_err,
                     "purpose": real_purpose, "output": "", "error": "Action timed out"}
    except FileNotFoundError:
        if action.get("fallback_argv"):
            try:
                r = subprocess.run(list(action["fallback_argv"]), shell=False, capture_output=True,
                                   text=True, timeout=10, env=clean_env)
                return 200, {"ok": r.returncode == 0, "exit_code": r.returncode,
                             "action_id": action["id"], "command": label_or_err,
                             "purpose": real_purpose, "output": (r.stdout or r.stderr)[:MAX_OUTPUT_BYTES]}
            except Exception as e:
                return 200, {"ok": False, "error": str(e), "output": "", "command": label_or_err}
        return 200, {"ok": False, "error": "Required diagnostic tool is not installed on this system",
                     "output": "", "command": label_or_err}
    except Exception as e:
        return 200, {"ok": False, "error": str(e)[:300], "output": "", "command": label_or_err}


def extract_actions(content):
    """Extract ONLY exact allowlisted commands from fenced code blocks."""
    actions = []
    seen = set()
    for match in re.findall(r"```(?:bash|sh|shell|console)?\s*\n(.*?)```", content or "", re.DOTALL):
        for line in match.splitlines():
            c = line.strip()
            if c.startswith("$ "):
                c = c[2:].strip()
            if not c or c.startswith("#"):
                continue
            aid = COMMAND_INDEX.get(c)
            if aid and aid not in seen:
                a = SAFE_ACTIONS[aid]
                seen.add(aid)
                actions.append({
                    "action_id": aid,
                    "type": a["type"],
                    "command": a["command"],
                    "purpose": a["label"],
                    "risk": a["risk"],
                })
    return actions[:6]


DEFAULT_SYSTEM_PROMPT = (
    "You are the optional LuminaOS desktop assistant. Be concise, practical and honest. "
    "You cannot run commands yourself: you may only SUGGEST read-only diagnostic commands from this exact list, "
    "each on its own line inside a fenced bash code block: free -m, df -h /, uptime, hostnamectl, "
    "ps -eo pid,comm,%cpu,%mem --sort=-%cpu, apt list --upgradable. "
    "Never suggest sudo, rm, package removal, or shell chaining. "
    "Every suggestion is shown to the user and runs only if the user explicitly clicks Execute. "
    "Core LuminaOS features never require you. Never claim an action already ran when it has not."
)


def chat(data):
    data = data if isinstance(data, dict) else {}
    key, _storage = get_api_key()
    if not key:
        return 200, {
            "ok": False,
            "needs_api_key": True,
            "error": "A Nous Portal API key is required for cloud chat. Set one with the Setup button, or use the offline local checks.",
            "message": {"role": "assistant", "content": ""},
            "actions": [],
        }

    raw_msgs = data.get("messages")
    if not isinstance(raw_msgs, list) or not raw_msgs:
        return 400, {"ok": False, "error": "messages must be a non-empty list of at most 60 messages"}
    if len(raw_msgs) > MAX_CHAT_MESSAGES:
        raw_msgs = raw_msgs[-MAX_CHAT_MESSAGES:]
    cleaned = []
    for m in raw_msgs:
        if not isinstance(m, dict):
            return 400, {"ok": False, "error": "Each message must be an object"}
        role = m.get("role")
        content = m.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            return 400, {"ok": False, "error": "Messages must have role 'user' or 'assistant' and text content"}
        cleaned.append({"role": role, "content": content[:16000]})

    # Keep most recent messages within the character budget.
    while sum(len(m["content"]) for m in cleaned) > MAX_CHAT_CHARS and len(cleaned) > 1:
        cleaned.pop(0)

    model = str(data.get("model") or "").strip()
    if not model or not _MODEL_RE.match(model):
        # Pick the first provider model for the account instead of a made-up default.
        lm = list_models()
        models = lm.get("models") or []
        if models:
            model = models[0]["id"]
        else:
            err = lm.get("error") or "Could not determine a model for your account. Check your API key and connection, then refresh models."
            return 200, {"ok": False, "error": err,
                         "message": {"role": "assistant", "content": ""}, "actions": []}

    # Always use the server-side system prompt: a client-supplied "system"
    # string is ignored so a page cannot replace the assistant's policy.
    sys_final = DEFAULT_SYSTEM_PROMPT + ("\n\nSafety policy: never claim to have executed actions yourself; only suggest exact "
                                         "allowlisted read-only commands; the user must click Execute for each one.")

    payload = {
        "model": model,
        "messages": [{"role": "system", "content": sys_final}] + cleaned,
        "temperature": 0.5,
        "max_tokens": 2048,
        "stream": False,
    }

    def _complete():
        req = Request("%s/chat/completions" % NOUS_API_BASE,
                      data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json",
                               "Authorization": "Bearer %s" % key,
                               "User-Agent": "LuminaOS-AI/1.1"},
                      method="POST")
        with urlopen(req, timeout=AI_CHAT_TIMEOUT) as resp:
            raw = resp.read(4 * 1024 * 1024)
        return json.loads(raw.decode("utf-8", "replace"))

    try:
        result = _run_ai_request(_complete, AI_CHAT_TIMEOUT)
        choices = result.get("choices") or []
        content = ""
        if choices and isinstance(choices[0], dict):
            content = str((choices[0].get("message") or {}).get("content") or "")
        if not content:
            return 200, {"ok": False, "error": "The model returned an empty response. Try again or pick another model.",
                         "message": {"role": "assistant", "content": ""}, "actions": []}
        # Update status cache with positive verification.
        _status_cache.update(t=time.time(), key_id=key[-8:], ok=True)
        content = content.replace(key, "[redacted]")
        return 200, {
            "ok": True,
            "message": {"role": "assistant", "content": content},
            "usage": result.get("usage") if isinstance(result.get("usage"), dict) else {},
            "model": model,
            "actions": extract_actions(content),
        }
    except AIRequestTimeout:
        msg = ("The AI request timed out after %g seconds. The model did not respond in time; "
               "try again or pick another model." % AI_CHAT_TIMEOUT)
        return 200, {"ok": False, "timeout": True, "error": msg,
                     "message": {"role": "assistant", "content": msg}, "actions": []}
    except AIRequestBusy:
        msg = "The AI service is busy with other requests. Wait a moment and try again."
        return 200, {"ok": False, "busy": True, "error": msg,
                     "message": {"role": "assistant", "content": msg}, "actions": []}
    except HTTPError as e:
        body = ""
        try:
            body = e.read(2048).decode("utf-8", "replace")
        except Exception:
            pass
        if key:
            body = body.replace(key, "[redacted]")
        if e.code in (401, 403):
            msg = "Nous Portal rejected your API key (HTTP %d). Check the key in Setup; you can also remove or replace it there." % e.code
        elif e.code == 429:
            msg = "Nous Portal rate limit reached (HTTP 429). Wait a moment and try again."
        else:
            msg = "Nous Portal returned an error (HTTP %d)." % e.code
        return 200, {"ok": False, "upstream_status": e.code, "error": msg,
                     "detail": body[:400], "message": {"role": "assistant", "content": msg}, "actions": []}
    except (TimeoutError, socket.timeout):
        msg = "The AI request timed out. The model did not respond in time; try again or pick another model."
        return 200, {"ok": False, "timeout": True, "error": msg,
                     "message": {"role": "assistant", "content": msg}, "actions": []}
    except Exception as e:
        if isinstance(e, URLError) and isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout)):
            msg = "The AI request timed out. The model did not respond in time; try again or pick another model."
            return 200, {"ok": False, "timeout": True, "error": msg,
                         "message": {"role": "assistant", "content": msg}, "actions": []}
        return 200, {"ok": False, "error": "Could not reach Nous Portal: %s. Check your internet connection." % str(e)[:160],
                     "message": {"role": "assistant", "content": ""}, "actions": []}


# ---------------------------------------------------------------- optional standalone HTTP server
# Only used when someone explicitly runs /usr/libexec/lumina/lumina-ai-service by hand.
# Normal LuminaOS never runs this: api.py serves /api/ai/* in-process.
class AIHandler(BaseHTTPRequestHandler):
    server_version = "LuminaAI/1.1"
    token_getter = None  # callable returning expected session token
    stats_fn = None
    security_status_fn = None

    def log_message(self, fmt, *args):
        # Never log request bodies (may contain API keys or chat).
        pass

    def _send(self, code, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Deliberately NO Access-Control-Allow-Origin header: browsers must never
        # be able to call or read this endpoint cross-origin.
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    def _authorized(self):
        expected = self.token_getter() if callable(self.token_getter) else None
        if not expected:
            return False
        # Host must be loopback (DNS-rebinding defence).
        host = (self.headers.get("Host") or "").split(":")[0].strip().lower()
        if host not in ("127.0.0.1", "localhost"):
            return False
        if (self.headers.get("Origin") or ""):
            return False  # refuse all browser-originated requests outright
        provided = (self.headers.get("X-Lumina-Token") or "").strip()
        return bool(provided) and hmac.compare_digest(provided, expected)

    def do_GET(self):
        if not self._authorized():
            return self._send(401, {"ok": False, "error": "authentication required"})
        path = self.path.split("?", 1)[0]
        if path == "/api/ai/status":
            return self._send(200, status())
        if path == "/api/ai/config":
            return self._send(200, get_config())
        if path == "/api/ai/models":
            code, data = 200, list_models()
            if data.get("status"):
                code = int(data.pop("status"))
            return self._send(code, data)
        return self._send(404, {"ok": False, "error": "Not found"})

    def do_POST(self):
        if not self._authorized():
            return self._send(401, {"ok": False, "error": "authentication required"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._send(400, {"ok": False, "error": "Invalid Content-Length"})
        if n < 0 or n > MAX_BODY_BYTES:
            return self._send(413, {"ok": False, "error": "Request body too large"})
        raw = self.rfile.read(n) if n else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError
        except Exception:
            return self._send(400, {"ok": False, "error": "Invalid JSON body"})
        path = self.path.split("?", 1)[0]
        if path == "/api/ai/chat":
            code, out = chat(data)
        elif path == "/api/ai/execute":
            code, out = execute(data, self.stats_fn, self.security_status_fn)
        elif path == "/api/ai/config":
            code, out = set_config(data)
        else:
            code, out = 404, {"ok": False, "error": "Not found"}
        return self._send(code, out)


def run_server(port=7701, token_getter=None, stats_fn=None, security_status_fn=None):
    """Run an explicit standalone user-session server (refuses root)."""
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
        raise SystemExit("Refusing to run lumina-ai-service as root. Run it as your desktop user, "
                         "or use the built-in AI endpoints served by the main LuminaOS API.")
    if token_getter is None:
        def token_getter():
            p = os.path.join(os.path.expanduser("~"), ".cache", "lumina", "api-token")
            try:
                with open(p, encoding="utf-8") as f:
                    return f.read().strip() or None
            except OSError:
                return None
    AIHandler.token_getter = token_getter
    AIHandler.stats_fn = stats_fn
    AIHandler.security_status_fn = security_status_fn
    port = int(port)
    srv = ThreadingHTTPServer(("127.0.0.1", port), AIHandler)
    srv.daemon_threads = True
    print("Lumina AI standalone user service listening on 127.0.0.1:%d (token required)" % srv.server_address[1], flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return srv
