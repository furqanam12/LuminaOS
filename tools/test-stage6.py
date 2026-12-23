#!/usr/bin/env python3
"""Stage 6 tests: Prism tokens, Spaces, Lens, accessibility, Urdu/RTL, Data Saver."""
import configparser
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"
API = (LIB / "api.py").read_text(encoding="utf-8")
CSS = (ROOT / "src/ui/css/lumina.css").read_text(encoding="utf-8")
JS = (ROOT / "src/ui/js/lumina.js").read_text(encoding="utf-8")
SETTINGS = (ROOT / "src/ui/apps/settings.html").read_text(encoding="utf-8")
OVERLAY = (ROOT / "src/ui/overlay.html").read_text(encoding="utf-8")


def load_lib(name):
    spec = importlib.util.spec_from_file_location(name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class I18nTests(unittest.TestCase):
    def test_en_ur_catalogues_match_and_are_utf8(self):
        mod = load_lib("i18n")
        base = str(ROOT / "src/data/i18n")
        rep = mod.validate(base)
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["languages"]["en"]["count"], 77)
        self.assertEqual(rep["languages"]["ur"]["count"], 77)
        self.assertTrue(mod.rtl("ur"))
        self.assertFalse(mod.rtl("en"))
        self.assertEqual(mod.load("ur", base)["welcome"], "خوش آمدید")
        self.assertEqual(mod.load("xx", base), mod.load("en", base))

    def test_urdu_names_in_desktop_entries(self):
        for app in ("lumina-files.desktop", "lumina-settings.desktop", "lumina-store.desktop",
                    "lumina-security.desktop", "lumina-maintenance.desktop", "lumina-rescue.desktop",
                    "lumina-updates.desktop"):
            cp = configparser.RawConfigParser(strict=False)
            cp.optionxform = str
            cp.read(ROOT / "src/data/applications" / app, encoding="utf-8")
            self.assertIn("Desktop Entry", cp, app)
            entry = cp["Desktop Entry"]
            self.assertEqual(entry.get("Type"), "Application", app)
            self.assertTrue(entry.get("Name"), app)
            self.assertTrue(entry.get("Exec"), app)
            self.assertIn(entry.get("Terminal", "false"), ("true", "false"), app)
            self.assertTrue(entry.get("Name[ur]"), app)
            self.assertTrue(entry.get("Comment[ur]"), app)

    def test_all_desktop_entries_parse_cleanly(self):
        for path in sorted((ROOT / "src/data/applications").glob("*.desktop")):
            cp = configparser.RawConfigParser(strict=False)
            cp.optionxform = str
            cp.read(path, encoding="utf-8")
            self.assertIn("Desktop Entry", cp, path.name)
            entry = cp["Desktop Entry"]
            self.assertEqual(entry.get("Type"), "Application", path.name)
            self.assertTrue(entry.get("Name"), path.name)
            self.assertTrue(entry.get("Exec"), path.name)
            self.assertIn(entry.get("Terminal", "false"), ("true", "false"), path.name)


class SpacesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sp = load_lib("spaces")

    def test_seven_default_spaces_and_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = self.sp.get_state(tmp)
            self.assertEqual(st["active"], "personal")
            self.assertEqual({s["id"] for s in st["spaces"]},
                             {"personal", "work", "study", "development", "creative", "gaming", "presentation"})
            self.assertTrue(st["notASecurityBoundary"])
            self.assertIn("not security", st["policy"].lower())
            study = [s for s in st["spaces"] if s["id"] == "study"][0]
            self.assertEqual(study["icon"], "filetext")
            self.assertNotIn("if False", (LIB / "spaces.py").read_text(encoding="utf-8"))

    def test_activate_save_create_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.sp.activate("study", tmp)
            self.assertTrue(r["ok"])
            self.assertTrue(r["settingsPatch"]["focus"])
            self.assertEqual(r["workspace"], 2)
            self.assertEqual(self.sp.get_state(tmp)["active"], "study")
            sv = self.sp.save_space("study", {"wallpaper": "breeze.jpg", "focus": False}, tmp)
            self.assertTrue(sv["ok"])
            self.assertEqual([s for s in self.sp.get_state(tmp)["spaces"] if s["id"] == "study"][0]["focus"], False)
            cr = self.sp.create_space("Music Lab", tmp)
            self.assertTrue(cr["ok"])
            self.assertEqual(cr["space"], "music-lab")
            self.assertFalse(self.sp.delete_space("study", tmp)["ok"], "built-in spaces cannot be deleted")
            self.assertTrue(self.sp.delete_space("music-lab", tmp)["ok"])
            self.assertFalse(self.sp.activate("nonexistent", tmp)["ok"])


class LensTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ln = load_lib("lens")

    def test_safe_calculator_and_rejections(self):
        ok, v = self.ln.safe_calculate("125 * 16")
        self.assertTrue(ok)
        self.assertEqual(v, 2000.0)
        ok, v = self.ln.safe_calculate("sqrt(144) + 2^3")
        self.assertTrue(ok)
        self.assertEqual(v, 20.0)
        for bad in ("__import__('os').system('id')", "open('/etc/passwd').read()",
                    "exec('x')", "2**100000", "1/0", "(1+", ""):
            ok, _ = self.ln.safe_calculate(bad)
            self.assertFalse(ok, bad)

    def test_unit_conversion_and_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Documents"), exist_ok=True)
            with open(os.path.join(tmp, "Documents", "assignment.pdf"), "w") as f:
                f.write("x")
            res = self.ln.query("10 km to mi", home=tmp, settings={})
            self.assertTrue(any(r["kind"] == "calculate" and "6.2137" in r["title"] for r in res["results"]))
            res2 = self.ln.query("Open Downloads", home=tmp, settings={})
            self.assertTrue(any(r["title"] == "Open Downloads" for r in res2["results"]))
            res3 = self.ln.query("assignment.pdf", home=tmp, settings={"lensFileSearch": True})
            self.assertTrue(any(r["kind"] == "file" for r in res3["results"]))
            # Excluded directory honoured
            res4 = self.ln.query("assignment.pdf", home=tmp,
                                 settings={"lensExcludedDirs": ["~/Documents"]})
            self.assertFalse(any(r["kind"] == "file" for r in res4["results"]))
            st = self.ln.status({})
            self.assertFalse(st["searchHistory"])
            self.assertFalse(st["contentIndexing"])
            self.assertTrue(st["localFirst"])
            self.assertIn("Not configured", st["onlineSearch"])


class DataSaverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_lib("data_saver")

    def test_controls_metered_and_security_visibility(self):
        def fake_sh(cmd, timeout=5, inp=None):
            return "wlan0:yes:wifi\neth0:no:ethernet\n"
        r = self.ds.report({"dataSaver": True}, fake_sh, security_updates=3)
        self.assertTrue(r["enabled"])
        self.assertTrue(r["metered"])
        self.assertEqual(len(r["controls"]), 6)
        self.assertEqual(r["securityUpdates"], {"visible": True, "count": 3})
        self.assertIn("never", r["policy"].lower())
        unmetered = self.ds.report({"dataSaver": False}, lambda *a, **k: "eth0:no:ethernet\n")
        self.assertFalse(unmetered["metered"])
        self.assertTrue(unmetered["meteredKnown"])

    def test_missing_nmcli_reports_unknown(self):
        orig = self.ds.shutil_which
        self.ds.shutil_which = lambda name: None
        try:
            r = self.ds.report({"dataSaver": True})
        finally:
            self.ds.shutil_which = orig
        self.assertIsNone(r["metered"])
        self.assertFalse(r["meteredKnown"])
        self.assertEqual(r["interfaces"], [])

    def test_traffic_counters_from_fake_proc(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "dev")
            with open(p, "w", encoding="utf-8") as f:
                f.write("Inter-|   Receive                                                |  Transmit\n"
                        " face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets\n"
                        "    lo: 100 1 0 0 0 0 0 0 100 1 0 0 0 0 0 0\n"
                        "  eth0: 5000 10 0 0 0 0 0 0 9000 20 0 0 0 0 0 0\n")
            t = self.ds.traffic_counters(p)
            self.assertTrue(t["ok"])
            self.assertEqual(t["interfaces"]["eth0"], {"rxBytes": 5000, "txBytes": 9000})
            self.assertNotIn("lo", t["interfaces"])


class Stage6UIContracts(unittest.TestCase):
    def test_prism_tokens_and_shared_components(self):
        for token in ("--prism-space-1: 4px", "--prism-space-2: 8px", "--prism-space-3: 16px",
                      "--prism-space-4: 24px", "--prism-space-5: 32px",
                      "--prism-radius-sm: 6px", "--prism-radius: 12px", "--prism-radius-lg: 20px",
                      "--prism-dur-feedback: 100ms", "--prism-dur-menu: 170ms",
                      "--prism-dur-window: 210ms", "--prism-dur-workspace: 250ms"):
            self.assertIn(token, CSS)
        for needle in (":focus-visible", "html.strong-focus", "html.high-contrast",
                       'html[lang="ur"]', "Noto Nastaliq Urdu", "unicode-bidi: isolate"):
            self.assertIn(needle, CSS)
        for needle in ("ui: {", "button(label, opts", "pill(text", "progress(pct", "empty(text",
                       "error(text", "card(title", "h.dir = ur ? 'rtl' : 'ltr'", "h.lang = ur ? 'ur' : 'en'",
                       "this.get('/api/i18n')"):
            self.assertIn(needle, JS)

    def test_settings_stage6_pages_and_accessibility(self):
        for needle in ("/api/spaces", "/api/lens/status", "/api/lens/search", "/api/data-saver",
                       "/api/accessibility/status", "/api/accessibility/keyboard",
                       "/api/accessibility/onboard", "/api/accessibility/sticky",
                       "/api/accessibility/magnifier", "/api/accessibility/cursor-size",
                       "Spaces", "Lumina Lens", "Data Saver", "Noto Nastaliq Urdu"):
            self.assertIn(needle, SETTINGS)
        for route in ("/api/i18n", "/api/spaces", "/api/lens/search", "/api/data-saver",
                      "/api/accessibility/status"):
            self.assertIn('"%s"' % route if route != "/api/i18n" else 'p.startswith("/api/i18n")', API)

    def test_overlay_lens_no_unsafe_eval_and_spaces_quick(self):
        self.assertNotIn("Function('", OVERLAY)
        self.assertIn("/api/lens/search", OVERLAY)
        self.assertIn("function lensAction(x)", OVERLAY)
        self.assertIn('id="spaces-quick"', OVERLAY)
        self.assertIn("renderSpacesQuick()", OVERLAY)

    def test_build_and_docs_install(self):
        build = (ROOT / "build.sh").read_text(encoding="utf-8")
        self.assertIn("USER-GUIDE.md", build)
        self.assertIn("USER-GUIDE-UR.md", build)
        self.assertIn("AI_ASSISTANT_README.md", build)
        self.assertIn("AI_QUICKSTART.md", build)
        service = (ROOT / "src/libexec/lumina-ai-service.service").read_text(encoding="utf-8")
        self.assertIn("file:/usr/share/doc/lumina-os/AI_ASSISTANT_README.md", service)
        self.assertTrue((ROOT / "AI_ASSISTANT_README.md").is_file())
        self.assertTrue((ROOT / "AI_QUICKSTART.md").is_file())
        self.assertIn("x11-xkb-utils", (ROOT / "packages.list").read_text(encoding="utf-8"))
        for name in ("PRISM-DESIGN-SYSTEM.md", "USER-GUIDE.md", "USER-GUIDE-UR.md", "PACKAGING.md",
                     "GRAPHICS-COMPATIBILITY.md"):
            self.assertTrue((ROOT / "docs" / name).is_file(), name)


class SettingsDeepLinkTests(unittest.TestCase):
    def setUp(self):
        self.pages = set(re.findall(r"^  async ([A-Za-z0-9_]+)\(pg\) \{", SETTINGS, re.M))
        m = re.search(r"const PAGE_ARG = \{([\s\S]*?)\};", SETTINGS)
        self.assertTrue(m)
        self.page_arg = dict(re.findall(r"['\"]?([A-Za-z0-9_-]+)['\"]?\s*:\s*'([A-Za-z0-9_-]+)'", m.group(1)))
        sec = re.search(r"const SECTIONS = \[([\s\S]*?)\];", SETTINGS)
        self.assertTrue(sec)
        self.sections = re.findall(r"\['([A-Za-z0-9_-]+)'", sec.group(1))

    def test_sections_and_page_args_resolve_to_real_pages(self):
        self.assertIn("dataSaver", self.sections)
        self.assertNotIn("data-saver", self.sections)
        for sid in self.sections:
            self.assertIn(sid, self.pages, sid)
        for key in ("privacy", "spaces", "lens", "dataSaver", "data-saver", "setup",
                    "update", "security", "maintenance"):
            self.assertIn(key, self.page_arg, key)
        for key, target in self.page_arg.items():
            self.assertIn(target, self.pages, (key, target))
        self.assertEqual(self.page_arg["data-saver"], "dataSaver")
        self.assertEqual(self.page_arg["dataSaver"], "dataSaver")
        self.assertEqual(self.page_arg["privacy"], "privacy")
        self.assertEqual(self.page_arg["spaces"], "spaces")
        self.assertEqual(self.page_arg["lens"], "lens")

    def test_resolve_page_runtime_and_security_links(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required for deep-link validation")
        m = re.search(r"const PAGE_ARG = \{[\s\S]*?\};", SETTINGS)
        fn = re.search(r"function resolvePage\(args\) \{[\s\S]*?\n\}", SETTINGS)
        self.assertTrue(m and fn)
        script = (m.group(0) + "\n" + fn.group(0) + "\n"
                  "const cases = [['--page','update'],['--page','privacy'],['privacy'],['spaces'],"
                  "['lens'],['dataSaver'],['data-saver'],['setup'],['--page','data-saver'],[]];\n"
                  "console.log(JSON.stringify(cases.map(a => resolvePage(a))));")
        out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out),
                         ["update", "privacy", "privacy", "spaces", "lens", "dataSaver",
                          "dataSaver", "accounts", "dataSaver", ""])
        security = (ROOT / "src/ui/apps/security.html").read_text(encoding="utf-8")
        self.assertIn("L.app('settings', ['--page', 'update'])", security)
        self.assertIn("L.app('settings', ['--page', 'privacy'])", security)


if __name__ == "__main__":
    unittest.main(verbosity=2)
