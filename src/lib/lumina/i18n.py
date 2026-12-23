"""Localization catalogue loader (English + Urdu, RTL-aware).

Master Plan section 41 / Assessment section 16.2: build translation
infrastructure early; RTL layout, fonts and mixed-direction text are
architecture decisions, not a final coat of paint.
"""
from __future__ import annotations

import glob
import json
import os

DEFAULT_LANG = "en"
SUPPORTED = ("en", "ur")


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
    except Exception:
        pass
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
