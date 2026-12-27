"""Localization catalogue loader (English + Urdu, RTL-aware).

Master Plan section 41 / Assessment section 16.2: build translation
infrastructure early; RTL layout, fonts and mixed-direction text are
architecture decisions, not a final coat of paint.
"""
from __future__ import annotations

import glob
import json
import os
import sys
import threading

DEFAULT_LANG = "en"
SUPPORTED = ("en", "ur")


def _log(context, exc=None):
    """Record a swallowed failure on stderr (captured in the shell log)."""
    try:
        detail = ""
        if exc is not None:
            detail = ": %s: %s" % (type(exc).__name__, str(exc)[:300])
        sys.stderr.write("[i18n] %s%s\n" % (context, detail))
        sys.stderr.flush()
    except Exception:
        pass


def catalog_dir():
    return os.path.join(os.environ.get("LUMINA_ROOT", "/usr/share/lumina"), "data", "i18n")


def load(lang=DEFAULT_LANG, base=None):
    base = base or catalog_dir()
    if lang not in SUPPORTED:
        lang = DEFAULT_LANG
    path = os.path.join(base, lang + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
        _log("translation catalogue is not a JSON object: %s" % path)
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        _log("could not read translation catalogue %s" % path, e)
    return {}


def bundle(base=None):
    """Return {lang: {key: text}} for all installed catalogues."""
    base = base or catalog_dir()
    out = {}
    for lang in SUPPORTED:
        out[lang] = load(lang, base)
    return out


def validate(base=None):
    """Check that every supported language has the same keys as English."""
    base = base or catalog_dir()
    en = set(load("en", base).keys())
    report = {"ok": True, "languages": {}, "missing": {}, "extra": {}}
    for lang in SUPPORTED:
        keys = set(load(lang, base).keys())
        report["languages"][lang] = {"count": len(keys), "rtl": (lang == "ur")}
        report["missing"][lang] = sorted(en - keys)
        report["extra"][lang] = sorted(keys - en)
        if report["missing"][lang] or report["extra"][lang]:
            report["ok"] = False
    return report


def rtl(lang):
    return lang == "ur"


_CACHE = {}
_CACHE_LOCK = threading.Lock()


def _load_cached(lang, base=None):
    """Load a catalogue once per (base, lang) and reload when the file changes."""
    base = base or catalog_dir()
    if lang not in SUPPORTED:
        lang = DEFAULT_LANG
    path = os.path.join(base, lang + ".json")
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    key = (path, mtime)
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    if hit is not None:
        return hit
    data = load(lang, base)
    with _CACHE_LOCK:
        # Keep only the newest entry per catalogue path so edits do not grow the cache.
        for old_key in [k for k in _CACHE if k[0] == path and k != key]:
            _CACHE.pop(old_key, None)
        _CACHE[key] = data
    return data


def translate(lang, key, default=None, vars=None, base=None):
    """Look up key in the catalogue for lang and fill {placeholders}.

    Falls back to the English catalogue, then to default (or the key itself),
    so backend strings never disappear when a translation is missing.
    """
    if lang not in SUPPORTED:
        lang = DEFAULT_LANG
    cat = _load_cached(lang, base)
    s = cat.get(key)
    if s is None and lang != DEFAULT_LANG:
        s = _load_cached(DEFAULT_LANG, base).get(key)
    if s is None:
        s = default if default is not None else key
    if not isinstance(s, str):
        s = str(s)
    if isinstance(vars, dict):
        for k, v in vars.items():
            s = s.replace("{" + str(k) + "}", str(v))
    return s
