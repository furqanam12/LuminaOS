"""Lumina Lens — local, deterministic universal search and actions.

Master Plan section 31 / Assessment section 18.2:
- Local first: search applications, settings, files (respecting permissions and
  excluded directories), recent documents, calculator and system actions.
- Privacy built in: search history and content indexing are off by default and
  only run when switched on; excluded directories are honoured; saved history
  can be cleared.
- Safe calculator via AST whitelist — never eval()/exec() on user input.
"""
from __future__ import annotations

import ast
import json
import math
import os
import re
import sys
import threading
import time

DEFAULT_EXCLUDED = ("~/.cache", "~/.local/share/Trash", ".git", "node_modules", "__pycache__")
MAX_RESULTS = 40
MAX_FILE_SCAN = 4000
MAX_QUERY_LEN = 256
MAX_HISTORY = 50
HISTORY_FILE = "lens-history.json"
MAX_CONTENT_FILES = 300
MAX_CONTENT_BYTES = 64 * 1024
MAX_CONTENT_TOTAL = 2 * 1024 * 1024
CONTENT_INDEX_TTL = 60.0


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[lens] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass

SETTINGS_ACTIONS = [
    ("Change wallpaper", "Open personalisation → Background", "settings", {"page": "walls"}, "wallpaper background picture theme"),
    ("Switch to dark mode", "Set theme to dark", "settings", {"page": "personalisation", "patch": {"theme": "dark"}}, "dark mode theme"),
    ("Switch to light mode", "Set theme to light", "settings", {"page": "personalisation", "patch": {"theme": "light"}}, "light mode theme"),
    ("Open Bluetooth settings", "Manage Bluetooth devices", "settings", {"page": "bluetooth"}, "bluetooth devices pair"),
    ("Show storage usage", "Open Settings → Storage", "settings", {"page": "storage"}, "storage disk space usage"),
    ("Show battery information", "Open Power & battery", "settings", {"page": "power"}, "battery power charge"),
    ("Open Privacy Centre", "Review stored traces and controls", "settings", {"page": "privacy"}, "privacy permissions history"),
    ("Open Security Centre", "View verified security checks", "settings", {"page": "security"}, "security firewall encryption"),
    ("Data Saver settings", "Control metered and optional downloads", "settings", {"page": "data-saver"}, "data saver bandwidth metered"),
    ("Lumina Rescue", "Repair desktop, session, packages and data", "app", {"id": "rescue"}, "rescue recovery repair"),
    ("Update Centre", "Check and install system updates", "app", {"id": "updates"}, "updates security"),
]

SYSTEM_ACTIONS = [
    ("Open Downloads", "Open ~/Downloads in Files", "files", {"path": "~/Downloads"}, "downloads folder"),
    ("Open Documents", "Open ~/Documents in Files", "files", {"path": "~/Documents"}, "documents folder"),
    ("Find recent PDF files", "Search recent documents for .pdf", "recent", {"ext": ".pdf"}, "recent pdf documents"),
    ("Find screenshots", "Open ~/Pictures/Screenshots", "files", {"path": "~/Pictures/Screenshots"}, "screenshots pictures"),
    ("Open Study Space", "Activate the Study workspace profile", "space", {"id": "study"}, "study space workspace"),
    ("Open Development Space", "Activate the Development workspace profile", "space", {"id": "development"}, "dev development space"),
    ("Show running processes", "Open Task Manager", "app", {"id": "taskmgr"}, "processes cpu task manager"),
    ("Open terminal", "Launch a Linux terminal", "app", {"id": "terminal"}, "terminal shell console"),
]

_UNITS = {
    "length": {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "ft": 0.3048, "mi": 1609.344},
    "mass": {"g": 1.0, "kg": 1000.0, "oz": 28.3495, "lb": 453.592},
    "data": {"b": 1.0, "kb": 1000.0, "mb": 1e6, "gb": 1e9, "tb": 1e12, "kib": 1024.0, "mib": 1024**2, "gib": 1024**3},
    "time": {"s": 1.0, "min": 60.0, "h": 3600.0, "d": 86400.0},
}

_SAFE_FUNCS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log, "log10": math.log10, "abs": abs, "round": round,
    "pow": pow, "min": min, "max": max, "floor": math.floor, "ceil": math.ceil,
}
_SAFE_CONSTS = {"pi": math.pi, "e": math.e}


def safe_calculate(expression):
    """Evaluate arithmetic using an AST whitelist. Returns (ok, value_or_error)."""
    expr = str(expression or "").strip()
    if not expr or len(expr) > 160:
        return False, "Empty or too long"
    allowed_chars = set("0123456789.+-*/%() ,^abcdefghijklmnopqrstuvwxyz")
    if any(c not in allowed_chars for c in expr.lower()):
        return False, "Unsupported characters"
    expr = expr.replace("^", "**")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return False, "Invalid expression"
    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id.lower() in _SAFE_CONSTS:
            return _SAFE_CONSTS[node.id.lower()]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = walk(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp):
            a, b = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add): return a + b
            if isinstance(node.op, ast.Sub): return a - b
            if isinstance(node.op, ast.Mult): return a * b
            if isinstance(node.op, ast.Div): return a / b if b else float("nan")
            if isinstance(node.op, ast.FloorDiv): return a // b if b else float("nan")
            if isinstance(node.op, ast.Mod): return a % b if b else float("nan")
            if isinstance(node.op, ast.Pow):
                if abs(b) > 64 or abs(a) > 1e12:
                    raise ValueError("Exponent too large")
                return a ** b
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id.lower() in _SAFE_FUNCS:
            args = [walk(x) for x in node.args]
            if len(args) > 3:
                raise ValueError("Too many arguments")
            return _SAFE_FUNCS[node.func.id.lower()](*args)
        raise ValueError("Unsupported expression")
    try:
        val = walk(tree)
        if not isinstance(val, (int, float)) or math.isnan(val) or math.isinf(val):
            return False, "Result is not a finite number"
        return True, round(float(val), 8)
    except Exception as e:
        return False, str(e)[:120]


def _convert_units(q):
    """Parse simple '125 x 16' arithmetic or '10 km to mi' conversions."""
    m = re.match(r"^\s*(-?[\d.]+)\s*([a-zA-Z/]+)\s+(?:to|in|as)\s+([a-zA-Z/]+)\s*$", q, re.I)
    if m:
        try:
            val = float(m.group(1))
        except ValueError:
            return None
        a, b = m.group(2).lower(), m.group(3).lower()
        for group in _UNITS.values():
            if a in group and b in group:
                result = val * group[a] / group[b]
                return f"{val:g} {m.group(2)} = {result:.5g} {m.group(3)}"
    expr = re.sub(r"(?<=[\d.)])\s*[x×]\s*(?=[\d.(])", "*", q, flags=re.I)
    if re.fullmatch(r"[0-9.+\-*/%()^ \t.a-zA-Z_,]+", expr) and any(c.isdigit() for c in expr) and any(c in "+-*/%^" for c in expr):
        ok, val = safe_calculate(expr)
        if ok:
            return f"{q} = {val:g}"
    return None


def _excluded_paths(settings, home):
    raw = settings.get("lensExcludedDirs") if isinstance(settings, dict) else None
    entries = raw if isinstance(raw, list) else list(DEFAULT_EXCLUDED)
    out = []
    for p in entries:
        p = str(p).strip()
        if not p:
            continue
        if p.startswith("~"):
            resolved = os.path.join(home, p[1:].lstrip("/\\"))
        elif os.path.isabs(p):
            resolved = p
        elif "/" in p or "\\" in p:
            # Relative paths such as "Documents/Private" are relative to home.
            resolved = os.path.join(home, p)
        else:
            # Bare directory names (".git", "node_modules") match at any depth.
            out.append(p)
            continue
        out.append(os.path.abspath(resolved))
    return out


def _is_excluded(path, excluded):
    rp = os.path.abspath(path)
    parts = rp.split(os.sep)
    for e in excluded:
        if not e:
            continue
        if os.path.isabs(e) or os.sep in e or "/" in e:
            if rp == e or rp.startswith(e + os.sep):
                return True
        elif e in parts:
            return True
    return False


def _history_path(cache_dir):
    return os.path.join(cache_dir, HISTORY_FILE)


def load_history(cache_dir):
    """Return the saved Lens queries, newest first (empty when none)."""
    if not cache_dir:
        return []
    try:
        with open(_history_path(cache_dir), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [x.strip()[:MAX_QUERY_LEN] for x in data if isinstance(x, str) and x.strip()][:MAX_HISTORY]


def record_history(cache_dir, q):
    """Save one query when search history is on; returns the saved list."""
    q = str(q or "").strip()[:MAX_QUERY_LEN]
    if not cache_dir or not q:
        return load_history(cache_dir)
    items = load_history(cache_dir)
    if items and q.startswith(items[0]):
        # Typing in the search overlay saves each prefix; keep only the final query.
        items[0] = q
    else:
        items = [x for x in items if x != q]
        items.insert(0, q)
    items = items[:MAX_HISTORY]
    path = _history_path(cache_dir)
    try:
        os.makedirs(cache_dir, exist_ok=True)
        tmp = "%s.tmp-%d" % (path, os.getpid())
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(items, f)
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
    except OSError as e:
        _log("could not save search history", e)
    return items


def clear_history(cache_dir):
    """Delete the saved search history; True when a file was removed."""
    if not cache_dir:
        return False
    path = _history_path(cache_dir)
    try:
        if os.path.exists(path):
            os.unlink(path)
            return True
    except OSError as e:
        _log("could not clear search history", e)
    return False


_FILE_INDEX = {"key": None, "t": 0.0, "items": None}
_FILE_INDEX_TTL = 10.0
_FILE_INDEX_LOCK = threading.Lock()


def _file_index(home, excluded):
    """Bounded listing of the user folders, cached for a few seconds.

    Walking Desktop/Documents/Downloads/... on every search keystroke was the
    slowest part of /api/lens/search; the walk runs once per TTL and each
    query filters the cached names in memory instead.
    """
    key = (os.path.abspath(home), tuple(sorted(excluded)))
    cache = _FILE_INDEX
    now = time.time()
    with _FILE_INDEX_LOCK:
        if cache.get("items") is not None and cache.get("key") == key and now - cache.get("t", 0) < _FILE_INDEX_TTL:
            return cache["items"]
    roots = [os.path.join(home, d) for d in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos")
             if os.path.isdir(os.path.join(home, d))]
    items = []
    scanned = 0
    for root in roots:
        if _is_excluded(root, excluded):
            continue
        for dp, dn, fn in os.walk(root, topdown=True, followlinks=False):
            dn[:] = [d for d in dn if not _is_excluded(os.path.join(dp, d), excluded)]
            for name in fn:
                scanned += 1
                if scanned > MAX_FILE_SCAN:
                    break
                items.append((name, name.lower(), os.path.relpath(dp, home), os.path.join(dp, name)))
            if scanned > MAX_FILE_SCAN:
                break
    with _FILE_INDEX_LOCK:
        cache.update(key=key, t=now, items=items)
    return items


def _scan_files(q, home, excluded, max_results=12):
    """Bounded, permission-respecting filename search."""
    out = []
    qq = q.lower()
    items = _file_index(home, excluded)
    for name, low, rel, path in items:
        if len(out) >= max_results:
            break
        if qq in low:
            out.append({"kind": "file", "title": name, "subtitle": rel,
                        "action": "open", "payload": {"path": path}})
    return out, min(len(items), MAX_FILE_SCAN)


_CONTENT_INDEX = {"key": None, "t": 0.0, "items": None}
_CONTENT_INDEX_LOCK = threading.Lock()


def _content_index(home, excluded, force=False):
    """Bounded in-memory index of text file contents in the user folders."""
    key = (os.path.abspath(home), tuple(sorted(excluded)))
    now = time.time()
    with _CONTENT_INDEX_LOCK:
        cache = _CONTENT_INDEX
        if (not force and cache.get("items") is not None and cache.get("key") == key
                and now - cache.get("t", 0) < CONTENT_INDEX_TTL):
            return cache["items"]
    items = []
    total = 0
    for name, low, rel, path in _file_index(home, excluded):
        if len(items) >= MAX_CONTENT_FILES or total >= MAX_CONTENT_TOTAL:
            break
        try:
            if os.path.getsize(path) > MAX_CONTENT_BYTES:
                continue
            with open(path, "rb") as f:
                data = f.read(MAX_CONTENT_BYTES + 1)
        except OSError:
            continue
        if len(data) > MAX_CONTENT_BYTES or b"\x00" in data:
            continue
        text = data.decode("utf-8", "ignore")
        if not text.strip():
            continue
        total += len(text)
        items.append((name, low, rel, path, text.lower(), text))
    with _CONTENT_INDEX_LOCK:
        _CONTENT_INDEX.update(key=key, t=now, items=items)
    return items


def drop_content_index():
    """Forget the in-memory content index (used when indexing is switched off)."""
    with _CONTENT_INDEX_LOCK:
        _CONTENT_INDEX.update(key=None, t=0.0, items=None)


def refresh_content_index(settings, home=None):
    """Rebuild the content index when enabled (called by the background indexer)."""
    home = home or os.path.expanduser("~")
    settings = settings if isinstance(settings, dict) else {}
    if not settings.get("lensContentIndexing"):
        drop_content_index()
        return 0
    return len(_content_index(home, _excluded_paths(settings, home), force=True))


def _scan_content(q, home, excluded, max_results=8):
    """Search the content index for text matches; returns (results, indexed)."""
    qq = q.lower().strip()
    items = _content_index(home, excluded)
    if len(qq) < 2:
        return [], len(items)
    out = []
    for name, low, rel, path, text_low, text in items:
        if len(out) >= max_results:
            break
        if qq not in text_low:
            continue
        snippet = ""
        for line in text.splitlines():
            if qq in line.lower():
                snippet = line.strip()
                break
        if len(snippet) > 90:
            snippet = snippet[:87].rstrip() + "..."
        out.append({"kind": "content", "title": name,
                    "subtitle": (rel + " — " + snippet) if snippet else rel,
                    "action": "open", "payload": {"path": path}, "score": 40})
    return out, len(items)


def _recent_files(q, home, recent_fn=None):
    if recent_fn is None:
        return []
    try:
        items = recent_fn(30) or []
    except Exception as e:
        _log("recent-documents lookup failed during Lens search", e)
        return []
    if not isinstance(items, list):
        return []
    qq = q.lower()
    return [{"kind": "recent", "title": i.get("name") or os.path.basename(i.get("path", "")),
             "subtitle": "Recent document", "action": "open", "payload": {"path": i.get("path")}}
            for i in items if qq in str(i.get("name") or "").lower()][:8]


def status(settings=None, conf=None, cache_dir=None):
    settings = settings if isinstance(settings, dict) else {}
    excluded = settings.get("lensExcludedDirs")
    if not isinstance(excluded, list):
        excluded = list(DEFAULT_EXCLUDED)
    excluded = [str(x).strip() for x in excluded if str(x).strip()]
    return {
        "ok": True,
        "localFirst": True,
        "searchHistory": bool(settings.get("lensHistory", False)),
        "contentIndexing": bool(settings.get("lensContentIndexing", False)),
        "excludedDirs": excluded,
        "historyCount": len(load_history(cache_dir)),
    }


def query(q, home=None, settings=None, recent_fn=None, catalog_fn=None, apps_fn=None, conf=None, history_dir=None):
    """Run a local deterministic Lens query."""
    home = home or os.path.expanduser("~")
    settings = settings if isinstance(settings, dict) else {}
    q = str(q or "").strip()[:MAX_QUERY_LEN]
    if not q:
        return {"ok": True, "query": "", "results": [],
                "privacy": status(settings, conf, cache_dir=history_dir)}
    ql = q.lower()
    excluded = _excluded_paths(settings, home)
    results = []

    # Calculator / unit conversion first (exact, deterministic)
    calc = _convert_units(q)
    if calc:
        results.append({"kind": "calculate", "title": calc, "subtitle": "Local calculation / conversion",
                        "action": "copy", "payload": {"text": calc.split(" = ")[-1]}, "score": 100})

    # System actions & settings
    for title, sub, kind, payload, keywords in SYSTEM_ACTIONS + SETTINGS_ACTIONS:
        hay = (title + " " + keywords).lower()
        if ql in hay or all(tok in hay for tok in ql.split()):
            results.append({"kind": "action", "title": title, "subtitle": sub,
                            "action": kind, "payload": payload, "score": 90 - len(title) // 10})

    # Applications
    if apps_fn:
        try:
            apps = apps_fn() or []
        except Exception as e:
            _log("application list lookup failed during Lens search", e)
            apps = []
        if isinstance(apps, list):
            for app in apps[:300]:
                if not isinstance(app, dict):
                    continue
                nm = str(app.get("name") or app.get("id") or "")
                if ql in nm.lower() or ql in str(app.get("keywords") or "").lower():
                    results.append({"kind": "app", "title": nm, "subtitle": app.get("comment") or "Application",
                                    "action": "launch", "payload": {"id": app.get("id") or app.get("desktop")}, "score": 80})

    # Recent documents, then files in the user folders (filename search switch)
    results.extend(_recent_files(q, home, recent_fn))
    scanned = 0
    if settings.get("lensFileSearch", True):
        files, scanned = _scan_files(q, home, excluded)
        results.extend(files)

    # File contents (only when content indexing is enabled)
    indexed = 0
    if settings.get("lensContentIndexing", False):
        content, indexed = _scan_content(q, home, excluded)
        seen_paths = {r.get("payload", {}).get("path") for r in results if r.get("kind") in ("file", "recent")}
        results.extend([r for r in content if r.get("payload", {}).get("path") not in seen_paths])
    else:
        drop_content_index()

    # Store catalogue if supplied (local metadata search)
    if catalog_fn and not settings.get("dataSaver", False):
        try:
            cat = catalog_fn() or {}
            for a in (cat.get("apps") or []):
                if not isinstance(a, dict):
                    continue
                if ql in str(a.get("name") or "").lower() and len(results) < MAX_RESULTS:
                    results.append({"kind": "store", "title": a.get("name"), "subtitle": "Lumina Store",
                                    "action": "store", "payload": {"id": a.get("id")}, "score": 60})
        except Exception as e:
            _log("store catalogue lookup failed during Lens search", e)

    # Stable deterministic ordering
    results.sort(key=lambda r: (-r.get("score", 50), r.get("title", "").lower()))
    results = results[:MAX_RESULTS]
    if history_dir and settings.get("lensHistory"):
        record_history(history_dir, q)
    return {
        "ok": True, "query": q, "results": results,
        "scannedFiles": scanned,
        "indexedFiles": indexed,
        "privacy": status(settings, conf, cache_dir=history_dir),
    }
