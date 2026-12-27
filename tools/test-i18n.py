#!/usr/bin/env python3
"""Backend i18n tests: server-side catalogue, Store/Security/Privacy/notification
strings, settings search index and the language cache.

Pure stdlib; runs on Windows and Linux.
"""
import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"
API_PATH = LIB / "api.py"
API_SRC = API_PATH.read_text(encoding="utf-8")
SETTINGS_HTML = (ROOT / "src/ui/apps/settings.html").read_text(encoding="utf-8")
EN = json.loads((ROOT / "src/data/i18n/en.json").read_text(encoding="utf-8"))
UR = json.loads((ROOT / "src/data/i18n/ur.json").read_text(encoding="utf-8"))
STORE = json.loads((ROOT / "src/data/store.json").read_text(encoding="utf-8"))


def load_lib(name):
    spec = importlib.util.spec_from_file_location(name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_i18n():
    """i18n.py pointed at the source-tree catalogues (installed path is /usr/share/lumina)."""
    mod = load_lib("i18n")
    mod.catalog_dir = lambda: str(ROOT / "src/data/i18n")
    mod._CACHE.clear()
    return mod


def api_namespace(names, extra=None):
    """Extract selected top-level functions/assignments from api.py and run them
    in a small namespace (same approach as tools/test-features.py)."""
    tree = ast.parse(API_SRC, filename=str(API_PATH))
    body = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in names:
            body.append(n)
        elif isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in names for t in n.targets):
            body.append(n)
    ns = {"os": os, "re": re, "json": json, "time": time, "glob": __import__("glob")}
    ns.update(extra or {})
    exec(compile(ast.Module(body=body, type_ignores=[]), str(API_PATH), "exec"), ns)
    return ns


class CatalogueTests(unittest.TestCase):
    def test_en_ur_parity_and_placeholders(self):
        self.assertEqual(set(EN), set(UR))
        self.assertGreaterEqual(len(EN), 2300)
        for k in EN:
            self.assertTrue(EN[k].strip(), "empty English for " + k)
            self.assertTrue(UR[k].strip(), "empty Urdu for " + k)
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", EN[k])),
                             sorted(re.findall(r"\{(\w+)\}", UR[k])),
                             "placeholder mismatch for " + k)
        same = [k for k in EN if EN[k] == UR[k]]
        self.assertLess(len(same), len(EN) * 0.05, "too many untranslated keys: %s" % same[:10])

    def test_translate_helper(self):
        mod = load_i18n()
        base = str(ROOT / "src/data/i18n")
        self.assertEqual(mod.translate("en", "welcome", base=base), "Welcome")
        self.assertEqual(mod.translate("ur", "welcome", base=base), "خوش آمدید")
        # Unknown language falls back to English.
        self.assertEqual(mod.translate("xx", "welcome", base=base), "Welcome")
        # Missing key falls back to the supplied default, then the key itself.
        self.assertEqual(mod.translate("ur", "no.such.key", "Fallback", base=base), "Fallback")
        self.assertEqual(mod.translate("ur", "no.such.key", base=base), "no.such.key")
        # Placeholders are filled from vars.
        self.assertEqual(mod.translate("en", "notif.backend.store.installed.title", base=base,
                                       vars={"names": "Firefox"}), "Firefox installed")
        self.assertIn("Firefox", mod.translate("ur", "notif.backend.store.installed.title", base=base,
                                               vars={"names": "Firefox"}))
        self.assertNotEqual(mod.translate("ur", "notif.backend.store.installed.title", base=base,
                                          vars={"names": "Firefox"}),
                            "Firefox installed")

    def test_translate_falls_back_to_english_when_urdu_key_missing(self):
        mod = load_i18n()
        with tempfile.TemporaryDirectory(prefix="lumina-i18n-fallback-") as tmp:
            with open(os.path.join(tmp, "en.json"), "w", encoding="utf-8") as f:
                json.dump({"k": "Hello {name}"}, f)
            with open(os.path.join(tmp, "ur.json"), "w", encoding="utf-8") as f:
                json.dump({}, f)
            self.assertEqual(mod.translate("ur", "k", vars={"name": "A"}, base=tmp), "Hello A")
            self.assertEqual(mod.translate("ur", "missing", "Def", base=tmp), "Def")
            self.assertEqual(mod.translate("ur", "missing", base=tmp), "missing")

    def test_validate_reports_missing_and_extra_keys(self):
        mod = load_i18n()
        with tempfile.TemporaryDirectory(prefix="lumina-i18n-validate-") as tmp:
            with open(os.path.join(tmp, "en.json"), "w", encoding="utf-8") as f:
                json.dump({"a": "A", "b": "B"}, f)
            with open(os.path.join(tmp, "ur.json"), "w", encoding="utf-8") as f:
                json.dump({"a": "ا", "c": "ج"}, f)
            rep = mod.validate(tmp)
            self.assertFalse(rep["ok"])
            self.assertEqual(rep["missing"]["ur"], ["b"])
            self.assertEqual(rep["extra"]["ur"], ["c"])
            with open(os.path.join(tmp, "ur.json"), "w", encoding="utf-8") as f:
                json.dump({"a": "ا", "b": "ب"}, f)
            self.assertTrue(mod.validate(tmp)["ok"])

    def test_backend_namespaces_present(self):
        for prefix, minimum in (("store.app.", 42), ("security.check.", 100),
                                ("notif.backend.", 40), ("settings.idx.", 72),
                                ("privacy.item.", 28), ("privacy.control.", 6)):
            en_keys = [k for k in EN if k.startswith(prefix)]
            ur_keys = [k for k in UR if k.startswith(prefix)]
            self.assertGreaterEqual(len(en_keys), minimum, prefix)
            self.assertEqual(set(en_keys), set(ur_keys), prefix)


class StoreLocalizationTests(unittest.TestCase):
    def setUp(self):
        self.i18n = load_i18n()
        self.ns = api_namespace(
            {"localize_store_catalog", "_STORE_COMPAT_KEYS", "_STORE_PUBLISHER_KEYS",
             "_STORE_SOURCE_KEYS", "_STORE_LIMIT_KEYS"},
            {"_i18n": self.i18n, "current_language": lambda: "ur"})

    def sample(self):
        return {"apps": [{
            "id": "firefox-esr", "name": "Firefox", "desc": "Fast, private web browser from Mozilla.",
            "verification": {
                "compatibility": "Native Linux",
                "publisher": "Debian maintainers / upstream project",
                "source": "Debian 13 signed APT repository",
                "knownLimitations": "",
            },
        }, {
            "id": "waydroid", "name": "Android apps (Waydroid)", "desc": "Experimental: run Android apps in a container. Needs an installed system with binder support.",
            "verification": {
                "compatibility": "Experimental",
                "publisher": "Flathub community / upstream project",
                "source": "Waydroid community image",
                "knownLimitations": "Experimental: requires a kernel with binder support, Weston and an installed Waydroid image; unavailable in the live session.",
            },
        }], "categories": [{"id": "internet", "name": "Internet", "icon": "globe"}], "verificationPolicy": "Compatibility labels describe tested environments. Entries without a verification date have not been integration-tested on LuminaOS 1.1; unknown sizes and licences stay blank."}

    def test_store_catalog_localizes_descriptions_and_labels(self):
        cat = self.sample()
        out = self.ns["localize_store_catalog"](cat, "ur")
        ff = out["apps"][0]
        self.assertEqual(ff["descEn"], "Fast, private web browser from Mozilla.")
        self.assertEqual(ff["desc"], UR["store.app.firefox-esr.desc"])
        self.assertNotEqual(ff["desc"], ff["descEn"])
        self.assertEqual(ff["verification"]["compatibility"], UR["store.compat.native_linux"])
        self.assertEqual(ff["verification"]["publisher"], UR["store.publisher.debian"])
        self.assertEqual(ff["verification"]["source"], UR["store.source.debian"])
        wd = out["apps"][1]
        self.assertEqual(wd["verification"]["compatibility"], UR["store.compat.experimental"])
        self.assertEqual(wd["verification"]["publisher"], UR["store.publisher.flathub"])
        self.assertEqual(wd["verification"]["source"], UR["store.source.waydroid"])
        self.assertEqual(wd["verification"]["knownLimitations"], UR["store.limit.android"])
        self.assertEqual(out["verificationPolicy"], UR["store.verification_policy"])
        self.assertEqual(out["categories"][0]["name"], UR["store.cat_internet"])
        self.assertEqual(cat["categories"][0]["name"], "Internet")
        # The input catalogue is never mutated (the English cache stays English).
        self.assertEqual(cat["apps"][0]["desc"], "Fast, private web browser from Mozilla.")
        self.assertEqual(cat["apps"][0]["verification"]["compatibility"], "Native Linux")

    def test_store_catalog_english_unchanged(self):
        cat = self.sample()
        out = self.ns["localize_store_catalog"](cat, "en")
        self.assertEqual(out["apps"][0]["desc"], "Fast, private web browser from Mozilla.")
        self.assertEqual(out["apps"][0]["verification"]["compatibility"], "Native Linux")
        self.assertEqual(out["verificationPolicy"], cat["verificationPolicy"])

    def test_every_store_app_has_urdu_description(self):
        for app in STORE["apps"]:
            key = "store.app.%s.desc" % app["id"]
            self.assertIn(key, EN, key)
            self.assertIn(key, UR, key)
            self.assertNotEqual(EN[key], UR[key], key)
            self.assertEqual(EN[key], app["desc"], "English catalogue drifted from store.json for " + app["id"])

    def test_store_endpoint_uses_localizer(self):
        self.assertIn("localize_store_catalog(\n                _catalog.enrich_catalog(store_catalog()", API_SRC)


class SecurityLocalizationTests(unittest.TestCase):
    def run_status(self, lang, bins=None, ufw_on=False):
        i18n = load_i18n()
        tmp = tempfile.mkdtemp(prefix="lumina-i18n-sec-")
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        found = bins if bins is not None else {}
        ns = {
            "_i18n": i18n, "current_language": lambda: lang,
            "api_token": lambda: "tok", "TOKEN_FILE": os.path.join(tmp, "api-token"),
            "AUDIT_FILE": os.path.join(tmp, "audit.log"), "HOME": tmp,
            "CONF_DIR": tmp, "CACHE": tmp,
            "sh": lambda *a, **k: "", "sh_rc": lambda *a, **k: (0, ""),
            "find_bin": lambda name: found.get(name),
            "ufw_enabled": lambda: ufw_on, "is_live_session": lambda: False,
            "snapshots_info": lambda: {"supported": False},
            "token_ok": lambda h: bool(h.get("X-Lumina-Token")),
            "_backup": types.SimpleNamespace(read_registry=lambda home: {}),
            "shutil": __import__("shutil"), "glob": __import__("glob"),
            "json": json, "re": re, "time": time, "os": os,
        }
        tree = ast.parse(API_SRC, filename=str(API_PATH))
        fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "security_status"][0]
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(API_PATH), "exec"), ns)
        return ns["security_status"]()

    def test_security_checks_localize_to_urdu(self):
        en = self.run_status("en")
        ur = self.run_status("ur")
        self.assertEqual(len(en["checks"]), len(ur["checks"]))
        self.assertGreaterEqual(len(en["checks"]), 12)
        en_names = [c["name"] for c in en["checks"]]
        ur_names = [c["name"] for c in ur["checks"]]
        self.assertIn("API token", en_names)
        self.assertIn("Firewall (UFW)", en_names)
        self.assertIn("Disk encryption", en_names)
        self.assertIn("Secure Boot", en_names)
        self.assertIn("Backups", en_names)
        self.assertIn("Recovery", en_names)
        self.assertIn("Installed system", en_names)
        self.assertIn("Privilege helper policy", en_names)
        self.assertEqual(ur_names[0], UR["security.check.api_token.name"])
        self.assertIn(UR["security.check.firewall.name"], ur_names)
        self.assertIn(UR["security.check.encryption.name"], ur_names)
        self.assertEqual(ur["note"], UR["security.note"])
        self.assertEqual(en["note"], EN["security.note"])
        # Every check field is non-empty and the Urdu output differs from English.
        for c in ur["checks"]:
            for field in ("name", "detail", "status", "meaning", "why", "how", "action"):
                self.assertTrue(str(c.get(field, "")).strip(), "%s missing %s" % (c.get("name"), field))
        self.assertNotEqual([c["meaning"] for c in en["checks"]], [c["meaning"] for c in ur["checks"]])
        self.assertNotEqual([c["status"] for c in en["checks"]], [c["status"] for c in ur["checks"]])

    def test_available_tools_have_no_install_next_step(self):
        bins = {"ufw": "/usr/sbin/ufw",
                "light-locker-command": "/usr/bin/light-locker-command",
                "light-locker": "/usr/bin/light-locker"}
        en = self.run_status("en", bins=bins, ufw_on=True)
        ur = self.run_status("ur", bins=bins, ufw_on=True)
        by_en = {c["name"]: c for c in en["checks"]}
        fw = by_en["Firewall (UFW)"]
        self.assertTrue(fw["ok"])
        self.assertEqual(fw["status"], "Enabled")
        self.assertEqual(fw["action"], EN["security.action.none"])
        lock = by_en["Session lock"]
        self.assertTrue(lock["ok"])
        self.assertEqual(lock["status"], "Available")
        self.assertEqual(lock["action"], EN["security.action.none"])
        self.assertNotIn("Install", lock["action"])
        by_ur = {c["name"]: c for c in ur["checks"]}
        self.assertEqual(by_ur[UR["security.check.firewall.name"]]["action"], UR["security.action.none"])
        self.assertEqual(by_ur[UR["security.check.lock.name"]]["action"], UR["security.action.none"])
        # Missing tools still get an honest install instruction (no Store claim)
        missing = self.run_status("en", bins={})
        by_m = {c["name"]: c for c in missing["checks"]}
        self.assertIn("sudo apt install ufw", by_m["Firewall (UFW)"]["action"])
        self.assertNotIn("Store", by_m["Firewall (UFW)"]["action"])
        self.assertIn("sudo apt install light-locker", by_m["Session lock"]["action"])
        # Inactive firewall points at the real Settings > Security control
        off = self.run_status("en", bins={"ufw": "/usr/sbin/ufw"}, ufw_on=False)
        fw_off = {c["name"]: c for c in off["checks"]}["Firewall (UFW)"]
        self.assertFalse(fw_off["ok"])
        self.assertIn("Settings > Security", fw_off["action"])

    def test_firewall_ui_keys_present_in_both_languages(self):
        for k in ("security.firewall.on_desc", "security.firewall.off_desc",
                  "security.firewall.missing", "security.firewall.enabling",
                  "security.firewall.disabling", "security.firewall.enabled",
                  "security.firewall.disabled", "security.firewall.failed",
                  "security.action.none"):
            self.assertIn(k, EN, k)
            self.assertIn(k, UR, k)
            self.assertTrue(EN[k].strip() and UR[k].strip(), k)

    def test_security_keys_referenced_exist(self):
        for key in re.findall(r'T\("(security\.[a-z0-9_.]+)"', API_SRC):
            if key.endswith("."):
                continue
            self.assertIn(key, EN, key)
            self.assertIn(key, UR, key)
        for key in re.findall(r'S\("([a-z_]+)"\)', API_SRC):
            k = "security.status." + key
            self.assertIn(k, EN, k)
            self.assertIn(k, UR, k)


class NotificationLocalizationTests(unittest.TestCase):
    def test_notify_call_sites_use_catalogue(self):
        # No raw English notify("...") calls remain in api.py except the generic
        # /api/notify endpoint that forwards caller-supplied text.
        raw = re.findall(r'\bnotify\(\s*"', API_SRC)
        self.assertEqual(raw, [], "untranslated notify() call sites remain")
        self.assertIn('notify(_t("notif.backend.win_start.title"', API_SRC)
        self.assertIn('notify(_t("notif.backend.updates.installed.title"', API_SRC)
        self.assertIn('notify(_t("notif.backend.sticky.title"', API_SRC)
        self.assertIn('_t("notif.backend.store.installed.title"', API_SRC)
        self.assertIn('_t("notif.backend.power.failed.title"', API_SRC)

    def test_power_failed_notification_localizes(self):
        i18n = load_i18n()
        calls = []
        ns = api_namespace({"_power_failed", "_t"}, {
            "_i18n": i18n, "current_language": lambda: "ur",
            "notify": lambda *a, **k: calls.append(a)})
        ns["_power_failed"]("suspend", "boom")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], UR["notif.backend.power.failed.title"].replace("{action}", UR["notif.backend.power.suspend"]))
        self.assertEqual(calls[0][1], "boom")

    def test_notif_keys_exist(self):
        for key in re.findall(r'_t\("(notif\.backend\.[a-z0-9_.]+)"', API_SRC):
            if key.endswith("."):
                continue
            self.assertIn(key, EN, key)
            self.assertIn(key, UR, key)
        for key in ("notif.backend.power.suspend", "notif.backend.power.hibernate"):
            self.assertIn(key, EN, key)
            self.assertIn(key, UR, key)


class PrivacyLocalizationTests(unittest.TestCase):
    def setUp(self):
        self.i18n = load_i18n()
        self.ns = api_namespace(
            {"localize_privacy_report", "localize_privacy_clear_result", "_PRIVACY_CLEAR_KEYS"},
            {"_i18n": self.i18n, "current_language": lambda: "ur"})

    def test_privacy_report_localizes(self):
        rep = {
            "ok": True,
            "items": [
                {"key": "clipboard", "label": "Clipboard history", "description": "Text you copied (newest first; can include passwords).",
                 "note": "Mode 0600; recording can be turned off below", "exists": True, "count": 2, "size": 10, "clearable": True},
                {"key": "search_history", "label": "Search history", "description": "Not stored. Desktop search queries are not saved.",
                 "note": "Not stored", "exists": False, "count": 0, "size": 0, "clearable": False},
            ],
            "controls": [{"key": "privacyClipboard", "label": "Record clipboard history",
                          "description": "When off, copied text is not added to history (existing history stays until you clear it).", "default": True}],
            "notEnforceable": [{"feature": "Cloud account or sync controls", "reason": "x", "alternative": "y"}],
            "policy": "Only controls LuminaOS can enforce are shown as switches. Unenforceable controls are listed for transparency, never faked.",
        }
        out = self.ns["localize_privacy_report"](rep, "ur")
        self.assertEqual(out["items"][0]["label"], UR["privacy.item.clipboard.label"])
        self.assertEqual(out["items"][0]["description"], UR["privacy.item.clipboard.description"])
        self.assertEqual(out["items"][0]["note"], UR["privacy.note.clipboard"])
        self.assertFalse(out["items"][0]["notStored"])
        self.assertTrue(out["items"][1]["notStored"])
        self.assertEqual(out["items"][1]["note"], UR["privacy.note.search_history"])
        self.assertEqual(out["controls"][0]["label"], UR["privacy.control.privacyClipboard.label"])
        self.assertEqual(out["notEnforceable"][0]["feature"], UR["privacy.not_enforceable.0.feature"])
        self.assertEqual(out["policy"], UR["privacy.policy"])
        # English report is untouched.
        self.assertEqual(rep["items"][0]["label"], "Clipboard history")

    def test_privacy_clear_messages_localize(self):
        r = self.ns["localize_privacy_clear_result"]({"ok": True, "key": "clipboard", "message": "Clipboard history cleared."}, "ur")
        self.assertEqual(r["message"], UR["privacy.clear.clipboard"])
        r2 = self.ns["localize_privacy_clear_result"]({"ok": True, "key": "diagnostics_exports", "message": "Removed 3 diagnostics export(s)."}, "ur")
        self.assertEqual(r2["message"], UR["privacy.clear.diagnostics_exports"].replace("{count}", "3"))
        err = {"ok": False, "error": "nope"}
        self.assertEqual(self.ns["localize_privacy_clear_result"](err, "ur"), err)


class SettingsSearchTests(unittest.TestCase):
    def test_index_keys_exist_and_pages_are_valid(self):
        block = SETTINGS_HTML.split("const INDEX = [", 1)[1].split("];", 1)[0]
        entries = re.findall(r"\['([^']+)', '([^']+)', '([^']+)', '([^']+)'\]", block)
        self.assertGreaterEqual(len(entries), 35)
        pages = set(re.findall(r"(\w+): '(\w+)'", SETTINGS_HTML.split("const PAGE_ARG = {", 1)[1].split("};", 1)[0]))
        valid = {v for _, v in pages} | {"system", "personalisation", "apps", "compat", "update", "help"}
        for title_key, en_title, en_kw, page in entries:
            self.assertTrue(title_key.startswith("settings.idx."), title_key)
            self.assertTrue(title_key.endswith(".title"), title_key)
            kw_key = title_key.replace(".title", ".kw")
            self.assertIn(title_key, EN, title_key)
            self.assertIn(title_key, UR, title_key)
            self.assertIn(kw_key, EN, kw_key)
            self.assertIn(kw_key, UR, kw_key)
            self.assertEqual(EN[title_key], en_title, title_key)
            self.assertEqual(EN[kw_key], en_kw, kw_key)
            self.assertNotEqual(EN[title_key], UR[title_key], title_key)
            self.assertIn(page, valid, "unknown settings page %s for %s" % (page, title_key))

    def test_search_matches_localized_and_english(self):
        self.assertIn("function idxTitle(e)", SETTINGS_HTML)
        self.assertIn("function idxKeywords(e)", SETTINGS_HTML)
        self.assertIn("e[1] + ' ' + e[2] + ' ' + idxTitle(e) + ' ' + idxKeywords(e)", SETTINGS_HTML)
        self.assertIn("sectionLabel(parent, parent)", SETTINGS_HTML)
        self.assertIn("$('#find').onkeydown", SETTINGS_HTML)
        self.assertIn("if (q) search(q); else if (SYS && SYS.hostname && page) render();", SETTINGS_HTML)

    def test_time_language_honesty_note(self):
        self.assertIn('id="backend-i18n-note"', SETTINGS_HTML)
        self.assertIn("settings.backend_i18n_note", SETTINGS_HTML)
        self.assertIn("settings.backend_i18n_note", EN)
        self.assertIn("settings.backend_i18n_note", UR)
        self.assertNotEqual(EN["settings.backend_i18n_note"], UR["settings.backend_i18n_note"])
        self.assertIn("settings.items_n", EN)
        self.assertIn("settings.items_n", UR)
        self.assertIn("tr('settings.items_n', '{n} item(s)', { n: it.count })", SETTINGS_HTML)


class LanguageCacheTests(unittest.TestCase):
    def test_current_language_reads_settings_and_caches(self):
        tmp = tempfile.mkdtemp(prefix="lumina-i18n-lang-")
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        settings_file = os.path.join(tmp, "settings.json")
        calls = {"n": 0}

        def get_settings():
            calls["n"] += 1
            return json.load(open(settings_file, encoding="utf-8"))

        i18n = load_i18n()
        ns = api_namespace({"current_language", "_lang_cache"}, {
            "_i18n": i18n, "SETTINGS_FILE": settings_file, "get_settings": get_settings})
        with open(settings_file, "w", encoding="utf-8") as f:
            json.dump({"language": "ur"}, f)
        self.assertEqual(ns["current_language"](), "ur")
        self.assertEqual(ns["current_language"](), "ur")
        self.assertEqual(calls["n"], 1, "language should be cached between calls")
        # A changed settings file invalidates the cache immediately.
        with open(settings_file, "w", encoding="utf-8") as f:
            json.dump({"language": "en", "pad": "x"}, f)
        self.assertEqual(ns["current_language"](), "en")
        self.assertEqual(calls["n"], 2)
        # Unsupported values fall back to English.
        with open(settings_file, "w", encoding="utf-8") as f:
            json.dump({"language": "xx", "pad": "xy"}, f)
        self.assertEqual(ns["current_language"](), "en")

    def test_set_settings_invalidates_language_cache(self):
        self.assertIn('if "language" in changed:', API_SRC)
        self.assertIn('globals().get("_lang_cache", {}).update(key=None)', API_SRC)

    def test_current_language_corrupt_settings_falls_back_to_english(self):
        tmp = tempfile.mkdtemp(prefix="lumina-i18n-corrupt-")
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        settings_file = os.path.join(tmp, "settings.json")
        with open(settings_file, "w", encoding="utf-8") as f:
            f.write("{ broken")
        i18n = load_i18n()
        ns = api_namespace({"current_language", "_lang_cache"}, {
            "_i18n": i18n, "SETTINGS_FILE": settings_file,
            "get_settings": lambda: json.load(open(settings_file, encoding="utf-8"))})
        self.assertEqual(ns["current_language"](), "en")


class FrontendFallbackTests(unittest.TestCase):
    """tr()/t() fallback chain, plural selection and bdi() in src/ui/js/lumina.js."""

    @classmethod
    def setUpClass(cls):
        cls.node = shutil.which("node")
        if not cls.node:
            raise unittest.SkipTest("node is required for the frontend i18n checks")
        cls.js = (ROOT / "src/ui/js/lumina.js").read_text(encoding="utf-8")
        cls.out = cls.run_harness()

    @classmethod
    def run_harness(cls):
        script = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync('src/ui/js/lumina.js', 'utf8');
const EN = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const UR = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const EN2 = Object.assign({}, EN);
const UR2 = Object.assign({}, UR);
delete UR2['welcome'];
UR2['settings'] = '   ';
delete UR2['settings.items_n.one'];
delete UR2['settings.items_n.other'];
delete UR2['files.n_items.one'];
delete EN2['files.n_items.one'];
function makeEl(tag) {
  const e = {
    tagName: (tag || 'div').toUpperCase(), children: [], attrs: {}, parentNode: null,
    style: { setProperty(k, v) { this[k] = String(v); }, getPropertyValue(k) { return this[k] || ''; } },
    classList: { _s: new Set(), add(...n) { n.forEach(x => this._s.add(x)); }, remove(...n) { n.forEach(x => this._s.delete(x)); },
      toggle(n, on) { on = on === undefined ? !this._s.has(n) : !!on; on ? this._s.add(n) : this._s.delete(n); return on; },
      contains(n) { return this._s.has(n); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k]; },
    hasAttribute(k) { return k in this.attrs; }, appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    remove() { if (this.parentNode) this.parentNode.children = this.parentNode.children.filter(x => x !== this); this.parentNode = null; },
    addEventListener() {}, removeEventListener() {}, focus() {},
    querySelector() { return null; }, querySelectorAll() { return []; },
  };
  let html = '';
  Object.defineProperty(e, 'innerHTML', { get() { return html; }, set(v) { html = String(v); } });
  Object.defineProperty(e, 'className', { get() { return [...e.classList._s].join(' '); }, set(v) { e.classList._s = new Set(String(v).split(/\s+/).filter(Boolean)); } });
  return e;
}
const root = makeEl('html'), body = makeEl('body');
const document = {
  documentElement: root, body, createElement: tag => makeEl(tag),
  querySelector() { return null; }, querySelectorAll() { return []; },
  addEventListener() {}, removeEventListener() {},
};
const context = vm.createContext({
  document, console, URL, URLSearchParams, location: { search: '', origin: 'http://127.0.0.1' },
  screen: { width: 1280, height: 800 }, innerWidth: 1280, innerHeight: 800,
  setTimeout, clearTimeout, setInterval() { return 1; }, clearInterval() {},
  requestAnimationFrame: () => 1, cancelAnimationFrame() {}, addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }),
});
context.window = context;
vm.runInContext(src, context, { filename: 'lumina.js' });
const L = context.Lumina;
L.connect = () => {};
L.native = () => {};
L.get = async (path) => {
  if (path === '/api/settings') return { theme: 'dark', language: 'ur' };
  if (path === '/api/i18n') return { languages: { en: EN2, ur: UR2 } };
  return {};
};
(async () => {
  await L.init();
  await new Promise(r => setImmediate(r));
  const out = {
    urPresent: L.t('files'),
    enFallbackMissing: L.t('welcome'),
    enFallbackBlank: L.t('settings'),
    trMissingFallback: L.tr('no.such.key', 'Fallback text'),
    trMissingVars: L.tr('no.such.key', 'Hello {name}', { name: 'Ali' }),
    trMissingKey: L.tr('no.such.key'),
    tMissingKey: L.t('no.such.key'),
    pluralEnOne: L.t('settings.items_n', { n: 1 }),
    pluralEnOther: L.t('settings.items_n', { n: 4 }),
    pluralUrOne: L.t('files.n_drives', { n: 1 }),
    pluralUrOther: L.t('files.n_drives', { n: 3 }),
    pluralBaseFallback: L.t('files.n_items', { n: 1 }),
    trPluralFallback: L.tr('no.such_n', 'One thing', { n: 1 }),
    bdi: L.bdi('<b>&"x"'),
    bdiUrdu: L.bdi('اردو'),
  };
  L.settings = { theme: 'dark', language: 'en' };
  out.enMode = L.t('welcome');
  out.enPlural = L.t('files.n_drives', { n: 1 });
  console.log(JSON.stringify(out));
})();
"""
        fd, path = tempfile.mkstemp(prefix="lumina-i18n-harness-", suffix=".js")
        os.close(fd)
        try:
            Path(path).write_text(script, encoding="utf-8")
            proc = subprocess.run(
                [cls.node, path, str(ROOT / "src/data/i18n/en.json"), str(ROOT / "src/data/i18n/ur.json")],
                capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT), check=True)
            return json.loads(proc.stdout)
        finally:
            os.unlink(path)

    def test_fallback_chain_language_then_english_then_fallback_then_key(self):
        self.assertEqual(self.out["urPresent"], UR["files"])
        # Missing or blank Urdu entry falls back to the English catalogue.
        self.assertEqual(self.out["enFallbackMissing"], EN["welcome"])
        self.assertEqual(self.out["enFallbackBlank"], EN["settings"])
        # Missing in both catalogues: supplied fallback (with vars filled), then the key.
        self.assertEqual(self.out["trMissingFallback"], "Fallback text")
        self.assertEqual(self.out["trMissingVars"], "Hello Ali")
        self.assertEqual(self.out["trMissingKey"], "no.such.key")
        self.assertEqual(self.out["tMissingKey"], "no.such.key")
        self.assertEqual(self.out["enMode"], "Welcome")

    def test_plural_selection_one_other_and_base_fallback(self):
        self.assertEqual(self.out["pluralEnOne"], "1 item")
        self.assertEqual(self.out["pluralEnOther"], "4 items")
        self.assertEqual(self.out["pluralUrOne"], UR["files.n_drives.one"].replace("{n}", "1"))
        self.assertEqual(self.out["pluralUrOther"], UR["files.n_drives.other"].replace("{n}", "3"))
        # No .one variant in either catalogue: falls back to the base key.
        self.assertEqual(self.out["pluralBaseFallback"], UR["files.n_items"].replace("{n}", "1"))
        self.assertEqual(self.out["trPluralFallback"], "One thing")
        self.assertEqual(self.out["enPlural"], "1 drive")

    def test_bdi_helper_escapes_and_isolates(self):
        self.assertEqual(self.out["bdi"], '<bdi dir="auto">&lt;b&gt;&amp;&quot;x&quot;</bdi>')
        self.assertEqual(self.out["bdiUrdu"], '<bdi dir="auto">اردو</bdi>')
        self.assertIn("bdi(s) { return '<bdi dir=\"auto\">' + this.esc(s) + '</bdi>'; }", self.js)

    def test_plural_variants_are_paired_in_both_catalogues(self):
        for cat, name in ((EN, "en"), (UR, "ur")):
            ones = [k for k in cat if k.endswith(".one")]
            self.assertGreaterEqual(len(ones), 20, name)
            for k in ones:
                base = k[:-4]
                self.assertIn(base, cat, "%s: %s has no base key" % (name, k))
                self.assertIn(base + ".other", cat, "%s: %s has no .other" % (name, k))
            for k in (k for k in cat if k.endswith(".other")):
                self.assertIn(k[:-6] + ".one", cat, "%s: %s has no .one" % (name, k))
        self.assertEqual(EN["settings.items_n.one"], "{n} item")
        self.assertEqual(EN["settings.items_n.other"], "{n} items")
        self.assertNotEqual(UR["settings.items_n.one"], EN["settings.items_n.one"])


class BidiAndHardcodedStringTests(unittest.TestCase):
    """RTL bidi isolation and hardcoded-string regressions in src/ui."""

    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_css_isolates_bdi_without_forcing_ltr(self):
        css = self.read("src/ui/css/lumina.css")
        self.assertIn('bdi, [dir="auto"] { unicode-bidi: isolate; }', css)
        self.assertNotIn("bdi, code, .ltr", css)
        self.assertIn("code, .ltr, input[type=\"text\"][dir=\"ltr\"], [data-ltr] { direction: ltr; unicode-bidi: isolate; }", css)

    def test_dynamic_values_use_bdi_or_dir_auto(self):
        for rel in ("src/ui/apps/files.html", "src/ui/apps/store.html", "src/ui/apps/taskmgr.html",
                    "src/ui/apps/settings.html", "src/ui/apps/notepad.html", "src/ui/apps/security.html",
                    "src/ui/apps/check.html", "src/ui/apps/compat.html", "src/ui/apps/rescue.html",
                    "src/ui/apps/setup.html", "src/ui/apps/about.html", "src/ui/apps/updates.html",
                    "src/ui/apps/maintenance.html", "src/ui/overlay.html", "src/ui/toasts.html",
                    "src/ui/desktop.html", "src/ui/taskview.html"):
            self.assertIn("L.bdi(", self.read(rel), rel + " has no bdi-isolated dynamic values")
        self.assertIn('<div class="bubble" dir="auto">', self.read("src/ui/apps/ai-assistant.html"))
        for rel in ("src/ui/apps/files.html", "src/ui/apps/notepad.html", "src/ui/desktop.html",
                    "src/ui/apps/settings.html", "src/ui/overlay.html", "src/ui/js/window.js",
                    "src/ui/js/lumina.js"):
            self.assertIn('dir="auto"', self.read(rel), rel + " has no dir=auto element")
        self.assertIn("L.bdi(L.appName(a))", self.read("src/ui/overlay.html"))
        self.assertIn("L.bdi(it.name)", self.read("src/ui/apps/files.html"))
        self.assertIn("L.bdi(nameOf(p))", self.read("src/ui/apps/taskmgr.html"))

    def test_photos_fit_state_is_not_compared_against_localized_text(self):
        photos = self.read("src/ui/apps/photos.html")
        self.assertNotIn("textContent === 'Fit'", photos)
        self.assertIn("fitMode = !!isFit", photos)
        self.assertIn("if (fitMode) fit();", photos)

    def test_hardcoded_strings_fixed(self):
        perf = self.read("src/ui/apps/performance.html")
        self.assertIn('<h1 data-i18n="performance">Performance</h1>', perf)
        self.assertIn('<title data-i18n="performance">Performance</title>', perf)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("tr('settings.device_name', 'Device name')}: ${s.hostname}", settings)
        self.assertIn("tr('performance.' + lv, lv)", settings)
        self.assertIn("settings.hibernate_needs_swap", settings)
        self.assertIn("settings.hibernate_needs_swap", EN)
        self.assertIn("settings.hibernate_needs_swap", UR)
        self.assertNotEqual(EN["settings.hibernate_needs_swap"], UR["settings.hibernate_needs_swap"])
        # window.js delegates to L.tr so it shares the fallback chain and vars.
        self.assertIn("const tr = (k, en, vars) => (L.tr ? L.tr(k, en, vars) : (en != null ? en : k));",
                      self.read("src/ui/js/window.js"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
