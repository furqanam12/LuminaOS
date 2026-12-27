"""Lumina Lens — local, deterministic universal search and actions.

Master Plan section 31 / Assessment section 18.2:
- Local first: search applications, settings, files (respecting permissions and
  excluded directories), recent documents, calculator and system actions.
- Privacy built in: no background content indexing by default, no search
  history by default, excluded directories honoured, history can be cleared.
- Safe calculator via AST whitelist — never eval()/exec() on user input.
- Online search, if ever added, must be a separate optional capability.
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
    if re.fullmatch(r"[0-9.+\-*/%()^ \t.a-zA-Z_,]+", q) and any(c.isdigit() for c in q) and any(c in "+-*/%^" for c in q):
        ok, val = safe_calculate(q)
        if ok:
            return f"{q} = {val:g}"
    return None


def _excluded_paths(settings, home):
    extras = settings.get("lensExcludedDirs") if isinstance(settings.get("lensExcludedDirs"), list) else []
    out = []
    for p in list(DEFAULT_EXCLUDED) + [str(x) for x in extras]:
        p = p.strip()
        if not p:
            continue
        if p.startswith("~"):
            resolved = os.path.join(home, p[1:].lstrip("/\\"))
        elif os.path.isabs(p) or "/" in p or "\\" in p:
            resolved = os.path.expanduser(p)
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


def _scan_files(q, home, excluded, max_results=12, content_indexing=False):
    """Bounded, permission-respecting filename search (no background indexing)."""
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


def status(settings=None, conf=None):
    settings = settings if isinstance(settings, dict) else {}
    excluded = settings.get("lensExcludedDirs")
    if not isinstance(excluded, list):
        excluded = list(DEFAULT_EXCLUDED)
    return {
        "ok": True,
        "localFirst": True,
        "onlineSearch": "Not configured (separate, optional capability; never required for local actions)",
        "searchHistory": bool(settings.get("lensHistory", False)),
        "contentIndexing": bool(settings.get("lensContentIndexing", False)),
        "excludedDirs": list(excluded),
        "privacyNote": ("Queries are not saved and no background content indexing runs by default. "
                        "File permissions are respected; other users' documents are never indexed."),
    }


def query(q, home=None, settings=None, recent_fn=None, catalog_fn=None, apps_fn=None, conf=None):
    """Run a local deterministic Lens query."""
    home = home or os.path.expanduser("~")
    settings = settings if isinstance(settings, dict) else {}
    q = str(q or "").strip()[:MAX_QUERY_LEN]
    if not q:
        return {"ok": True, "query": "", "results": [], "privacy": status(settings, conf)}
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

    # Recent documents & files (only when content indexing / file search enabled)
    results.extend(_recent_files(q, home, recent_fn))
    if settings.get("lensFileSearch", True):
        files, scanned = _scan_files(q, home, excluded)
        results.extend(files)
    else:
        scanned = 0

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
    return {
        "ok": True, "query": q, "results": results,
        "scannedFiles": scanned,
        "privacy": status(settings, conf),
        "note": "Local deterministic results. Online search is separate and optional.",
    }
