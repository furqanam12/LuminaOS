#!/usr/bin/env python3
"""Stage 6 tests: Prism tokens, Spaces, Lens, accessibility, Urdu/RTL, Data Saver."""
import configparser
import importlib.util
import json
import os
import re
import shutil
import subprocess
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
        self.assertGreaterEqual(rep["languages"]["en"]["count"], 400)
        self.assertEqual(rep["languages"]["en"]["count"], rep["languages"]["ur"]["count"])
        self.assertTrue(mod.rtl("ur"))
        self.assertFalse(mod.rtl("en"))
        self.assertEqual(mod.load("ur", base)["welcome"], "خوش آمدید")
        self.assertEqual(mod.load("xx", base), mod.load("en", base))

    def test_validate_reports_missing_and_extra_keys(self):
        mod = load_lib("i18n")
        with tempfile.TemporaryDirectory(prefix="lumina-i18n-validate-") as tmp:
            with open(os.path.join(tmp, "en.json"), "w", encoding="utf-8") as f:
                json.dump({"a": "A", "b": "B"}, f)
            with open(os.path.join(tmp, "ur.json"), "w", encoding="utf-8") as f:
                json.dump({"a": "ا", "c": "ج"}, f)
            rep = mod.validate(tmp)
            self.assertFalse(rep["ok"])
            self.assertEqual(rep["missing"]["ur"], ["b"])
            self.assertEqual(rep["extra"]["ur"], ["c"])
            self.assertEqual(rep["languages"]["en"]["count"], 2)
            self.assertEqual(rep["languages"]["ur"]["count"], 2)
            with open(os.path.join(tmp, "ur.json"), "w", encoding="utf-8") as f:
                json.dump({"a": "ا", "b": "ب"}, f)
            self.assertTrue(mod.validate(tmp)["ok"])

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
            self.assertTrue(all(s["builtin"] for s in st["spaces"]))
            self.assertIsNone(st["previous"])
            self.assertNotIn("if False", (LIB / "spaces.py").read_text(encoding="utf-8"))

    def test_default_spaces_only_use_installed_wallpapers_and_apps(self):
        walls = {p.name for p in (ROOT / "src/ui/img/wallpapers").glob("*.jpg")}
        apps = {p.name for p in (ROOT / "src/data/applications").glob("*.desktop")}
        installed = {"firefox-esr.desktop", "thunderbird.desktop", "libreoffice-writer.desktop",
                     "libreoffice-impress.desktop", "org.gnome.Evince.desktop", "gimp.desktop", "vlc.desktop"}
        for sid, sp in self.sp.DEFAULT_SPACES.items():
            self.assertIn(sp["wallpaper"], walls, sid)
            for app in sp["pinned"]:
                self.assertIn(app, apps | installed, "%s pins %s which is not installed" % (sid, app))
            self.assertIn(sp["performancePreset"], ("balanced", "low-power"), sid)

    def test_activate_save_create_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.sp.activate("study", tmp)
            self.assertTrue(r["ok"])
            self.assertTrue(r["settingsPatch"]["focus"])
            self.assertEqual(r["settingsPatch"]["wallpaper"], "dunes.jpg")
            self.assertIn("org.gnome.Evince.desktop", r["settingsPatch"]["pinned"])
            self.assertEqual(r["settingsPatch"]["performancePreset"], "balanced")
            self.assertEqual(r["settingsPatch"]["focusUntil"], 0)
            self.assertEqual(self.sp.get_state(tmp)["active"], "study")
            sv = self.sp.save_space("study", {"wallpaper": "clearwater.jpg", "focus": False}, tmp)
            self.assertTrue(sv["ok"])
            self.assertEqual([s for s in self.sp.get_state(tmp)["spaces"] if s["id"] == "study"][0]["focus"], False)
            cr = self.sp.create_space("Music Lab", tmp)
            self.assertTrue(cr["ok"])
            self.assertEqual(cr["space"], "music-lab")
            self.assertFalse(self.sp.delete_space("study", tmp)["ok"], "built-in spaces cannot be deleted")
            self.assertTrue(self.sp.delete_space("music-lab", tmp)["ok"])
            self.assertFalse(self.sp.activate("nonexistent", tmp)["ok"])

    def test_activate_remembers_previous_desktop_and_restores_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = self.sp.desktop_snapshot({"wallpaper": "aurora.jpg", "pinned": ["lumina-files.desktop"],
                                               "focus": False, "performancePreset": "custom",
                                               "transparency": False, "dockMagnify": True,
                                               "perfShadows": False, "powerMotionCap": "subtle",
                                               "theme": "light"}, "personal")
            self.assertNotIn("theme", before["settings"])
            r = self.sp.activate("presentation", tmp, previous=before)
            self.assertTrue(r["ok"])
            self.assertEqual(r["settingsPatch"]["performancePreset"], "low-power")
            st = self.sp.get_state(tmp)
            self.assertEqual(st["active"], "presentation")
            self.assertEqual(st["previous"]["active"], "personal")
            self.assertEqual(st["previous"]["settings"]["wallpaper"], "aurora.jpg")
            rest = self.sp.restore_previous(tmp)
            self.assertTrue(rest["ok"])
            self.assertEqual(rest["active"], "personal")
            self.assertEqual(rest["settingsPatch"]["wallpaper"], "aurora.jpg")
            self.assertEqual(rest["settingsPatch"]["performancePreset"], "custom")
            self.assertFalse(rest["settingsPatch"]["transparency"])
            self.assertEqual(rest["settingsPatch"]["focusUntil"], 0)
            st2 = self.sp.get_state(tmp)
            self.assertEqual(st2["active"], "personal")
            self.assertIsNone(st2["previous"])
            self.assertFalse(self.sp.restore_previous(tmp)["ok"])

    def test_save_round_trips_custom_performance_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            prof = {"wallpaper": "kirkjufell.jpg", "pinned": ["lumina-terminal.desktop"], "focus": True,
                    "performancePreset": "custom", "transparency": False, "dockMagnify": False,
                    "perfShadows": True, "powerMotionCap": "subtle"}
            self.assertTrue(self.sp.save_space("development", prof, tmp)["ok"])
            r = self.sp.activate("development", tmp)
            self.assertTrue(r["ok"])
            patch = r["settingsPatch"]
            for key, value in prof.items():
                self.assertEqual(patch[key], value, key)

    def test_create_space_starts_from_given_desktop(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = {"wallpaper": "clearwater.jpg", "pinned": ["vlc.desktop"], "focus": True,
                    "performancePreset": "low-power"}
            cr = self.sp.create_space("Music Lab", tmp, base=base)
            self.assertTrue(cr["ok"])
            created = [s for s in self.sp.get_state(tmp)["spaces"] if s["id"] == "music-lab"][0]
            self.assertEqual(created["wallpaper"], "clearwater.jpg")
            self.assertEqual(created["pinned"], ["vlc.desktop"])
            self.assertTrue(created["focus"])
            self.assertEqual(created["performancePreset"], "low-power")
            self.assertFalse(created["builtin"])
            self.assertEqual(created["description"], "")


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
            res_calc = self.ln.query("125 x 16", home=tmp, settings={})
            self.assertTrue(any(r["kind"] == "calculate" and "2000" in r["title"] for r in res_calc["results"]))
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
            self.assertNotIn("onlineSearch", st)
            self.assertNotIn("privacyNote", st)

    def test_filename_search_toggle_controls_file_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Documents"), exist_ok=True)
            with open(os.path.join(tmp, "Documents", "budget-2026.txt"), "w") as f:
                f.write("x")
            self.ln._FILE_INDEX.update(key=None, t=0.0, items=None)
            recent = lambda n: [{"name": "budget-2026.txt", "path": os.path.join(tmp, "Documents", "budget-2026.txt")}]
            on = self.ln.query("budget", home=tmp, settings={"lensFileSearch": True}, recent_fn=recent)
            self.assertTrue(any(r["kind"] == "file" for r in on["results"]))
            self.assertTrue(any(r["kind"] == "recent" for r in on["results"]))
            off = self.ln.query("budget", home=tmp, settings={"lensFileSearch": False}, recent_fn=recent)
            self.assertFalse(any(r["kind"] == "file" for r in off["results"]))
            self.assertTrue(any(r["kind"] == "recent" for r in off["results"]))

    def test_excluded_directories_are_relative_to_home_and_authoritative(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rel in ("Documents/Private/plan.txt", "Documents/open.txt", "Documents/node_modules/pkg.js"):
                p = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w") as f:
                    f.write("x")
            self.ln._FILE_INDEX.update(key=None, t=0.0, items=None)
            res = self.ln.query("plan", home=tmp, settings={"lensExcludedDirs": ["Documents/Private"]})
            self.assertFalse(any(r["kind"] == "file" for r in res["results"]))
            res2 = self.ln.query("open", home=tmp, settings={"lensExcludedDirs": ["Documents/Private"]})
            self.assertTrue(any(r["kind"] == "file" for r in res2["results"]))
            # The saved list is authoritative: removing a default stops excluding it.
            kept = self.ln.query("pkg.js", home=tmp, settings={"lensExcludedDirs": ["Documents/Private"]})
            self.assertTrue(any(r["kind"] == "file" for r in kept["results"]))
            default = self.ln.query("pkg.js", home=tmp, settings={})
            self.assertFalse(any(r["kind"] == "file" for r in default["results"]))

    def test_search_history_saved_only_when_enabled_and_cleared(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, "cache")
            self.ln.query("first query", home=tmp, settings={"lensHistory": True}, history_dir=cache)
            self.ln.query("second query", home=tmp, settings={"lensHistory": True}, history_dir=cache)
            self.assertEqual(self.ln.load_history(cache), ["second query", "first query"])
            # Typing in the overlay saves each prefix; only the final query stays.
            self.ln.record_history(cache, "rep")
            self.ln.record_history(cache, "repo")
            self.ln.record_history(cache, "report")
            self.assertEqual(self.ln.load_history(cache), ["report", "second query", "first query"])
            self.ln.clear_history(cache)
            self.ln.query("first query", home=tmp, settings={"lensHistory": True}, history_dir=cache)
            self.ln.query("second query", home=tmp, settings={"lensHistory": True}, history_dir=cache)
            self.assertEqual(self.ln.status({"lensHistory": True}, cache_dir=cache)["historyCount"], 2)
            self.ln.query("not saved", home=tmp, settings={"lensHistory": False}, history_dir=cache)
            self.assertEqual(self.ln.load_history(cache), ["second query", "first query"])
            self.assertTrue(self.ln.clear_history(cache))
            self.assertEqual(self.ln.load_history(cache), [])
            self.assertFalse(self.ln.clear_history(cache))
            self.assertEqual(self.ln.status({"lensHistory": True}, cache_dir=cache)["historyCount"], 0)

    def test_content_indexing_finds_text_and_respects_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = os.path.join(tmp, "Documents")
            os.makedirs(os.path.join(docs, "Private"), exist_ok=True)
            with open(os.path.join(docs, "notes.txt"), "w", encoding="utf-8") as f:
                f.write("Shopping list\nbuy saffron and cardamom\n")
            with open(os.path.join(docs, "Private", "diary.txt"), "w", encoding="utf-8") as f:
                f.write("saffron secret\n")
            with open(os.path.join(docs, "blob.bin"), "wb") as f:
                f.write(b"\x00\x01saffron\x00")
            self.ln._FILE_INDEX.update(key=None, t=0.0, items=None)
            self.ln.drop_content_index()
            off = self.ln.query("saffron", home=tmp, settings={"lensContentIndexing": False})
            self.assertFalse(any(r["kind"] == "content" for r in off["results"]))
            on = self.ln.query("saffron", home=tmp, settings={"lensContentIndexing": True})
            hits = [r for r in on["results"] if r["kind"] == "content"]
            self.assertEqual(sorted(r["title"] for r in hits), ["diary.txt", "notes.txt"])
            self.assertTrue(all("saffron" in r["subtitle"] for r in hits))
            self.assertGreaterEqual(on["indexedFiles"], 2)
            self.assertFalse(any(r["title"] == "blob.bin" for r in on["results"]))
            excluded = self.ln.query("saffron", home=tmp,
                                     settings={"lensContentIndexing": True, "lensExcludedDirs": ["~/Documents/Private"]})
            self.assertEqual([r["title"] for r in excluded["results"] if r["kind"] == "content"], ["notes.txt"])
            self.assertEqual(self.ln.refresh_content_index({"lensContentIndexing": True}, tmp), 2)
            self.assertEqual(self.ln.refresh_content_index({"lensContentIndexing": False}, tmp), 0)
            self.assertIsNone(self.ln._CONTENT_INDEX["items"])


class DataSaverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_lib("data_saver")

    def test_controls_metered_and_security_visibility(self):
        def fake_sh(cmd, timeout=5, inp=None):
            return "wlan0:yes:wifi\neth0:no:ethernet\n"
        r = self.ds.report({"dataSaver": True}, fake_sh, security_updates=3, timer_fn=lambda: "disabled")
        self.assertTrue(r["enabled"])
        self.assertTrue(r["metered"])
        self.assertEqual([c["key"] for c in r["controls"]], ["dataSaver"])
        self.assertTrue(r["controls"][0]["enabled"])
        self.assertEqual(r["securityUpdates"], {"visible": True, "count": 3})
        self.assertIn("pauses automatic daily updates", r["policy"].lower())
        self.assertEqual(r["autoUpdates"], {"timer": "disabled", "enabled": False, "pausedByDataSaver": False})
        unmetered = self.ds.report({"dataSaver": False}, lambda *a, **k: "eth0:no:ethernet\n", timer_fn=lambda: "enabled")
        self.assertFalse(unmetered["metered"])
        self.assertTrue(unmetered["meteredKnown"])
        self.assertEqual(unmetered["autoUpdates"], {"timer": "enabled", "enabled": True, "pausedByDataSaver": False})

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
        self.assertEqual(r["autoUpdates"]["timer"], "")

    def test_enable_pauses_daily_update_timer(self):
        state = {"timer": "enabled"}
        calls = []
        def run(args):
            calls.append(args)
            state["timer"] = "disabled"
            return 0, "Automatic security updates disabled."
        res = self.ds.set_data_saver(True, {"dataSaver": False}, timer_fn=lambda: state["timer"], run_fn=run)
        self.assertTrue(res["ok"])
        self.assertEqual(calls, [["auto-updates-disable"]])
        self.assertEqual(res["settings"], {"dataSaver": True, "dsPausedAutoUpdates": True})
        r = self.ds.report({"dataSaver": True, "dsPausedAutoUpdates": True}, lambda *a, **k: "",
                           timer_fn=lambda: state["timer"])
        self.assertTrue(r["autoUpdates"]["pausedByDataSaver"])
        self.assertFalse(r["autoUpdates"]["enabled"])

    def test_enable_leaves_already_disabled_timer_alone(self):
        calls = []
        res = self.ds.set_data_saver(True, {}, timer_fn=lambda: "disabled",
                                     run_fn=lambda a: calls.append(a) or (0, ""))
        self.assertTrue(res["ok"])
        self.assertEqual(calls, [])
        self.assertEqual(res["settings"], {"dataSaver": True, "dsPausedAutoUpdates": False})

    def test_disable_restores_timer_only_when_data_saver_paused_it(self):
        state = {"timer": "disabled"}
        calls = []
        def run(args):
            calls.append(args)
            state["timer"] = "enabled"
            return 0, "Automatic security updates enabled."
        res = self.ds.set_data_saver(False, {"dataSaver": True, "dsPausedAutoUpdates": True},
                                     timer_fn=lambda: state["timer"], run_fn=run)
        self.assertTrue(res["ok"])
        self.assertEqual(calls, [["auto-updates-enable"]])
        self.assertEqual(res["settings"], {"dataSaver": False, "dsPausedAutoUpdates": False})
        calls.clear()
        state["timer"] = "disabled"
        res2 = self.ds.set_data_saver(False, {"dataSaver": True, "dsPausedAutoUpdates": False},
                                      timer_fn=lambda: state["timer"], run_fn=run)
        self.assertTrue(res2["ok"])
        self.assertEqual(calls, [])
        self.assertEqual(state["timer"], "disabled")

    def test_helper_failure_keeps_state_and_reports_error(self):
        res = self.ds.set_data_saver(True, {}, timer_fn=lambda: "enabled",
                                     run_fn=lambda a: (126, "Error executing command as another user: Request dismissed"))
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "pause_failed")
        self.assertEqual(res["detail"], "")
        res2 = self.ds.set_data_saver(False, {"dataSaver": True, "dsPausedAutoUpdates": True},
                                      timer_fn=lambda: "disabled",
                                      run_fn=lambda a: (1, "Could not disable security update timer"))
        self.assertFalse(res2["ok"])
        self.assertEqual(res2["error"], "resume_failed")
        self.assertIn("Could not disable", res2["detail"])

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
                       "/api/accessibility/onboard", "/api/accessibility/keys",
                       "/api/accessibility/keys",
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

    def test_security_pages_have_real_firewall_control(self):
        for marker in ("/api/firewall/status", "/api/firewall/toggle", "sw('fw'",
                       "security.firewall.enabled", "!c.ok && c.action"):
            self.assertIn(marker, SETTINGS, "settings.html missing " + marker)
        security = (ROOT / "src/ui/apps/security.html").read_text(encoding="utf-8")
        for marker in ("/api/firewall/status", "/api/firewall/toggle", 'id="fw"',
                       "security.firewall.enabled", "!c.ok && c.action"):
            self.assertIn(marker, security, "security.html missing " + marker)


class ShellUIFixTests(unittest.TestCase):
    """LUMI-20 shell UI fixes and LUMI-27 shell accessibility items."""

    @classmethod
    def setUpClass(cls):
        ui = ROOT / "src/ui"
        cls.pages = {name: (ui / name).read_text(encoding="utf-8")
                     for name in ("overlay.html", "topbar.html", "dock.html", "desktop.html",
                                  "taskview.html", "toasts.html", "perf.html")}
        cls.overlay = cls.pages["overlay.html"]
        cls.topbar = cls.pages["topbar.html"]
        cls.dock = cls.pages["dock.html"]
        cls.desktop = cls.pages["desktop.html"]
        cls.taskview = cls.pages["taskview.html"]
        cls.toasts = cls.pages["toasts.html"]
        cls.perf = cls.pages["perf.html"]
        cls.overlay_css = (ui / "css/overlay.css").read_text(encoding="utf-8")

    # ---- P0: pinned apps launch from Start / Launchpad / Spotlight / palette
    def test_pinned_apps_always_launch(self):
        self.assertNotIn("if (!(L.settings.pinned || []).includes(id)) L.launch(id);", self.overlay)
        self.assertIn("L.ui('dock-launch', { id });\n  L.launch(id);", self.overlay)

    # ---- P1: one quick-settings surface, Start click-through, widgets, task view, shortcuts
    def test_topbar_gear_routes_to_control_centre(self):
        self.assertNotIn('id="qs-panel"', self.topbar)
        self.assertNotIn("quickSettings", self.topbar)
        self.assertNotIn("quickSettings()", JS)
        self.assertIn("$('qs-btn').onclick = () => L.ui('cc');", self.topbar)
        self.assertNotIn(".qs-panel", CSS)

    def test_dock_exclusion_rect_does_not_overlap_start_footer(self):
        self.assertNotIn("oy + d.top - 30", self.dock)
        self.assertIn("[d.left, oy + d.top, d.width, d.height]", self.dock)

    def test_desktop_widgets_scroll_above_dock_and_icons_stay_clear(self):
        self.assertIn("max-height: calc(100vh - 46px - 88px)", self.desktop)
        self.assertIn("overflow-y: auto", self.desktop)
        self.assertIn("body.widgets-on #icons { right: 360px; }", self.desktop)
        self.assertIn("classList.toggle('widgets-on', on)", self.desktop)
        self.assertIn("gridTemplateRows", self.desktop)

    def test_single_task_view_surface(self):
        self.assertIn('id="tvhint"', self.overlay)
        self.assertIn("d.onclick = (e) => { if (e.target.closest('.x')) return; close();", self.overlay)
        self.assertIn("$('t-task').onclick = () => open('taskview');", self.overlay)
        self.assertNotIn("L.native('taskview'", self.overlay)
        self.assertNotIn("L.native('taskview'", JS)
        self.assertIn("L.ui('taskview')", JS)
        self.assertIn("#tvhint", self.overlay_css)

    def test_shortcuts_match_xfce_bindings_and_ctrl_k_is_command_palette(self):
        self.assertIn("if (s && e.key.toLowerCase() === 'k') { e.preventDefault(); L.ui('command'); return; }", JS)
        self.assertIn("if (s && e.key === '/') { e.preventDefault(); L.shortcuts(); return; }", JS)
        for row in ("['Super', 'A'], ['sc.cc', 'Control Centre']", "['Super', 'G'], ['sc.launchpad', 'Launchpad']",
                    "['Super', 'Tab'], ['sc.taskview', 'Task view']", "['Ctrl', 'K'], ['sc.cmd', 'Command palette']",
                    "['Ctrl', '/'], ['sc.shortcuts', 'Keyboard shortcuts']", "['Super', 'E'], ['sc.files', 'File Explorer']",
                    "['Ctrl', 'Alt', 'T'], ['sc.terminal', 'Terminal']", "['Alt', 'Tab'], ['sc.switch_win', 'Switch windows']"):
            self.assertIn(row, JS, row)
        self.assertNotIn("All apps (Launchpad)", JS)
        self.assertNotIn("['F11'], 'Maximise window'", JS)

    # ---- P2 shell polish
    def test_control_centre_error_state_and_slider_hold(self):
        self.assertIn("function withTimeout(p, ms)", self.overlay)
        self.assertIn("withTimeout(L.get('/api/audio'), 1500)", self.overlay)
        self.assertIn("withTimeout(L.get('/api/net'), 1500)", self.overlay)
        self.assertIn("withTimeout(L.get('/api/bt'), 1500)", self.overlay)
        self.assertIn("function ccSettings()", self.overlay)
        self.assertIn("if (mode === 'cc') ccSettings();", self.overlay)
        self.assertIn("volHeld", self.overlay)
        self.assertIn("brHeld", self.overlay)
        self.assertIn("'Unavailable'", self.overlay)

    def test_overlay_polls_ops_only_while_notifications_open(self):
        self.assertNotIn("updateActBadge(); setInterval(updateActBadge, 5000);", self.overlay)
        self.assertIn("function syncActPoll()", self.overlay)
        self.assertIn("const on = mode === 'notifications';", self.overlay)
        self.assertIn("clearInterval(actTimer)", self.overlay)

    def test_empty_states_and_notification_error(self):
        self.assertIn("No commands found", self.overlay)
        self.assertIn("No apps found", self.overlay)
        self.assertIn("Pin apps to see them here.", self.overlay)
        self.assertIn("Could not load notifications", self.overlay)
        self.assertIn("try { list = await L.get('/api/notifications'); } catch (e) { list = null; }", self.overlay)

    def test_best_match_and_footer_user(self):
        self.assertNotIn("results[0].g === 'Calculator'", self.overlay)
        self.assertIn("i === 0 && g === tr('search.g_apps', 'Apps') ? tr('search.best_match', 'Best match') : g", self.overlay)
        self.assertIn("function renderUser()", self.overlay)
        self.assertIn("L.on('sys', s => { sys = s; if (mode === 'start') renderUser(); });", self.overlay)

    def test_desktop_rubber_band_and_calendar_title(self):
        self.assertIn("e.target.closest('#widgets')", self.desktop)
        self.assertIn('title="Back to today"', self.desktop)
        self.assertIn("#cal-m { cursor: pointer; }", self.desktop)
        self.assertIn("$w('cal-m').onkeydown", self.desktop)

    def test_toast_alignment_and_keyboard(self):
        self.assertIn("width: min(calc(370px * var(--ui-scale, 1)), calc(100vw - 20px))", self.toasts)
        self.assertIn(".toast:hover .x, .toast:focus-within .x { opacity: 1; }", self.toasts)
        self.assertIn("t.tabIndex = 0;", self.toasts)
        self.assertIn("tr('notif.dismiss', 'Dismiss notification')", self.toasts)
        self.assertIn("e.key === 'Delete' || e.key === 'Backspace'", self.toasts)

    def test_shortcuts_overlay_dismissible_and_dialog(self):
        self.assertIn("d.setAttribute('role', 'dialog');", JS)
        self.assertIn("if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }", JS)
        self.assertIn("if (e.target === d) close();", JS)
        self.assertIn("max-height: calc(100vh - 48px); overflow-y: auto;", CSS)

    def test_dead_alt_tab_switcher_removed(self):
        self.assertNotIn("e.key === 'Alt' && !e.altKey", JS)
        self.assertNotIn("className = 'switcher'", JS)
        self.assertNotIn("e.metaKey && e.key.toLowerCase() === 'd'", JS)

    def test_dock_menu_clamped_and_scrollable(self):
        self.assertIn("Math.max(6, Math.min(r.top - mr.height - 14, innerHeight - mr.height - 6))", self.dock)
        self.assertIn("max-height: calc(100vh - 16px); overflow-y: auto;", CSS)
        self.assertIn("function fitDock()", self.dock)
        self.assertIn("const natural = dock.scrollWidth - outW;", self.dock)
        self.assertIn("#dock.measuring .it { transition: none !important; }", self.dock)

    def test_perf_overlay_uses_theme_tokens_and_readable_fps(self):
        self.assertIn("color: var(--fg)", self.perf)
        self.assertIn("background: var(--glass-strong)", self.perf)
        self.assertNotIn("rgba(20,20,28,.82)", self.perf)
        self.assertIn("tr('perf.fps_line', '{fps} fps · {n} dropped', { fps, n: jank })", self.perf)
        self.assertIn('role="region" aria-label="Performance"', self.perf)

    def test_keyboard_reachability_classes_and_activation(self):
        for cls in ("'row'", "'click'", "'r'", "'ac'", "'chip'", "'crumb'", "'nitem'", "'x'",
                    "'pill'", "'user'", "'dchip'"):
            self.assertIn(cls, JS, cls)
        self.assertIn("if (cls === 'pill' && typeof el.onclick !== 'function') return;", JS)
        self.assertIn("if (cls === 'row' && !el.classList.contains('click') && typeof el.onclick !== 'function') return;", JS)
        self.assertIn("else if (typeof el.onmousedown === 'function') el.onmousedown(e);", JS)
        self.assertIn("else if (typeof el.ondblclick === 'function') el.ondblclick(e);", JS)

    def test_topbar_polish_and_nits(self):
        self.assertIn("max-width: min(240px, 22vw)", self.topbar)
        self.assertIn("const hidden = windows.filter(w => w.minimized);", self.topbar)
        self.assertIn('id="tray" title="Control Centre"', self.topbar)
        self.assertNotIn("L.notify('Notifications snoozed'", self.overlay)
        self.assertIn("Copied", self.overlay)
        self.assertIn('id="nhead-acts"', self.overlay)
        self.assertIn("acts.style.display = list.length ? 'flex' : 'none';", self.overlay)

    # ---- LUMI-27 accessibility in shell files
    def test_light_theme_contrast_tokens(self):
        self.assertIn("--fg-3: rgba(28,28,34,.72); --fg-4: rgba(28,28,34,.5);", CSS)
        self.assertIn("--fg-3: rgba(242,242,247,.56); --fg-4: rgba(242,242,247,.36);", CSS)
        self.assertIn(".light .pill.ok, .light .ok { color: #0b6b2e; }", CSS)
        self.assertIn(".light .pill.no, .light .pill.warn, .light .bad { color: #8a4b00; }", CSS)
        self.assertIn("var(--accent-solid, var(--accent))", CSS)
        self.assertIn("var(--accent-solid, var(--accent))", self.overlay_css)
        self.assertIn("--accent-solid", JS)
        self.assertIn("--focus-ring", CSS)
        self.assertIn("--focus-ring", JS)
        self.assertNotIn("rgba(255,55,95,.25)", CSS)

    def test_ui_scale_reaches_shell_pages(self):
        self.assertIn("html.shell body { font-size: calc(13px * var(--ui-scale, 1)); }", CSS)
        self.assertIn("h.classList.toggle('shell', !L.qs.has('m'));", JS)
        self.assertIn("calc(62px * var(--ui-scale, 1))", self.overlay_css)
        self.assertIn("function uiScale()", self.overlay)
        self.assertIn("min(var(--ui-scale, 1), 1.2)", self.topbar)
        self.assertIn("(Number(st.uiScale) || 100) / 100", self.dock)
        self.assertIn("var(--ui-scale, 1)", self.desktop)
        self.assertIn("var(--ui-scale, 1)", self.toasts)
        self.assertIn("var(--ui-scale, 1)", self.perf)
        self.assertIn("var(--ui-scale, 1)", self.taskview)

    def test_aria_labels_and_roles(self):
        for marker in ('aria-label="Volume"', 'aria-label="Brightness"', 'aria-label="Focus"',
                       "tr('notif.dismiss', 'Dismiss notification')", "tr('tv.close_window', 'Close window')",
                       'role="dialog" aria-label="Start"', 'role="dialog" aria-label="Control Centre"',
                       'role="dialog" aria-label="Command palette"', 'role="dialog" aria-label="Task view"',
                       'role="dialog" aria-label="Power"', 'aria-live="polite"'):
            self.assertIn(marker, self.overlay, marker)
        self.assertIn('aria-label="Notifications"', self.topbar)
        self.assertIn('aria-label="Control Centre"', self.topbar)
        self.assertIn('role="region" aria-live="polite"', self.toasts)
        self.assertIn('aria-label="Quick notes"', self.desktop)
        self.assertIn('aria-label="Previous month"', self.desktop)

    def test_lang_attribute_and_reduced_motion_pre_set(self):
        for name, html in self.pages.items():
            self.assertIn('<html class="dark" lang="en" dir="ltr">', html, name)
            self.assertIn("localStorage.getItem('lumina-motion')", html, name)
        self.assertIn("localStorage.setItem('lumina-motion', level)", JS)
        self.assertIn("locale() { return (this.settings && this.settings.language) === 'ur' ? 'ur-PK' : 'en-GB'; }", JS)
        self.assertIn("L.locale()", self.topbar)
        self.assertIn("L.locale()", self.overlay)
        self.assertIn("L.locale()", self.desktop)

    def test_shortcuts_overlay_runtime(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required for shell UI runtime checks")
        script = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync('src/ui/js/lumina.js', 'utf8');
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
    querySelector(sel) { return this.children.find(c => sel === 'button' ? c.tagName === 'BUTTON' : false) || null; },
    querySelectorAll() { return []; },
  };
  let html = '';
  Object.defineProperty(e, 'innerHTML', {
    get() { return html; },
    set(v) { html = String(v); if (html.includes('<button')) { const b = makeEl('button'); b.parentNode = e; e.children.push(b); } },
  });
  Object.defineProperty(e, 'className', {
    get() { return [...e.classList._s].join(' '); },
    set(v) { e.classList._s = new Set(String(v).split(/\s+/).filter(Boolean)); },
  });
  return e;
}
const root = makeEl('html'), body = makeEl('body');
const document = {
  documentElement: root, body,
  createElement: tag => makeEl(tag),
  querySelector(sel) { return sel === '.shortcuts' ? (body.children.find(c => c.classList.contains('shortcuts')) || null) : null; },
  querySelectorAll() { return []; },
  addEventListener() {}, removeEventListener() {},
};
const context = vm.createContext({
  document, console, URL, URLSearchParams, location: { search: '', origin: 'http://127.0.0.1' },
  screen: { width: 1280, height: 800 }, innerWidth: 1280, innerHeight: 800,
  setTimeout: fn => { fn(); return 1; }, clearTimeout() {}, setInterval() { return 1; }, clearInterval() {},
  requestAnimationFrame: () => 1, cancelAnimationFrame() {}, addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }),
});
context.window = context;
vm.runInContext(src, context, { filename: 'lumina.js' });
const L = context.Lumina;
L.settings = { theme: 'light', accent: '#ffd60a', wallpaper: 'x.jpg', language: 'ur', uiScale: 125, transparency: true, perfShadows: true };
L.applySettings();
const out = {
  solid: root.style.getPropertyValue('--accent-solid'),
  hover: root.style.getPropertyValue('--accent-solid-hover'),
  ring: root.style.getPropertyValue('--focus-ring'),
  shell: root.classList.contains('shell'),
  locale: L.locale(),
  scale: root.style.getPropertyValue('--ui-scale'),
  fallback: L.tr('no.such.key', 'Fallback text'),
  missing: L.t('no.such.key'),
};
L.shortcuts();
const sc = body.children.find(c => c.classList.contains('shortcuts'));
out.role = sc && sc.getAttribute('role');
out.aria = sc && sc.getAttribute('aria-label');
out.html = sc && sc.innerHTML;
console.log(JSON.stringify(out));
"""
        out = json.loads(subprocess.run([node, "-e", script], capture_output=True, text=True, encoding="utf-8",
                                        check=True, cwd=str(ROOT)).stdout)
        self.assertEqual(out["role"], "dialog")
        # No catalogue is loaded in this mock, so tr() falls back to the
        # English fallback text and t() returns the key itself.
        self.assertEqual(out["aria"], "Keyboard shortcuts")
        self.assertEqual(out["locale"], "ur-PK")
        self.assertEqual(out["scale"], "1.25")
        self.assertTrue(out["shell"])
        self.assertEqual(out["fallback"], "Fallback text")
        self.assertEqual(out["missing"], "no.such.key")
        self.assertIn("Control Centre", out["html"])
        self.assertIn("Command palette", out["html"])
        self.assertIn("Keyboard shortcuts", out["html"])
        self.assertNotIn("All apps (Launchpad)", out["html"])
        self.assertNotIn("F11", out["html"])
        # Yellow accent on the light theme: solid fill darkened for white text,
        # focus ring falls back to the foreground colour.
        self.assertNotEqual(out["solid"], "#ffd60a")
        self.assertEqual(out["ring"], "#1c1c22")


class DockRestoreTests(unittest.TestCase):
    """LUMI-129: clicking a dock icon restores and focuses minimised windows."""

    @classmethod
    def setUpClass(cls):
        cls.dock = (ROOT / "src/ui/dock.html").read_text(encoding="utf-8")
        cls.window_js = (ROOT / "src/ui/js/window.js").read_text(encoding="utf-8")
        cls.shell = (ROOT / "src/bin/lumina-shell").read_text(encoding="utf-8")

    def test_dock_click_logic_restores_minimised_windows(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required for dock click checks")
        m = re.search(r"let clickBusy = false;[\s\S]*?\n}\n(?=/\* Bounce the icon only\.)", self.dock)
        self.assertTrue(m, "clickApp block not found in dock.html")
        block = m.group(0)
        script = r"""
const fs = require('fs');
const block = fs.readFileSync(0, 'utf8');
const F = (xid, extra) => Object.assign({ xid, appId: 'lumina-files.desktop', class: 'lumina-files', title: 'Files', active: false, minimized: false }, extra || {});
async function run(sc) {
  const calls = [], launched = [];
  let built = 0, gets = 0;
  const L = {
    get: async (path, params, opts) => {
      calls.push(['get', path, opts && opts.timeoutMs]);
      gets++;
      if (sc.getError) throw new Error('offline');
      if (sc.freshSeq) return sc.freshSeq[Math.min(gets - 1, sc.freshSeq.length - 1)];
      return sc.fresh === undefined ? sc.windows : sc.fresh;
    },
    post: async (path, body, opts) => {
      calls.push(['post', path, body, opts && opts.timeoutMs]);
      if (sc.postError) throw new Error('offline');
      return sc.postResult || { ok: true };
    },
    ui: () => { },
  };
  function build() { built++; }
  function launch(id) { launched.push(id); }
  const factory = new Function('L', 'build', 'launch', 'console', 'initialWindows',
    'let windows = initialWindows;\n' + block + '\nreturn { clickApp, refreshWindows, getWindows: () => windows };');
  const ctx = factory(L, build, launch, console, sc.windows);
  const item = sc.item || { key: 'lumina-files.desktop' };
  if (sc.double) await Promise.all([ctx.clickApp(item), ctx.clickApp(item)]);
  else await ctx.clickApp(item);
  // A single active Lumina web app is asked to animate its own minimise first
  // (380 ms) before the WM minimise is sent, so allow for that delay.
  await new Promise(r => setTimeout(r, 420));
  return { calls, launched, built, windows: ctx.getWindows() };
}
(async () => {
  const out = {};
  out.singleMinimized = await run({ windows: [F(11, { minimized: true })] });
  out.singleActive = await run({ windows: [F(11, { active: true })] });
  out.staleCache = await run({ windows: [F(11, { active: true })], fresh: [F(11, { minimized: true })] });
  out.twoOneActive = await run({ windows: [F(11, { active: true }), F(12)] });
  out.twoAllMinimized = await run({ windows: [F(11, { minimized: true }), F(12, { minimized: true })] });
  out.noWindows = await run({ windows: [], fresh: [] });
  out.getErrorFallsBack = await run({ windows: [F(11, { minimized: true })], getError: true });
  out.postNotOkGone = await run({ windows: [F(11, { minimized: true })], freshSeq: [[F(11, { minimized: true })], []], postResult: { ok: false, error: 'Window not found' } });
  out.postError = await run({ windows: [F(11, { minimized: true })], postError: true });
  out.doubleClick = await run({ windows: [F(11, { minimized: true })], double: true });
  out.otherWorkspace = await run({ windows: [F(11, { minimized: true, workspace: 2 })] });
  out.xwinItem = await run({ windows: [F(11, { appId: null, class: 'custom', minimized: true })], item: { key: 'x:custom', xwin: { xid: 11 } } });
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""
        result = subprocess.run([node, "-e", script], input=block, capture_output=True, text=True,
                                encoding="utf-8", cwd=str(ROOT), timeout=30)
        if result.returncode != 0:
            raise AssertionError(result.stderr or result.stdout)
        out = json.loads(result.stdout)

        def posts(key):
            return [c for c in out[key]["calls"] if c[0] == "post"]

        def gets(key):
            return [c for c in out[key]["calls"] if c[0] == "get"]

        act = lambda xid: ["post", "/api/window", {"xid": xid, "action": "activate"}, 4000]
        self.assertEqual(posts("singleMinimized"), [act(11)])
        self.assertEqual(out["singleMinimized"]["launched"], [])
        self.assertEqual(posts("singleActive"), [["post", "/api/window", {"xid": 11, "action": "minimize"}, 4000]])
        # The live list wins over a stale cached "active" flag.
        self.assertEqual(posts("staleCache"), [act(11)])
        self.assertEqual(posts("twoOneActive"), [act(12)])
        self.assertEqual(posts("twoAllMinimized"), [act(12)])
        self.assertEqual(posts("noWindows"), [])
        self.assertEqual(out["noWindows"]["launched"], ["lumina-files.desktop"])
        # API errors fall back to the cached list and never leave the click stuck.
        self.assertEqual(posts("getErrorFallsBack"), [act(11)])
        self.assertEqual(posts("postError"), [act(11)])
        self.assertEqual(out["postNotOkGone"]["launched"], ["lumina-files.desktop"])
        self.assertEqual(len(posts("doubleClick")), 1)
        self.assertEqual(posts("otherWorkspace"), [act(11)])
        self.assertEqual(posts("xwinItem"), [act(11)])
        for key in out:
            for c in out[key]["calls"]:
                self.assertEqual(c[-1], 4000, "%s: %s must be bounded by timeoutMs" % (key, c))
        self.assertGreaterEqual(len(gets("singleMinimized")), 2)

    def test_window_action_unminimises_and_activates(self):
        import ast
        import types
        tree = ast.parse(self.shell, filename="lumina-shell")
        shell_cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Shell")
        fn = next(n for n in shell_cls.body if isinstance(n, ast.FunctionDef) and n.name == "window_action")
        ns = {"Gdk": types.SimpleNamespace(CURRENT_TIME=0), "run_main": lambda f, *a: f(*a)}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "lumina-shell", "exec"), ns)
        window_action = ns["window_action"]

        class FakeWs:
            def __init__(self, num):
                self.num = num
                self.activated = []

            def activate(self, t):
                self.activated.append(t)

            def get_number(self):
                return self.num

        class FakeWin:
            def __init__(self, xid, minimized=False, active=False, ws=None):
                self.xid = xid
                self.minimized = minimized
                self.active = active
                self.ws = ws
                self.calls = []

            def get_xid(self):
                return self.xid

            def get_workspace(self):
                return self.ws

            def is_minimized(self):
                return self.minimized

            def is_active(self):
                return self.active

            def unminimize(self, t):
                self.calls.append(("unminimize", t))
                self.minimized = False

            def activate(self, t):
                self.calls.append(("activate", t))

            def minimize(self):
                self.calls.append(("minimize",))

            def close(self, t):
                self.calls.append(("close", t))

            def is_maximized(self):
                return False

            def maximize(self):
                self.calls.append(("maximize",))

            def unmaximize(self):
                self.calls.append(("unmaximize",))

            def move_to_workspace(self, ws):
                self.calls.append(("move_to_workspace", ws.get_number()))

        class FakeWnck:
            def __init__(self, active_ws):
                self.active_ws = active_ws

            def get_active_workspace(self):
                return self.active_ws

            def get_workspace(self, n):
                return FakeWs(n)

        class FakeSelf:
            def __init__(self, wins, active_ws):
                self.wins = wins
                self.wnck = FakeWnck(active_ws)

            def _find(self, xid):
                return next((w for w in self.wins if w.xid == xid), None)

        # Minimised window on the active workspace: unminimise (which activates)
        # and do not send a duplicate activate request.
        ws0 = FakeWs(0)
        w = FakeWin(11, minimized=True, ws=ws0)
        self.assertTrue(window_action(FakeSelf([w], ws0), 11, "activate"))
        self.assertEqual(w.calls, [("unminimize", 0)])

        # Minimised window on another workspace: switch workspace, then unminimise.
        ws0, ws1 = FakeWs(0), FakeWs(1)
        w = FakeWin(12, minimized=True, ws=ws1)
        self.assertTrue(window_action(FakeSelf([w], ws0), 12, "activate"))
        self.assertEqual(ws1.activated, [0])
        self.assertEqual(w.calls, [("unminimize", 0)])

        # Visible window on another workspace: switch workspace, then activate.
        ws0, ws1 = FakeWs(0), FakeWs(1)
        w = FakeWin(13, minimized=False, ws=ws1)
        self.assertTrue(window_action(FakeSelf([w], ws0), 13, "activate"))
        self.assertEqual(ws1.activated, [0])
        self.assertEqual(w.calls, [("activate", 0)])

        # Visible window on the active workspace: activate only.
        ws0 = FakeWs(0)
        w = FakeWin(14, minimized=False, ws=ws0)
        self.assertTrue(window_action(FakeSelf([w], ws0), 14, "activate"))
        self.assertEqual(w.calls, [("activate", 0)])

        # present restores a minimised window too (Alt+Tab / task view).
        ws0 = FakeWs(0)
        w = FakeWin(15, minimized=True, ws=ws0)
        self.assertTrue(window_action(FakeSelf([w], ws0), 15, "present"))
        self.assertEqual(w.calls, [("unminimize", 0)])

        # toggle: active -> minimise, minimised -> unminimise, inactive -> activate.
        ws0 = FakeWs(0)
        w = FakeWin(16, minimized=False, active=True, ws=ws0)
        self.assertTrue(window_action(FakeSelf([w], ws0), 16, "toggle"))
        self.assertEqual(w.calls, [("minimize",)])
        w = FakeWin(17, minimized=True, ws=ws0)
        self.assertTrue(window_action(FakeSelf([w], ws0), 17, "toggle"))
        self.assertEqual(w.calls, [("unminimize", 0)])
        w = FakeWin(18, minimized=False, active=False, ws=ws0)
        self.assertTrue(window_action(FakeSelf([w], ws0), 18, "toggle"))
        self.assertEqual(w.calls, [("activate", 0)])

        # Unknown window: False so /api/window can answer 404.
        self.assertFalse(window_action(FakeSelf([], ws0), 99, "activate"))

    def test_window_restore_clears_minimise_pose_after_timeout(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required for window restore checks")
        script = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync('src/ui/js/window.js', 'utf8');
function makeEl(tag) {
  const e = {
    tagName: (tag || 'div').toUpperCase(), children: [], childNodes: [], attrs: {}, dataset: {},
    style: { setProperty() {}, getPropertyValue() { return ''; }, transformOrigin: '', opacity: '', transform: '', pointerEvents: '' },
    classList: { _s: new Set(), add(...n) { n.forEach(x => this._s.add(x)); }, remove(...n) { n.forEach(x => this._s.delete(x)); }, toggle(n, on) { on = on === undefined ? !this._s.has(n) : !!on; on ? this._s.add(n) : this._s.delete(n); return on; }, contains(n) { return this._s.has(n); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k]; },
    appendChild(c) { this.children.push(c); return c; }, remove() {}, addEventListener() {}, focus() {},
    querySelector() { return makeEl('button'); }, querySelectorAll() { return []; },
    getBoundingClientRect() { return { left: 0, top: 0, width: 10, height: 10 }; }, closest() { return null; },
  };
  let html = '';
  Object.defineProperty(e, 'innerHTML', { get() { return html; }, set(v) { html = String(v); } });
  Object.defineProperty(e, 'className', { get() { return [...e.classList._s].join(' '); }, set(v) { e.classList._s = new Set(String(v).split(/\s+/).filter(Boolean)); } });
  return e;
}
const els = {};
const root = makeEl('html'), body = makeEl('body');
const document = {
  documentElement: root, body, title: 'Test', createElement: makeEl,
  getElementById(id) { return els[id] || (els[id] = makeEl('div')); },
  querySelector() { return null; }, querySelectorAll() { return []; }, addEventListener() {},
};
const listeners = {};
const native = [], ui = [], played = [], cancelled = [];
const L = {
  qs: new URLSearchParams('m=16'), settings: { reduceMotion: false }, dockIcons: {}, motionOn: () => true,
  on(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
  init: () => Promise.resolve({}),
  icon: () => '<svg></svg>', esc: s => String(s), tr: (k, en) => en || k,
  native: (cmd, extra) => native.push([cmd, extra || null]),
  ui: (cmd, data) => ui.push([cmd, data || null]),
  motion: {
    play(el, frames, opts) {
      const a = { el, frames, opts, playState: 'running', cancelled: false,
        cancel() { this.cancelled = true; this.playState = 'idle'; cancelled.push(el); },
        finished: Promise.resolve() };
      played.push(a);
      return a;
    },
    cancel(el) { cancelled.push(el); },
  },
};
const context = vm.createContext({ window: null, document, console, URLSearchParams, setTimeout: (fn) => { fn(); return 1; }, clearTimeout() {},
  requestAnimationFrame: () => 1, cancelAnimationFrame() {}, addEventListener() {}, innerWidth: 1024, innerHeight: 768,
  screenX: 0, screenY: 0, outerWidth: 1024, outerHeight: 768, location: { pathname: '/ui/apps/files.html' },
  localStorage: { _d: {}, getItem(k) { return this._d[k] ?? null; }, setItem(k, v) { this._d[k] = String(v); } } });
context.window = context;
context.Lumina = L;
vm.runInContext(src, context, { filename: 'window.js' });
const W = context.LWin;
const emit = (ev, data) => (listeners[ev] || []).forEach(f => f(data));
(async () => {
  await W.init({ title: 'Files' });
  const win = document.getElementById('win');
  W.minimize();
  const minAnim = played[played.length - 1];
  const minimizingAfterTimeout = W.minimizing;
  const minimizedFlag = W._minimized;
  const nativeAfterMin = native.slice();
  emit('restored');
  const afterRestore = {
    minimizingAfterTimeout, minimizedFlag, nativeAfterMin,
    minAnimCancelled: minAnim.cancelled,
    opacity: win.style.opacity, transform: win.style.transform,
    ui: ui.slice(), playedCount: played.length,
    restoreFrames: played.length > 1 ? played[played.length - 1].frames : null,
    state: W.state, minimizing: W.minimizing, minimized: W._minimized,
  };
  played.forEach(a => { a.playState = 'finished'; });
  const uiBefore = ui.length, playedBefore = played.length;
  emit('state', { maximized: false, focused: false, minimized: true });
  emit('restored');
  emit('state', { maximized: false, focused: true, minimized: false });
  const apiRestore = { uiAdded: ui.slice(uiBefore), playedAdded: played.length - playedBefore, opacity: win.style.opacity, state: W.state };
  console.log(JSON.stringify({ afterRestore, apiRestore }));
})().catch(e => { console.error(e); process.exit(1); });
"""
        result = subprocess.run([node, "-e", script], capture_output=True, text=True,
                                encoding="utf-8", cwd=str(ROOT), timeout=30)
        if result.returncode != 0:
            raise AssertionError(result.stderr or result.stdout)
        out = json.loads(result.stdout)
        r = out["afterRestore"]
        self.assertFalse(r["minimizingAfterTimeout"], "the 3 s minimising flag must have expired")
        self.assertTrue(r["minimizedFlag"])
        self.assertEqual(r["nativeAfterMin"], [["minimize", None]])
        self.assertTrue(r["minAnimCancelled"], "the forwards-filled minimise animation must be cancelled")
        self.assertEqual(r["opacity"], "")
        self.assertEqual(r["transform"], "")
        self.assertEqual(r["ui"], [["win-minimize", {"id": "files"}], ["win-restored", {"id": "files"}]])
        self.assertEqual(r["playedCount"], 2)
        self.assertEqual(r["restoreFrames"][0]["opacity"], 0)
        self.assertEqual(r["restoreFrames"][1]["opacity"], 1)
        self.assertEqual(r["state"], "open")
        self.assertFalse(r["minimizing"])
        self.assertFalse(r["minimized"])
        # A window minimised from the dock (API, no page animation) restores
        # without a phantom pulse or animation.
        a = out["apiRestore"]
        self.assertEqual(a["uiAdded"], [])
        self.assertEqual(a["playedAdded"], 0)
        self.assertEqual(a["opacity"], "")
        self.assertEqual(a["state"], "open")


class UiRuntimeTests(unittest.TestCase):
    """Execute L.esc and the L.ui RPC bridge from lumina.js in Node."""

    @classmethod
    def setUpClass(cls):
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node is required for UI runtime checks")
        script = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync('src/ui/js/lumina.js', 'utf8');
function makeEl(tag) {
  const e = { tagName: (tag || 'div').toUpperCase(), children: [], attrs: {}, dataset: {},
    style: { setProperty() {}, getPropertyValue() { return ''; } },
    classList: { _s: new Set(), add(...n) { n.forEach(x => this._s.add(x)); }, remove(...n) { n.forEach(x => this._s.delete(x)); },
      toggle(n, on) { on = on === undefined ? !this._s.has(n) : !!on; on ? this._s.add(n) : this._s.delete(n); return on; },
      contains(n) { return this._s.has(n); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k]; },
    appendChild(c) { this.children.push(c); return c; }, remove() {}, addEventListener() {}, focus() {},
    querySelector() { return null; }, querySelectorAll() { return []; } };
  let html = '';
  Object.defineProperty(e, 'innerHTML', { get() { return html; }, set(v) { html = String(v); } });
  Object.defineProperty(e, 'className', { get() { return [...e.classList._s].join(' '); }, set(v) { e.classList._s = new Set(String(v).split(/\s+/).filter(Boolean)); } });
  return e;
}
const root = makeEl('html'), body = makeEl('body');
const document = { documentElement: root, body, createElement: makeEl, querySelector() { return null; },
  querySelectorAll() { return []; }, addEventListener() {}, removeEventListener() {} };
const context = vm.createContext({ document, console, URL, URLSearchParams, location: { search: '', origin: 'http://127.0.0.1' },
  screen: { width: 1280, height: 800 }, innerWidth: 1280, innerHeight: 800,
  setTimeout: () => 1, clearTimeout() {}, setInterval() { return 1; }, clearInterval() {}, requestAnimationFrame() { return 1; },
  cancelAnimationFrame() {}, addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  localStorage: { _d: {}, getItem(k) { return this._d[k] ?? null; }, setItem(k, v) { this._d[k] = String(v); } } });
context.window = context;
vm.runInContext(src, context, { filename: 'lumina.js' });
const L = context.Lumina;
const calls = [];
L.post = (path, body) => { calls.push([path, body]); return Promise.resolve({ ok: true }); };
L.ui('start');
L.ui('menu', { x: 1 });
L.ui('dockrect', { rects: [] });
const out = { esc: L.esc('<&>"\''), calls, uiType: typeof L.ui };
console.log(JSON.stringify(out));
"""
        result = subprocess.run([node, "-e", script], capture_output=True, text=True,
                                encoding="utf-8", cwd=str(ROOT), timeout=30)
        if result.returncode != 0:
            raise AssertionError(result.stderr or result.stdout)
        cls.out = json.loads(result.stdout)

    def test_esc_escapes_html_metacharacters(self):
        self.assertEqual(self.out["esc"], "&lt;&amp;&gt;&quot;&#39;")

    def test_ui_rpc_posts_command_and_extra_payload(self):
        self.assertEqual(self.out["uiType"], "function")
        self.assertEqual(self.out["calls"], [
            ["/api/ui", {"cmd": "start"}],
            ["/api/ui", {"cmd": "menu", "x": 1}],
            ["/api/ui", {"cmd": "dockrect", "rects": []}],
        ])


class OverlayOpenCloseTests(unittest.TestCase):
    """LUMI-130: opening one overlay panel must never leave another one visible.

    Runs the real overlay.html script in Node with a small DOM stub and a
    controllable requestAnimationFrame queue, so a delayed show callback can be
    interrupted by another open/close exactly as it can in the live shell.
    """

    @classmethod
    def setUpClass(cls):
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node is required for overlay open/close checks")
        script = r"""
const fs = require('fs'), vm = require('vm');
const file = process.argv[1] || 'src/ui/overlay.html';
const html = fs.readFileSync(file, 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const src = scripts[scripts.length - 1];

function makeClassList() {
  const s = new Set();
  return {
    add(...n) { n.forEach(x => s.add(x)); },
    remove(...n) { n.forEach(x => s.delete(x)); },
    toggle(n, on) { on = on === undefined ? !s.has(n) : !!on; on ? s.add(n) : s.delete(n); return on; },
    contains(n) { return s.has(n); },
  };
}
function makeEl(id) {
  const e = {
    id: id || '', dataset: {}, style: { setProperty() {}, getPropertyValue() { return ''; } },
    classList: makeClassList(), children: [],
    value: '', textContent: '', innerHTML: '', offsetWidth: 0, offsetLeft: 0, offsetTop: 0, offsetParent: null, scrollHeight: 0,
    addEventListener() {}, removeEventListener() {}, focus() {}, blur() {}, click() {},
    setAttribute() {}, getAttribute() { return null; }, removeAttribute() {},
    appendChild(c) { this.children.push(c); return c; }, prepend(c) { this.children.unshift(c); return c; },
    insertAdjacentHTML() {}, remove() {}, contains() { return false; }, closest() { return null; },
    querySelector() { return makeEl(); }, querySelectorAll() { return []; },
    getBoundingClientRect() { return { left: 0, top: 0, width: 0, height: 0, right: 0, bottom: 0 }; },
    scrollIntoView() {}, setSelectionRange() {},
  };
  e.parentElement = e;
  return e;
}
function makeContext() {
  const els = {};
  const document = {
    documentElement: makeEl('html'), body: makeEl('body'),
    getElementById(id) { return els[id] || (els[id] = makeEl(id)); },
    createElement(tag) { return makeEl(tag); },
    querySelector() { return null; }, querySelectorAll() { return []; },
    addEventListener() {}, removeEventListener() {}, hasFocus() { return true; },
  };
  let rafQ = [], rafId = 0;
  const timers = new Map(); let timerId = 0;
  const nativeCalls = [];
  const L = {
    settings: { theme: 'dark', startPinned: [], pinned: [] }, geom: { x: 0, y: 0, w: 1280, h: 720 },
    icon() { return ''; }, tr(k, en) { return en || k; }, bdi(s) { return s; }, esc(s) { return s; },
    isRTL() { return false; }, appIcon() { return ''; }, appName(a) { return (a && a.name) || ''; },
    rel() { return ''; }, date() { return ''; }, time() { return ''; }, locale() { return 'en-GB'; },
    weekStart() { return 1; }, num(n) { return String(n); }, bytes() { return ''; },
    on() {}, emit() {},
    native(cmd, extra) { nativeCalls.push([cmd, extra]); },
    ui() { return Promise.resolve({ ok: true }); },
    get() { return Promise.resolve([]); }, post() { return Promise.resolve({ ok: true }); },
    init() { return new Promise(() => {}); },
    menu() { return makeEl(); }, closeMenu() {}, app() {}, launch() {}, notify() {}, dialog() { return Promise.resolve(false); },
    log() {}, imgFail() {}, ripple() {}, debounce(fn) { return fn; }, motion: { on() { return false; } }, motionOn() { return false; },
  };
  const context = vm.createContext({
    document, console, L, Lumina: L,
    screen: { width: 1280, height: 720 }, innerWidth: 1280, innerHeight: 720,
    location: { search: '', origin: 'http://127.0.0.1:7700' }, navigator: { language: 'en-GB' },
    localStorage: { getItem() { return null; }, setItem() {} },
    requestAnimationFrame(cb) { rafQ.push(cb); return ++rafId; },
    cancelAnimationFrame(id) { rafQ[id - 1] = null; },
    setTimeout(cb) { timers.set(++timerId, cb); return timerId; },
    clearTimeout(id) { timers.delete(id); },
    setInterval() { return 1; }, clearInterval() {},
    addEventListener() {}, removeEventListener() {},
    matchMedia() { return { matches: false, addEventListener() {} }; },
    URL, URLSearchParams, AbortController,
  });
  context.window = context;
  vm.runInContext(src, context, { filename: 'overlay.html' });
  function flushRaf() {
    for (let round = 0; round < 4; round++) {
      const q = rafQ; rafQ = [];
      q.forEach(cb => { if (cb) cb(); });
    }
  }
  function state() {
    const out = [];
    for (const k of ['start', 'cc', 'notifications', 'search', 'command', 'launchpad', 'taskview', 'power']) {
      const e = els[k];
      if (e && e.classList.contains('show')) out.push(k);
    }
    return out;
  }
  return { context, flushRaf, state, nativeCalls };
}
function scenario(fn) {
  const c = makeContext();
  fn(c.context, c.flushRaf);
  c.flushRaf();
  return { shown: c.state(), overlayRects: c.nativeCalls.filter(x => x[0] === 'overlay').map(x => x[1]) };
}
const results = {
  openStart: scenario(ctx => ctx.open('start')),
  toggleStart: scenario((ctx, flush) => { ctx.open('start'); flush(); ctx.open('start'); }),
  openCc: scenario(ctx => ctx.open('cc')),
  toggleCc: scenario((ctx, flush) => { ctx.open('cc'); flush(); ctx.open('cc'); }),
  raceCcStart: scenario(ctx => { ctx.open('cc'); ctx.open('start'); }),
  raceCcCloseStart: scenario(ctx => { ctx.open('cc'); ctx.close(); ctx.open('start'); }),
  raceStartCc: scenario(ctx => { ctx.open('start'); ctx.open('cc'); }),
  reopenStart: scenario((ctx, flush) => { ctx.open('start'); flush(); ctx.close(); ctx.open('start'); }),
  switchStartCc: scenario((ctx, flush) => { ctx.open('start'); flush(); ctx.open('cc'); }),
  closeStaleRaf: scenario(ctx => { ctx.open('start'); ctx.close(); }),
  closeStaleRafThenCc: scenario((ctx, flush) => { ctx.open('start'); ctx.close(); flush(); ctx.open('cc'); }),
  openStartThenCcThenStart: scenario(ctx => { ctx.open('start'); ctx.open('cc'); ctx.open('start'); }),
};
console.log(JSON.stringify(results));
"""
        result = subprocess.run([node, "-e", script, "src/ui/overlay.html"], capture_output=True, text=True,
                                encoding="utf-8", cwd=str(ROOT), timeout=30)
        if result.returncode != 0:
            raise AssertionError(result.stderr or result.stdout)
        cls.out = json.loads(result.stdout)

    def test_single_panel_open_and_toggle(self):
        self.assertEqual(self.out["openStart"]["shown"], ["start"])
        self.assertEqual(self.out["toggleStart"]["shown"], [])
        self.assertEqual(self.out["openCc"]["shown"], ["cc"])
        self.assertEqual(self.out["toggleCc"]["shown"], [])

    def test_switching_panels_keeps_only_the_last_one(self):
        self.assertEqual(self.out["switchStartCc"]["shown"], ["cc"])
        self.assertEqual(self.out["reopenStart"]["shown"], ["start"])
        self.assertEqual(self.out["openStartThenCcThenStart"]["shown"], ["start"])

    def test_interrupted_show_callback_cannot_reopen_old_panel(self):
        self.assertEqual(self.out["raceCcStart"]["shown"], ["start"])
        self.assertEqual(self.out["raceCcCloseStart"]["shown"], ["start"])
        self.assertEqual(self.out["raceStartCc"]["shown"], ["cc"])
        self.assertEqual(self.out["closeStaleRaf"]["shown"], [])
        self.assertEqual(self.out["closeStaleRafThenCc"]["shown"], ["cc"])

    def test_overlay_window_rect_matches_open_panel(self):
        self.assertEqual(self.out["openStart"]["overlayRects"][-1],
                         {"show": True, "full": False, "rect": [0, 30, 1280, 690]})
        self.assertEqual(self.out["openCc"]["overlayRects"][-1],
                         {"show": True, "full": False, "rect": [880, 30, 400, 690]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
