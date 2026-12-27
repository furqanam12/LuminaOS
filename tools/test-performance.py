#!/usr/bin/env python3
"""Isolated performance regressions; run with Python, without GTK, pwd or psutil."""
import ast
import collections
import concurrent.futures
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from html.parser import HTMLParser
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"
TREE = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
FUNCTIONS = {
    "performance_patch", "read_json", "write_json", "get_settings", "set_settings",
    "wallpaper_file", "cpu_load", "stats", "apply_window_shadows", "_effective_motion",
    "_inside_dir", "_is_image_name",
}
GLOBALS = {
    "DEFAULTS", "PERFORMANCE_PRESETS", "PERFORMANCE_KEYS", "BOOL_PERF_KEYS", "MOTION_LEVELS",
    "_MOTION_RANK", "_settings_lock", "_shadow_lock", "_stats_lock", "_stats_cache",
    "_stats_time", "_cpu_previous", "_prev_io", "IMAGE_EXTS",
}
SELECTED = [n for n in TREE.body if
            isinstance(n, ast.FunctionDef) and n.name in FUNCTIONS or
            isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in GLOBALS for t in n.targets)]
CPU = collections.namedtuple("CPU", "user nice system idle iowait irq softirq steal guest guest_nice", defaults=[0] * 10)
SOURCE_LINES = {n.name: n.lineno for n in TREE.body if isinstance(n, ast.FunctionDef)}


def location(name):
    return "src/lib/lumina/api.py:%s" % SOURCE_LINES[name]


def load_api(settings_file, psutil=None, ui=None, home=None):
    namespace = {
        "__name__": "isolated_lumina_api", "json": json, "os": os,
        "threading": threading, "shutil": shutil, "time": time,
        "psutil": psutil or Mock(), "SETTINGS_FILE": str(settings_file),
        "HOME": str(home or Path.home()), "UI": str(ui or (ROOT / "src/ui")),
        "HUB": types.SimpleNamespace(emit=Mock()), "apply_native_theme": Mock(), "sh": Mock(),
    }
    exec(compile(ast.Module(body=SELECTED, type_ignores=[]), str(API), "exec"), namespace)
    if not FUNCTIONS.issubset(namespace) or not GLOBALS.issubset(namespace):
        raise AssertionError("Isolated AST loader is missing required source nodes")
    return namespace


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lumina-performance-")
        self.addCleanup(self.temp.cleanup)
        self.file = Path(self.temp.name) / "settings.json"
        self.ui = Path(self.temp.name) / "ui"
        (self.ui / "img" / "wallpapers").mkdir(parents=True)
        (self.ui / "img" / "wallpapers" / "saved.jpg").write_bytes(b"test")
        self.home = Path(self.temp.name) / "home"
        self.home.mkdir()
        self.api = load_api(self.file, ui=self.ui, home=self.home)
        self.write = Mock(wraps=self.api["write_json"])
        self.api["write_json"] = self.write

    def settings(self, patch_value):
        return self.api["set_settings"](patch_value)

    def assertNoEffects(self):
        self.write.assert_not_called()
        self.api["HUB"].emit.assert_not_called()
        self.api["apply_native_theme"].assert_not_called()

    def test_balanced_and_low_power_expand_authoritatively(self):
        """performance_patch: both presets override conflicting boolean effects."""
        expected = {
            "balanced": dict(transparency=True, dockMagnify=True, perfShadows=True, powerMotionCap="full"),
            "low-power": dict(transparency=False, dockMagnify=False, perfShadows=False, powerMotionCap="subtle"),
        }
        for preset, effects in expected.items():
            with self.subTest(preset=preset):
                request = {"performancePreset": preset, **{k: (not v if isinstance(v, bool) else "off") for k, v in effects.items()}}
                before = dict(request)
                result = self.settings(request)
                self.assertEqual(request, before)
                self.assertEqual(result["performancePreset"], preset)
                self.assertEqual({k: result[k] for k in effects}, effects)
                self.assertEqual(result["wallpaper"], self.api["DEFAULTS"]["wallpaper"])
                self.assertEqual(self.api["HUB"].emit.call_args.args, ("settings", result))
        self.assertEqual(self.write.call_count, 2)

    def test_custom_preserves_current_effects(self):
        """set_settings: custom is a label, not a third expanding preset."""
        low = self.settings({"performancePreset": "low-power"})
        custom = self.settings({"performancePreset": "custom", "accent": "#123456"})
        for key in self.api["PERFORMANCE_KEYS"]:
            self.assertEqual(custom[key], low[key])
        self.assertEqual(custom["accent"], "#123456")
        self.assertEqual(custom["performancePreset"], "custom")
        custom = self.settings({"performancePreset": "custom", "dockMagnify": True})
        self.assertTrue(custom["dockMagnify"])
        self.assertFalse(custom["transparency"])

    def test_accessibility_motion_survives_power_profiles(self):
        """Journey 4 / MP 39.2: power profiles never overwrite accessibility motion."""
        self.settings({"performancePreset": "balanced"})
        s = self.settings({"motionLevel": "off"})
        self.assertEqual((s["motionLevel"], s["effectiveMotionLevel"], s["performancePreset"]), ("off", "off", "balanced"))
        low = self.settings({"performancePreset": "low-power"})
        self.assertEqual(low["motionLevel"], "off")          # saved accessibility choice untouched
        self.assertEqual(low["effectiveMotionLevel"], "off")
        self.assertEqual(low["powerMotionCap"], "subtle")
        # Persisted across a restart
        restarted = load_api(self.file)["get_settings"]()
        self.assertEqual((restarted["motionLevel"], restarted["effectiveMotionLevel"]), ("off", "off"))
        # Returning to Balanced keeps the accessibility preference respected
        back = self.settings({"performancePreset": "balanced"})
        self.assertEqual((back["motionLevel"], back["effectiveMotionLevel"], back["powerMotionCap"]), ("off", "off", "full"))
        # A full-motion user gets power-capped in Low-power, restored in Balanced
        self.settings({"motionLevel": "full"})
        low2 = self.settings({"performancePreset": "low-power"})
        self.assertEqual((low2["motionLevel"], low2["effectiveMotionLevel"]), ("full", "subtle"))
        back2 = self.settings({"performancePreset": "balanced"})
        self.assertEqual((back2["motionLevel"], back2["effectiveMotionLevel"]), ("full", "full"))
        # Changing accessibility motion does not switch the preset label to custom
        self.settings({"performancePreset": "low-power"})
        self.assertEqual(self.settings({"motionLevel": "subtle"})["performancePreset"], "low-power")

    def test_manual_effect_resets_only_on_actual_change(self):
        """performance_patch: unchanged effects and unrelated changes retain preset."""
        for key in sorted(self.api["PERFORMANCE_KEYS"]):
            with self.subTest(effect=key):
                current = self.settings({"performancePreset": "low-power"})
                self.assertEqual(self.settings({key: current[key]})["performancePreset"], "low-power")
                new_value = (not current[key]) if isinstance(current[key], bool) else ("off" if current[key] != "off" else "full")
                changed = self.settings({key: new_value})
                self.assertEqual(changed["performancePreset"], "custom")
                self.assertEqual(changed[key], new_value)
        self.settings({"performancePreset": "balanced"})
        self.assertEqual(self.settings({"clock24": False})["performancePreset"], "balanced")

    def test_invalid_presets_reject_without_side_effects(self):
        """performance_patch: invalid objects, preset names and types are rejected."""
        for value in ("turbo", "", None, False, 1, [], {}):
            with self.subTest(preset=value), self.assertRaises(ValueError):
                self.settings({"performancePreset": value})
        for value in (None, [], "low-power", True):
            with self.subTest(request=value), self.assertRaises(ValueError):
                self.settings(value)
        self.assertNoEffects()
        self.assertFalse(self.file.exists())

    def test_nonboolean_effects_reject_even_with_expanding_preset(self):
        """performance_patch: bool validation must not silently coerce JSON values."""
        for key in sorted(self.api["PERFORMANCE_KEYS"]):
            for value in (0, 1, "false", None, [], {}):
                for preset in (None, "balanced", "low-power"):
                    request = {key: value}
                    if preset:
                        request["performancePreset"] = preset
                    with self.subTest(effect=key, value=value, preset=preset), self.assertRaises(ValueError):
                        self.settings(request)
        self.assertNoEffects()

    def test_default_no_op_does_not_create_file_write_emit_or_apply(self):
        """set_settings: defaults and empty patches do not cause work."""
        for request in ({}, {"performancePreset": "custom"}, {"perfShadows": True},
                        {"transparency": True, "reduceMotion": False}):
            self.assertEqual(self.settings(request), self.api["get_settings"]())
        self.assertNoEffects()
        self.assertFalse(self.file.exists())

    def test_saved_preset_no_op_does_not_touch_file(self):
        """set_settings: repeated preset and unchanged effects avoid disk and events."""
        saved = self.settings({"performancePreset": "low-power"})
        content, mtime = self.file.read_bytes(), self.file.stat().st_mtime_ns
        self.write.reset_mock()
        self.api["HUB"].emit.reset_mock()
        self.api["apply_native_theme"].reset_mock()
        for request in ({}, {"performancePreset": "low-power"}, {"reduceMotion": False},
                        {"dockMagnify": False, "perfShadows": False, "powerMotionCap": "subtle"}):
            self.assertEqual(self.settings(request), saved)
        self.assertNoEffects()
        self.assertEqual(self.file.read_bytes(), content)
        self.assertEqual(self.file.stat().st_mtime_ns, mtime)

    def test_saved_settings_reload_and_restart_semantics(self):
        """get_settings: a fresh namespace restores persisted effects and label."""
        self.settings({"performancePreset": "low-power", "wallpaper": "saved.jpg"})
        saved = self.settings({"transparency": True})
        restarted = load_api(self.file)
        self.assertEqual(restarted["get_settings"](), saved)
        self.assertEqual(saved["performancePreset"], "custom")
        restarted["set_settings"]({"performancePreset": "balanced"})
        final = load_api(self.file)["get_settings"]()
        self.assertEqual(final["performancePreset"], "balanced")
        self.assertEqual(final["wallpaper"], "saved.jpg")
        self.assertTrue(all(final[k] == v for k, v in restarted["PERFORMANCE_PRESETS"]["balanced"].items()))
        self.assertFalse(Path(str(self.file) + ".tmp").exists())

    def test_saved_label_does_not_reexpand_effects_on_restart(self):
        """get_settings: startup loads saved values, not an implicit preset request."""
        self.api["write_json"](str(self.file), {"performancePreset": "balanced", "perfShadows": False})
        restarted = load_api(self.file)
        self.assertFalse(restarted["get_settings"]()["perfShadows"])
        self.assertEqual(restarted["get_settings"]()["performancePreset"], "balanced")

    def test_wallpaper_must_name_a_real_picture(self):
        """set_settings: a missing wallpaper is rejected instead of saved silently."""
        with self.assertRaises(ValueError):
            self.settings({"wallpaper": "missing.jpg"})
        self.assertEqual(self.settings({"wallpaper": "saved.jpg"})["wallpaper"], "saved.jpg")
        # Posting the same, valid value is a no-op, not an error.
        self.settings({"wallpaper": "saved.jpg"})

    def test_user_wallpaper_paths_stay_inside_their_folder(self):
        """wallpaper_file: only bundled names and user: wallpapers are allowed."""
        wf = self.api["wallpaper_file"]
        base = (self.home / ".local/share/lumina/wallpapers").resolve()
        self.assertEqual(Path(wf("user:shot.jpg")), base / "shot.jpg")
        # Traversal, absolute paths and non-images are rejected outright.
        self.assertEqual(wf("user:../../etc/passwd"), "")
        self.assertEqual(wf("user:/etc/passwd"), "")
        self.assertEqual(wf("user:notes.txt"), "")
        self.assertEqual(wf("notes.txt"), "")
        self.assertEqual(wf("../../etc/passwd"), "")
        posix_abs = "/tmp/pic.jpg" if os.name == "posix" else os.path.abspath("pic.jpg")
        self.assertEqual(wf(posix_abs), "")
        self.assertEqual(wf("aurora.jpg"), os.path.realpath(str(self.ui / "img" / "wallpapers" / "aurora.jpg")))

    def test_json_atomic_replace_and_malformed_fallback(self):
        """read_json/write_json: round-trip and corrupt/missing-file defaults."""
        default = {"sentinel": True}
        self.assertIs(self.api["read_json"](str(self.file), default), default)
        self.api["write_json"](str(self.file), {"widgets": True})
        self.assertEqual(self.api["read_json"](str(self.file), {}), {"widgets": True})
        self.file.write_text("{broken", encoding="utf-8")
        self.assertIs(self.api["read_json"](str(self.file), default), default)

    def test_shadow_application_only_updates_shadow_properties(self):
        """apply_window_shadows: never disable compositing or change theme."""
        for enabled in (False, True):
            self.settings({"perfShadows": enabled})
            self.api["sh"].reset_mock()
            with patch.object(shutil, "which", return_value="mock-xfconf-query"):
                self.api["apply_window_shadows"]()
            commands = [call.args[0] for call in self.api["sh"].call_args_list]
            self.assertEqual(len(commands), 3)
            self.assertEqual({c[c.index("-p") + 1] for c in commands}, {
                "/general/show_frame_shadow", "/general/show_popup_shadow", "/general/show_dock_shadow",
            })
            expected = {
                "/general/show_frame_shadow": str(enabled).lower(),
                "/general/show_popup_shadow": str(enabled).lower(),
                "/general/show_dock_shadow": "false",
            }
            for command in commands:
                self.assertEqual(command[:4], ["xfconf-query", "-c", "xfwm4", "-p"])
                self.assertEqual(command[-5:], ["-n", "-t", "bool", "-s", expected[command[4]]])
                self.assertNotIn("use_compositing", " ".join(command))
        self.api["sh"].reset_mock()
        with patch.object(shutil, "which", return_value=None):
            self.api["apply_window_shadows"]()
        self.api["sh"].assert_not_called()

    def test_native_effect_change_invokes_actual_shadow_function(self):
        """apply_native_theme: shadow-only patch executes only shadow commands."""
        node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "apply_native_theme")
        original = self.api["apply_native_theme"]
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(API), "exec"), self.api)
        for enabled in (False, True):
            self.api["sh"].reset_mock()
            with patch.object(shutil, "which", return_value="mock-xfconf-query"):
                self.settings({"perfShadows": enabled})
            self.assertEqual(self.api["sh"].call_count, 3)
            self.assertTrue(all("shadow" in c.args[0][4] for c in self.api["sh"].call_args_list))
            values = {c.args[0][4]: c.args[0][-1] for c in self.api["sh"].call_args_list}
            self.assertEqual(values, {
                "/general/show_frame_shadow": str(enabled).lower(),
                "/general/show_popup_shadow": str(enabled).lower(),
                "/general/show_dock_shadow": "false",
            })
        self.api["apply_native_theme"] = original

    def test_shell_startup_explicitly_applies_saved_shadows(self):
        """src/bin/lumina-shell:176 apply_initial runs saved perfShadows on startup."""
        shell_file = ROOT / "src/bin/lumina-shell"
        tree = ast.parse(shell_file.read_text(encoding="utf-8"), filename=str(shell_file))
        shell = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Shell")
        initial = next(n for n in shell.body if isinstance(n, ast.FunctionDef) and n.name == "apply_initial")
        namespace = {"api": types.SimpleNamespace(get_settings=self.api["get_settings"],
                                                  apply_native_theme=Mock(), apply_brightness=Mock(), apply_blank=Mock()),
                     "threading": threading}
        exec(compile(ast.Module(body=[initial], type_ignores=[]), str(shell_file), "exec"), namespace)
        for enabled in (False, True):
            self.settings({"perfShadows": enabled})
            namespace["apply_initial"](object())
            settings, changed = namespace["api"].apply_native_theme.call_args.args
            self.assertEqual(changed, {"theme": settings["theme"], "perfShadows": enabled})
        startup = next(n for n in shell.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
        self.assertTrue(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                            and isinstance(n.func.value, ast.Name) and n.func.value.id == "self"
                            and n.func.attr == "apply_initial" for n in ast.walk(startup)))


class ShellHotPathTests(unittest.TestCase):
    """LUMI-46: shell hot paths stay lazy and cheap without removing features."""

    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_toast_and_perf_windows_are_created_on_demand(self):
        shell = self.read("src/bin/lumina-shell")
        chrome = shell.split("def _make_chrome(self):", 1)[1].split("def _ensure_toasts(self):", 1)[0]
        self.assertNotIn('ShellWindow(self, "toasts"', chrome)
        self.assertNotIn('ShellWindow(self, "perf"', chrome)
        self.assertIn("def _ensure_toasts(self):", shell)
        self.assertIn("api.HUB.hook(self._on_hub_event)", shell)
        self.assertIn("def _on_hub_event(self, event, data):", shell)
        self.assertIn("self._flush_toast_pending()", shell)
        perf = shell.split('elif cmd == "perf":', 1)[1].split('elif cmd == "log":', 1)[0]
        self.assertIn('ShellWindow(self, "perf", "perf.html"', perf)
        self.assertIn("if self.perf is not None:", perf)

    def test_nudge_skips_hidden_views_and_struts_use_xlib(self):
        shell = self.read("src/bin/lumina-shell")
        nudge = shell.split("def _nudge_views(self):", 1)[1].split("def apply_initial(self):", 1)[0]
        self.assertIn("if not w.get_visible():", nudge)
        strut = shell.split("def _set_strut(self, gw, vals):", 1)[1].split("# ------------------------------------------------------------ messages from JS", 1)[0]
        self.assertIn("change_property", strut)
        self.assertIn("_NET_WM_STRUT_PARTIAL", strut)
        self.assertIn("for delay in (80, 400):", shell)
        self.assertIn('if getattr(self, "_revealed", False) and time.monotonic() - getattr(self, "_revealed_at", 0) > 8.0:', nudge)

    def test_overlay_lazy_all_apps_independent_cc_tiles_and_thumbnail_session(self):
        overlay = self.read("src/ui/overlay.html")
        self.assertIn("function renderAllApps()", overlay)
        self.assertIn("if (allListDirty) renderAllApps();", overlay)
        self.assertIn("withTimeout(L.get('/api/audio'), 1500)", overlay)
        self.assertIn("withTimeout(L.get('/api/net'), 1500)", overlay)
        self.assertIn("withTimeout(L.get('/api/bt'), 1500)", overlay)
        self.assertNotIn("t=' + Date.now()", overlay)
        self.assertIn("&t=' + tvToken", overlay)
        self.assertIn("tvToken = Date.now(); renderTaskview();", overlay)
        self.assertIn("e.addEventListener('transitionend', onEnd)", overlay)
        self.assertIn("hideT = setTimeout(finish, 140);", overlay)
        self.assertIn("if (k === lastGeomKey) return;", overlay)
        self.assertIn("tvSig", overlay)
        self.assertIn("encodeURIComponent(x.geom || '')", overlay)
        self.assertIn("content-visibility: auto", self.read("src/ui/css/overlay.css"))

    def test_desktop_widgets_refresh_less_and_skip_unchanged_writes(self):
        desktop = self.read("src/ui/desktop.html")
        self.assertIn("s.performancePreset === 'low-power' ? 20000 : 10000", desktop)
        self.assertIn("setInterval(loadIcons, 60000)", desktop)
        self.assertIn("function scheduleTick(s)", desktop)
        self.assertIn("const nextMinute = d.getTime() - d.getTime() % 60000 + 60000;", desktop)
        self.assertIn("if (widgetTickTimer === null) scheduleTick(s);", desktop)
        self.assertNotIn("setInterval(tick, 1000)", desktop)
        self.assertIn("if (line === W.spark) return;", desktop)
        self.assertIn("Math.abs(num - W.lastNum[id]) < tol", desktop)
        self.assertIn("toFixed(1) + '%', 0.5)", desktop)
        self.assertIn("if (w.style.getPropertyValue('--wg-shift') !== shiftVal)", desktop)

    def test_topbar_polling_intervals_are_relaxed(self):
        topbar = self.read("src/ui/topbar.html")
        self.assertIn("(L.settings && L.settings.performancePreset) === 'low-power' ? 60000 : 30000", topbar)
        self.assertIn("batTimer = setTimeout(refreshBattery, 60000);", topbar)
        self.assertNotIn("? 60000 : 20000", topbar)

    def test_dock_hover_and_geom_are_cheap_on_software_gpu(self):
        dock = self.read("src/ui/dock.html")
        self.assertIn('<body data-blur-scale="0.5">', dock)
        self.assertIn("html.software-gpu .it:hover .ic", dock)
        shared = self.read("src/ui/js/lumina.js")
        self.assertIn("sys.gpuRenderer", shared)
        self.assertIn("!!sys.softwareGL", shared)
        self.assertIn("if (mx != null && magnifyEnabled()) { scheduleGlass(); return; }", dock)
        self.assertIn("if (k === lastGeomKey) return;", dock)
        self.assertIn("updateGlass(); }, 200);", dock)
        self.assertIn("['start', 'search', 'taskview', 'launchpad'].includes(el.dataset.key)", dock)
        self.assertIn("function desiredDockH()", dock)
        self.assertIn("function syncDockHeight(force)", dock)
        self.assertIn("L.native('dockh', { h: want });", dock)
        self.assertIn("if (dockH < 340) { menuOpen = true; syncDockHeight(true); setTimeout(openMenu, 120); }", dock)
        shell = self.read("src/bin/lumina-shell")
        self.assertIn("def _set_dock_height(self, h):", shell)
        self.assertIn('elif cmd == "dockh":', shell)
        self.assertIn('DH = getattr(self, "_dock_h", 340)', shell)
        self.assertIn('<body data-blur-scale="0.25">', self.read("src/ui/topbar.html"))
        js = self.read("src/ui/js/lumina.js")
        self.assertIn("const bs = Number((document.body && document.body.dataset && document.body.dataset.blurScale) || 1);", js)

    def test_lazy_toast_queue_and_dock_height_logic(self):
        shell_file = ROOT / "src/bin/lumina-shell"
        tree = ast.parse(shell_file.read_text(encoding="utf-8"), filename=str(shell_file))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Shell")
        names = {"_on_hub_event", "_toast_event", "_flush_toast_pending", "_set_dock_height"}
        methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({m.name for m in methods}, names)
        ns = {"GLib": types.SimpleNamespace(idle_add=lambda fn, *a: fn(*a)), "time": time}
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(shell_file), "exec"), ns)

        class Dock:
            def __init__(self):
                self.calls = []

            def move(self, *a):
                self.calls.append(("move", a))

            def set_size_request(self, *a):
                self.calls.append(("size", a))

            def resize(self, *a):
                self.calls.append(("resize", a))

            def send(self, ev, data):
                self.calls.append(("send", ev, data))

        class Dummy:
            pass

        d = Dummy()
        for name in names:
            setattr(d, name, types.MethodType(ns[name], d))
        d.toasts = None
        d._chrome_made = True
        d._toast_ready = False
        d._toast_pending = []
        d._last_audio = None
        d._last_bri = 50
        created = []

        def ensure():
            created.append(1)
            d.toasts = types.SimpleNamespace(send=lambda ev, data: sent.append((ev, data)))

        sent = []
        d._ensure_toasts = ensure
        d._toast_event("notification", {"n": {"id": 1}, "silent": False})
        self.assertEqual(created, [1])
        self.assertEqual(len(d._toast_pending), 1)
        d._toast_event("audio", {"volume": 60, "muted": False})
        self.assertEqual(d._last_audio, {"volume": 60, "muted": False})
        self.assertEqual(d._toast_pending[-1], ("audio", {"volume": 60, "muted": False}))
        d._flush_toast_pending()
        self.assertEqual([e for e, _ in sent], ["notification", "audio"])
        self.assertEqual(d._toast_pending, [])
        calls = []
        d._toast_event = lambda *a: calls.append(a)
        d._on_hub_event("settings", {"brightness": 50})
        d._on_hub_event("settings", {"theme": "light", "brightness": 50})
        d._on_hub_event("audio", {"volume": 60, "muted": False})
        self.assertEqual(calls, [])
        d._on_hub_event("settings", {"brightness": 70})
        d._on_hub_event("notification", {"n": {"id": 2}, "silent": True})
        self.assertEqual(calls, [("settings", {"brightness": 70})])
        d.dock = Dock()
        d._dock_h = 340
        d.geo = {"dockH": 340}
        d.geom = lambda: (0, 0, 1024, 768)
        d._set_dock_height(148)
        self.assertEqual(d._dock_h, 148)
        self.assertEqual(d.geo["dockH"], 148)
        self.assertIn(("move", (0, 620)), d.dock.calls)
        self.assertIn(("size", (1024, 148)), d.dock.calls)
        self.assertIn(("send", "geom", d.geo), d.dock.calls)
        d._set_dock_height(148)
        self.assertEqual(len(d.dock.calls), 4)
        d._set_dock_height(999)
        self.assertEqual(d._dock_h, 340)

    def test_taskview_toasts_and_perf_overlay_avoid_repeated_work(self):
        task = self.read("src/ui/taskview.html")
        self.assertIn("tvToken = Date.now();", task)
        self.assertIn("&t=' + tvToken", task)
        self.assertIn("encodeURIComponent(w.geom || '')", task)
        self.assertIn("w.geom]", task)
        self.assertNotIn("t=' + Date.now()", task)
        toasts = self.read("src/ui/toasts.html")
        self.assertIn("seenNotifs", toasts)
        perf = self.read("src/ui/perf.html")
        self.assertNotIn("transition: transform .4s", perf)
        self.assertIn("if (document.hidden)", perf)
        self.assertIn("if (lastBar[id] === s) return;", perf)
        api = self.read("src/lib/lumina/api.py")
        self.assertIn("def hook(self, fn):", api)
        self.assertIn('g = str(q.get("g", ""))[:40]', api)
        self.assertIn("key = (xid, w, g)", api)
        self.assertIn("if cached and now - cached[0] < 5.0:", api)
        self.assertIn('if action == "close":', api)
        self.assertIn("_WINTHUMB_CACHE.pop(k, None)", api)
        shell = self.read("src/bin/lumina-shell")
        self.assertIn('"geom": "%d,%d,%d,%d" % (gx, gy, gw, gh),', shell)


class ShellStartupPerfTests(unittest.TestCase):
    """LUMI-105: shell startup/idle cost stays lazy, ordered and bounded."""

    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def shell_tree(self):
        shell_file = ROOT / "src/bin/lumina-shell"
        return shell_file, ast.parse(shell_file.read_text(encoding="utf-8"), filename=str(shell_file))

    def test_api_import_is_deferred_until_after_the_splash_is_painted(self):
        shell_file, tree = self.shell_tree()
        source = shell_file.read_text(encoding="utf-8")
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, "lumina", "lumina.api must not be imported at module load")
                self.assertNotIn("api", [a.name for a in node.names])
        self.assertIn("api = None", source)
        load = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_load_api")
        self.assertTrue(any(isinstance(n, ast.ImportFrom) and n.module == "lumina" for n in ast.walk(load)))
        pump = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_pump_events")
        self.assertTrue(pump.body)
        splash = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SplashWindow")
        assets = next(n for n in splash.body if isinstance(n, ast.FunctionDef) and n.name == "_ensure_assets")
        self.assertFalse(any(isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                             and n.value.id == "api" for n in ast.walk(assets)),
                         "splash assets must not depend on the deferred api module")
        self.assertIn('os.path.join(UI, "img", "apps", "logo.svg")', source)
        shell = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Shell")
        init = next(n for n in shell.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
        calls = []
        for node in ast.walk(init):
            if isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Name) and fn.id in ("SplashWindow", "_load_api", "_pump_events"):
                    calls.append((node.lineno, fn.id))
                elif isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == "api" and fn.attr == "serve":
                    calls.append((node.lineno, "api.serve"))
        order = [name for _, name in sorted(calls)]
        self.assertIn("SplashWindow", order)
        self.assertIn("_load_api", order)
        self.assertIn("api.serve", order)
        self.assertLess(order.index("SplashWindow"), order.index("_load_api"))
        self.assertLess(order.index("_load_api"), order.index("api.serve"))
        self.assertLess(order.index("SplashWindow"), order.index("_pump_events"))

    def test_startup_avoids_duplicate_token_and_settings_reads(self):
        shell_file, tree = self.shell_tree()
        shell = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Shell")
        init = next(n for n in shell.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
        attrs = [n.attr for n in ast.walk(init) if isinstance(n, ast.Attribute)
                 and isinstance(n.value, ast.Name) and n.value.id == "api"]
        self.assertNotIn("ensure_token", attrs, "api.serve() already rotates and writes the token")
        self.assertEqual(attrs.count("get_settings"), 1, "settings are loaded once and passed to apply_initial")
        initial_calls = [n for n in ast.walk(init) if isinstance(n, ast.Call)
                         and isinstance(n.func, ast.Attribute) and n.func.attr == "apply_initial"]
        self.assertEqual(len(initial_calls), 1)
        self.assertTrue(initial_calls[0].args, "__init__ passes the settings it already loaded")
        apply_initial = next(n for n in shell.body if isinstance(n, ast.FunctionDef) and n.name == "apply_initial")
        self.assertEqual([a.arg for a in apply_initial.args.args], ["self", "s"])
        self.assertIsInstance(apply_initial.args.defaults[0], ast.Constant)
        self.assertIsNone(apply_initial.args.defaults[0].value)
        namespace = {"api": types.SimpleNamespace(get_settings=Mock(return_value={"theme": "light"}),
                                                  DEFAULTS={"theme": "dark"},
                                                  apply_native_theme=Mock(), apply_brightness=Mock(), apply_blank=Mock()),
                     "threading": threading}
        exec(compile(ast.Module(body=[apply_initial], type_ignores=[]), str(shell_file), "exec"), namespace)
        namespace["apply_initial"](object(), {"theme": "light", "perfShadows": False})
        namespace["api"].get_settings.assert_not_called()
        self.assertEqual(namespace["api"].apply_native_theme.call_args.args[1],
                         {"theme": "light", "perfShadows": False})
        namespace["apply_initial"](object())
        namespace["api"].get_settings.assert_called_once_with()
        namespace["api"].get_settings.side_effect = RuntimeError("broken settings")
        namespace["apply_initial"](object())
        self.assertEqual(namespace["api"].apply_native_theme.call_args.args[0], {"theme": "dark"})

    def test_splash_clock_pauses_during_blocked_startup_and_releases_surfaces(self):
        shell_file, tree = self.shell_tree()
        splash = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SplashWindow")
        names = {"_tick", "_release", "fade_out"}
        methods = [n for n in splash.body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({m.name for m in methods}, names)
        now = [100.0]

        class FakeTime:
            @staticmethod
            def monotonic():
                return now[0]

        class FakeGLib:
            @staticmethod
            def timeout_add(ms, fn, *a):
                return 7

        ns = {"time": FakeTime, "GLib": FakeGLib}
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(shell_file), "exec"), ns)

        class Splash:
            pass

        s = Splash()
        s.FADE_MS = 0.42
        for m in methods:
            setattr(s, m.name, types.MethodType(ns[m.name], s))
        s.t0 = 100.0
        s._last_tick = 100.0
        s._last_draw = 0.0
        s.fade_t0 = None
        s._timer = 7
        s._key = (1024, 768)
        s._bg = object(); s._blooms = {"rose": object()}; s._halo = object()
        s._logo = object(); s._logo_sw = object(); s._text = {"word": object()}
        s._lay = {"s": 1.0}; s._probe = object()
        draws = []
        s.queue_draw = lambda: draws.append(now[0])
        destroyed = []
        s.destroy = lambda: destroyed.append(True)
        s.shell = types.SimpleNamespace(splash=s)

        def tick(t):
            now[0] = t
            s._last_tick = t
            return s._tick()

        now[0] = 100.016
        self.assertTrue(s._tick())
        self.assertAlmostEqual(s.t0, 100.0)
        self.assertEqual(len(draws), 1)
        # A 2 s block (API import / WebKit view creation) pauses the entrance
        # instead of skipping it: t0 moves forward by the blocked gap.
        now[0] = 102.016
        self.assertTrue(s._tick())
        self.assertAlmostEqual(s.t0, 102.0)
        self.assertAlmostEqual(now[0] - s.t0, 0.016)
        # After the entrance the splash breathes at ~12 fps, not 60.
        self.assertTrue(tick(103.7))
        self.assertEqual(len(draws), 3)
        self.assertTrue(tick(103.72))
        self.assertEqual(len(draws), 3, "sub-80 ms ticks are throttled once settled")
        self.assertTrue(tick(103.8))
        self.assertEqual(len(draws), 4)
        # A blocked main loop during the fade pauses the fade too.
        s.fade_t0 = 200.0
        s._last_tick = 200.0
        now[0] = 200.5
        self.assertTrue(s._tick())
        self.assertAlmostEqual(s.fade_t0, 200.5)
        self.assertEqual(destroyed, [])
        # Fade completes: surfaces are released and the shell drops the splash.
        now[0] = 200.5 + s.FADE_MS + 0.001
        s._last_tick = now[0]
        self.assertFalse(s._tick())
        self.assertEqual(destroyed, [True])
        self.assertIsNone(s._timer)
        self.assertIsNone(s._bg)
        self.assertEqual(s._blooms, {})
        self.assertIsNone(s._halo)
        self.assertIsNone(s._logo)
        self.assertIsNone(s._logo_sw)
        self.assertEqual(s._text, {})
        self.assertEqual(s._lay, {})
        self.assertIsNone(s._probe)
        self.assertIsNone(s._key)
        self.assertIsNone(s.shell.splash)

    def test_pump_events_processes_gtk_events_until_painted_or_timeout(self):
        shell_file, tree = self.shell_tree()
        pump = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_pump_events")
        clock = [0.0]

        class FakeTime:
            @staticmethod
            def monotonic():
                return clock[0]

            @staticmethod
            def sleep(dt):
                clock[0] += dt

        class FakeGtk:
            pending = True
            iterations = 0

            @classmethod
            def main_iteration_do(cls, blocking):
                cls.iterations += 1
                if not cls.pending:
                    return False
                clock[0] += 0.005
                return True

        ns = {"time": FakeTime, "Gtk": FakeGtk}
        exec(compile(ast.Module(body=[pump], type_ignores=[]), str(shell_file), "exec"), ns)
        FakeGtk.iterations = 0
        ns["_pump_events"](500, until=lambda: FakeGtk.iterations >= 3)
        self.assertEqual(FakeGtk.iterations, 3, "stops as soon as the splash reports its first paint")
        FakeGtk.iterations = 0
        clock[0] = 0.0
        ns["_pump_events"](30)
        self.assertEqual(FakeGtk.iterations, 6, "bounded by the timeout when nothing paints")
        FakeGtk.pending = False
        FakeGtk.iterations = 0
        clock[0] = 0.0
        ns["_pump_events"](20)
        self.assertEqual(FakeGtk.iterations, 5, "idle iterations sleep briefly instead of spinning")
        self.assertGreaterEqual(clock[0], 0.02)
        ns["_pump_events"](10, until=lambda: (_ for _ in ()).throw(RuntimeError("boom")))

    def test_layout_coalesces_strut_updates_and_skips_them_without_chrome(self):
        shell_file, tree = self.shell_tree()
        shell = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Shell")
        layout = next(n for n in shell.body if isinstance(n, ast.FunctionDef) and n.name == "layout")
        timers = {}
        next_id = [1]

        class FakeGLib:
            @staticmethod
            def timeout_add(ms, fn, *a):
                tid = next_id[0]
                next_id[0] += 1
                timers[tid] = (ms, fn)
                return tid

            @staticmethod
            def source_remove(tid):
                timers.pop(tid, None)

        ns = {"GLib": FakeGLib}
        exec(compile(ast.Module(body=[layout], type_ignores=[]), str(shell_file), "exec"), ns)

        class Win:
            def __init__(self):
                self.calls = []

            def move(self, *a):
                self.calls.append(("move", a))

            def resize(self, *a):
                self.calls.append(("resize", a))

            def set_size_request(self, *a):
                self.calls.append(("size", a))

            def get_window(self):
                return object()

            def send(self, *a):
                self.calls.append(("send", a))

        class LayoutShell:
            pass

        sh = LayoutShell()
        sh.geom = lambda: (0, 0, 1024, 768)
        sh.desktop = Win()
        sh.topbar = None
        sh.dock = None
        sh.overlay = None
        sh.toasts = None
        sh._place_toasts = lambda: None
        sh._place_overlay = lambda *a: None
        sh._overlay_rect = None
        sh._overlay_full = False
        struts = []
        sh._set_strut = lambda gw, vals: struts.append(vals)
        sh.layout = types.MethodType(ns["layout"], sh)
        sh.layout()
        self.assertEqual(timers, {}, "no strut timer before the top bar and dock exist")
        sh.topbar = Win()
        sh.dock = Win()
        sh.layout()
        self.assertEqual(len(timers), 1)
        first = next(iter(timers))
        sh.layout()
        self.assertEqual(len(timers), 1, "a second layout replaces the pending strut timer")
        self.assertNotIn(first, timers)
        tid, (ms, fn) = next(iter(timers.items()))
        self.assertEqual(ms, 500)
        fn()
        timers.pop(tid, None)  # GLib drops a one-shot source when it returns False
        self.assertEqual(timers, {})
        self.assertIsNone(sh._strut_timer)
        self.assertEqual(len(struts), 2)
        self.assertEqual(struts[0][2], 30)
        self.assertEqual(struts[1][3], 76)

    def test_splash_grain_tile_is_built_at_c_bytes_speed(self):
        shell = self.read("src/bin/lumina-shell")
        self.assertIn("_GRAIN_ALPHA = bytes(i % 9 for i in range(256))", shell)
        self.assertIn("_GRAIN_BIT = bytes(1 if (i >> 4) & 1 else 0 for i in range(256))", shell)
        self.assertIn("rnd = random.Random(0x5EED1234).randbytes(n)", shell)
        self.assertIn("alphas = rnd.translate(_GRAIN_ALPHA)", shell)
        self.assertIn("bits = rnd.translate(_GRAIN_BIT)", shell)
        self.assertIn("pix[3::4] = alphas", shell)
        self.assertIn("white = bytes(map(operator.mul, alphas, bits))", shell)
        self.assertNotIn("def nxt():", shell)
        self.assertNotIn("rnd = (rnd * 1103515245 + 12345) & 0x7FFFFFFF", shell)
        alpha = bytes(i % 9 for i in range(256))
        bit = bytes(1 if (i >> 4) & 1 else 0 for i in range(256))
        self.assertEqual(len(alpha), 256)
        self.assertEqual(max(alpha), 8)
        self.assertEqual(set(bit), {0, 1})
        sample = bytes(range(256))
        alphas = sample.translate(alpha)
        bits = sample.translate(bit)
        for a, b in zip(alphas, bits):
            self.assertEqual(a if b else 0, a * b)


class StatsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lumina-stats-")
        self.addCleanup(self.temp.cleanup)
        self.ps = Mock()
        self.ps.cpu_times.side_effect = lambda percpu=False: self.cores if percpu else self.cpu
        self.ps.disk_io_counters.side_effect = lambda: self.io
        self.ps.net_io_counters.side_effect = lambda: self.net
        self.ps.virtual_memory.return_value = types.SimpleNamespace(total=1000, available=400, percent=60)
        self.ps.swap_memory.return_value = types.SimpleNamespace(total=200, used=20)
        self.ps.pids.return_value = [101, 102]
        self.ps.boot_time.return_value = 10
        self.ps.cpu_freq.return_value = types.SimpleNamespace(current=2400)
        self.cpu = CPU(user=10, system=10, idle=80)
        self.cores = [self.cpu, self.cpu]
        self.io = types.SimpleNamespace(read_bytes=100, write_bytes=200)
        self.net = types.SimpleNamespace(bytes_recv=300, bytes_sent=400)
        self.now = 100.0
        self.api = load_api(Path(self.temp.name) / "settings.json", self.ps)
        self.addCleanup(patch.stopall)
        patch.object(time, "monotonic", side_effect=lambda: self.now).start()
        patch.object(shutil, "disk_usage", return_value=types.SimpleNamespace(total=10000, used=4000)).start()

    def advance(self, dt=1):
        self.now += dt
        self.cpu = self.cpu._replace(user=self.cpu.user + 30, idle=self.cpu.idle + 70)
        self.cores = [self.cpu, self.cpu]

    def threaded_sample(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(lambda: (threading.current_thread(), self.api["stats"]())).result(timeout=5)

    def test_first_sample_unknown_then_shared_cpu_deltas_across_request_threads(self):
        """MP 9.2: unknown is not zero; later request threads share the CPU baseline."""
        first_thread, first = self.threaded_sample()
        self.assertIsNone(first["cpu"])
        self.assertFalse(first["cpuReady"])
        self.assertTrue(first["cpuAvailable"])
        self.assertEqual(first["percpu"], [None, None])
        for key in ("diskRead", "diskWrite", "netRecv", "netSent"):
            self.assertIsNone(first[key])
        self.advance()
        second_thread, second = self.threaded_sample()
        self.assertIsNot(first_thread, second_thread)
        self.assertEqual(second["cpu"], 30)
        self.assertTrue(second["cpuReady"])
        self.assertEqual(second["percpu"], [30, 30])
        self.advance()
        _, third = self.threaded_sample()
        self.assertEqual(third["cpu"], 30)
        self.ps.cpu_percent.assert_not_called()

    def test_thread_safe_shared_sample_once_per_second(self):
        """stats: simultaneous consumers sample exactly once per one-second bucket."""
        def burst():
            barrier = threading.Barrier(16)
            def request(_):
                barrier.wait(timeout=5)
                return self.api["stats"]()
            with concurrent.futures.ThreadPoolExecutor(max_workers=16) as executor:
                return list(executor.map(request, range(16)))
        first = burst()
        self.assertTrue(all(x is first[0] for x in first))
        self.assertEqual(self.ps.cpu_times.call_count, 2)
        self.assertEqual(self.ps.disk_io_counters.call_count, 1)
        self.advance(.999)
        self.assertIs(self.api["stats"](), first[0])
        self.assertEqual(self.ps.cpu_times.call_count, 2)
        self.now = 101.0
        second = burst()
        self.assertTrue(all(x is second[0] for x in second))
        self.assertIsNot(first[0], second[0])
        for method in (self.ps.disk_io_counters, self.ps.net_io_counters, self.ps.virtual_memory,
                       self.ps.swap_memory, self.ps.pids, self.ps.cpu_freq):
            self.assertEqual(method.call_count, 2)
        self.assertEqual(self.ps.cpu_times.call_count, 4)

    def test_cpu_guest_exclusion_iowait_and_reset(self):
        """cpu_load: exclude guest, iowait as idle, unknown/reset is None (not 0)."""
        load = self.api["cpu_load"]
        baseline = CPU()
        current = CPU(user=20, nice=10, system=10, idle=40, iowait=20, guest=500, guest_nice=700)
        self.assertEqual(load(baseline, current), 40)
        self.assertEqual(load(baseline, current._replace(guest=0, guest_nice=0)), 40)
        self.assertEqual(load(baseline, CPU(iowait=100)), 0)
        self.assertEqual(load(baseline, CPU(steal=100)), 100)
        self.assertIsNone(load(None, current))          # first sample unknown
        self.assertIsNone(load(current, baseline))      # counter reset -> unknown
        self.assertIsNone(load(current, current))       # zero time delta -> unknown
        self.assertIsNone(load(None, None))

    def test_suspend_gap_and_hotplug_unknown_states(self):
        """MP 9: first sample after suspend is unknown; hot-added core is unknown."""
        self.api["stats"]()
        self.advance()
        self.assertEqual(self.api["stats"]()["cpu"], 30)
        # Simulate a 300-second suspend gap
        prev_cpu, prev_cores, prev_t = self.api["_cpu_previous"]
        self.api["_cpu_previous"] = (prev_cpu, prev_cores, prev_t - 300)
        self.advance(1)
        resumed = self.api["stats"]()
        self.assertIsNone(resumed["cpu"])
        self.assertFalse(resumed["cpuReady"])
        self.assertEqual(resumed["percpu"], [None, None])
        self.advance(1)
        self.assertEqual(self.api["stats"]()["cpu"], 30)  # recovers on next sample

    def test_disk_network_deltas_reset_missing_and_recovery(self):
        """stats: I/O deltas normalize elapsed time and never become negative."""
        self.api["stats"]()
        self.advance(2)
        self.io = types.SimpleNamespace(read_bytes=300, write_bytes=600)
        self.net = types.SimpleNamespace(bytes_recv=900, bytes_sent=1200)
        sample = self.api["stats"]()
        self.assertEqual([sample[k] for k in ("diskRead", "diskWrite", "netRecv", "netSent")], [100, 200, 300, 400])
        self.advance()
        self.io = types.SimpleNamespace(read_bytes=1, write_bytes=2)
        self.net = types.SimpleNamespace(bytes_recv=3, bytes_sent=4)
        sample = self.api["stats"]()
        self.assertTrue(all(sample[k] == 0 for k in ("diskRead", "diskWrite", "netRecv", "netSent")))
        for io_missing, net_missing in ((True, False), (False, True), (True, True), (False, False)):
            self.advance()
            self.io = None if io_missing else types.SimpleNamespace(read_bytes=20, write_bytes=30)
            self.net = None if net_missing else types.SimpleNamespace(bytes_recv=40, bytes_sent=50)
            sample = self.api["stats"]()
            self.assertTrue(all(sample[k] is None or sample[k] >= 0 for k in ("diskRead", "diskWrite", "netRecv", "netSent")))
            if io_missing:
                self.assertEqual((sample["diskRead"], sample["diskWrite"]), (None, None))
            if net_missing:
                self.assertEqual((sample["netRecv"], sample["netSent"]), (None, None))

    def test_new_cpu_core_first_delta_unknown_and_missing_frequency(self):
        """stats: CPU hot-add core is unknown (not 0) and unavailable freq is None."""
        self.api["stats"]()
        self.advance()
        self.cores.append(CPU(user=900, idle=100))
        self.ps.cpu_freq.return_value = None
        sample = self.api["stats"]()
        self.assertEqual(sample["percpu"], [30, 30, None])
        self.assertIsNone(sample["freq"])


class ScriptParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.scripts = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attrs = dict(attrs)
            script_type = attrs.get("type", "").lower()
            executable = script_type in ("", "module", "text/javascript", "application/javascript")
            self.current = [self.getpos()[0], [], executable and "src" not in attrs, script_type]

    def handle_data(self, data):
        if self.current:
            self.current[1].append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.current:
            line, chunks, executable, script_type = self.current
            if executable:
                self.scripts.append((line, "".join(chunks), script_type))
            self.current = None


class SyntaxTests(unittest.TestCase):
    pass


def install_syntax_tests():
    files = set(ROOT.glob("src/**/*.py")) | set(ROOT.glob("tools/*.py"))
    for script in (ROOT / "src/bin").iterdir():
        if script.is_file() and re.match(br"^#![^\n]*python", script.read_bytes()):
            files.add(script)
    for index, file in enumerate(sorted(files)):
        def check(self, file=file):
            compile(file.read_bytes(), str(file), "exec")
        check.__doc__ = str(file.relative_to(ROOT)) + ":1 Python syntax compilation (no bytecode writes)"
        setattr(SyntaxTests, "test_python_%03d" % index, check)
    node = shutil.which("node")
    index = 0
    for file in sorted((ROOT / "src/ui").rglob("*.html")):
        parser = ScriptParser()
        parser.feed(file.read_text(encoding="utf-8"))
        if not parser.scripts:
            def check_empty(self, file=file):
                parser = ScriptParser()
                parser.feed(file.read_text(encoding="utf-8"))
                self.assertEqual(parser.scripts, [])
            check_empty.__doc__ = str(file.relative_to(ROOT)) + ":1 no inline executable JS"
            setattr(SyntaxTests, "test_html_%03d" % index, check_empty)
            index += 1
        for line, code, script_type in parser.scripts:
            def check(self, file=file, line=line, code=code, script_type=script_type):
                self.assertIsNotNone(node, "node is required for UI syntax validation")
                command = [node, "--check"]
                if script_type == "module":
                    command.append("--input-type=module")
                command.append("-")
                result = subprocess.run(command, input="\n" * (line - 1) + code,
                                        capture_output=True, text=True, encoding="utf-8", timeout=15)
                self.assertEqual(result.returncode, 0, "%s:%s\n%s" % (file.relative_to(ROOT), line, result.stderr))
            check.__doc__ = "%s:%s inline JS node --check stdin" % (file.relative_to(ROOT), line)
            setattr(SyntaxTests, "test_inline_js_%03d" % index, check)
            index += 1
    for index, file in enumerate(sorted((ROOT / "src/ui").rglob("*.js"))):
        def check(self, file=file):
            self.assertIsNotNone(node, "node is required for UI syntax validation")
            result = subprocess.run([node, "--check", "-"], input=file.read_text(encoding="utf-8"),
                                    capture_output=True, text=True, encoding="utf-8", timeout=15)
            self.assertEqual(result.returncode, 0, "%s:1\n%s" % (file.relative_to(ROOT), result.stderr))
        check.__doc__ = str(file.relative_to(ROOT)) + ":1 external JS node --check stdin"
        setattr(SyntaxTests, "test_external_js_%03d" % index, check)


class RoundTwoPerfTests(unittest.TestCase):
    """LUMI-50: overlay open cost, search keystroke cost, dock hover, RTL toasts, battery chip, Help entry."""

    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_overlay_open_work_is_scoped_and_cc_is_cached(self):
        overlay = self.read("src/ui/overlay.html")
        self.assertIn("function glassPos(root)", overlay)
        self.assertIn("glassPos(e); requestAnimationFrame", overlay)
        self.assertIn("glassPos(mode ? el(mode) : null);", overlay)
        self.assertNotIn("glassPos(); requestAnimationFrame", overlay)
        self.assertIn("const ccCache = { t: 0, audio: null, net: null, bt: null, spaces: null };", overlay)
        self.assertIn("if (Date.now() - ccCache.t < 5000) return;", overlay)
        self.assertIn("function paintNet(netv)", overlay)
        self.assertIn("function paintBt(br)", overlay)
        self.assertIn("function paintSpaces(st)", overlay)
        self.assertIn("if (desks.dataset.sig !== dk)", overlay)

    def test_search_runs_lens_and_files_together_with_stale_guard(self):
        overlay = self.read("src/ui/overlay.html")
        self.assertIn("let searchSeq = 0, searchAbort = null;", overlay)
        self.assertIn("const seq = ++searchSeq;", overlay)
        self.assertIn("const [lensR, filesR] = await Promise.allSettled([L.get('/api/lens/search', { q }, sig), L.get('/api/fs/search', { q }, sig)]);", overlay)
        self.assertIn("if (searchAbort) { try { searchAbort.abort(); } catch (e) { } }", overlay)
        self.assertIn("const ac = typeof AbortController !== 'undefined' ? new AbortController() : null;", overlay)
        self.assertIn("$('sres1')), 120), ds2 = L.debounce(() => doSearch($('sq2').value, $('sres2')), 120);", overlay)
        self.assertIn("if (seq !== searchSeq) return;", overlay)
        self.assertIn("if (seq !== searchSeq || (mode === 'start' ? $('sq') : $('sq2')).value.trim() !== q) return;", overlay)
        lens = self.read("src/lib/lumina/lens.py")
        self.assertIn("def _file_index(home, excluded):", lens)
        self.assertIn("_FILE_INDEX_TTL = 10.0", lens)
        self.assertIn("items = _file_index(home, excluded)", lens)

    def test_lens_file_index_is_cached_and_filters_in_memory(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("lens_mod_lumi50", ROOT / "src/lib/lumina/lens.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "Documents").mkdir()
            (home / "Documents" / "report-final.pdf").write_text("x")
            (home / "Desktop").mkdir()
            (home / "Desktop" / "notes.txt").write_text("x")
            excluded = mod._excluded_paths({}, str(home))
            mod._FILE_INDEX.update(key=None, t=0.0, items=None)
            res, scanned = mod._scan_files("report", str(home), excluded)
            self.assertEqual([r["title"] for r in res], ["report-final.pdf"])
            self.assertEqual(res[0]["subtitle"], "Documents")
            self.assertEqual(scanned, 2)
            (home / "Documents" / "report-new.pdf").write_text("x")
            res2, _ = mod._scan_files("report", str(home), excluded)
            self.assertEqual([r["title"] for r in res2], ["report-final.pdf"])
            mod._FILE_INDEX["t"] = 0.0
            res3, _ = mod._scan_files("report", str(home), excluded)
            self.assertEqual(sorted(r["title"] for r in res3), ["report-final.pdf", "report-new.pdf"])
            (home / "Documents" / "secret").mkdir()
            (home / "Documents" / "secret" / "report-secret.pdf").write_text("x")
            excluded2 = mod._excluded_paths({"lensExcludedDirs": [str(home / "Documents" / "secret")]}, str(home))
            mod._FILE_INDEX.update(key=None, t=0.0, items=None)
            res4, _ = mod._scan_files("report", str(home), excluded2)
            self.assertNotIn("report-secret.pdf", [r["title"] for r in res4])

    def test_dock_hover_is_instant_on_software_gpu_and_settings_rebuild_is_guarded(self):
        dock = self.read("src/ui/dock.html")
        self.assertIn("html.software-gpu .it.sys .ic { transition: width 120ms var(--ease-out), height 120ms var(--ease-out); }", dock)
        self.assertIn("html.software-gpu .tip { transform: translateX(-50%); transition: opacity 0s linear 0ms; }", dock)
        self.assertIn("html.software-gpu .it:hover .tip { transform: translateX(-50%); transition-delay: 320ms; }", dock)
        self.assertIn("html.software-gpu #bell { transition: none; }", dock)
        self.assertIn("let dockSig = '';", dock)
        self.assertIn("if (sig === dockSig) return;", dock)
        desktop = self.read("src/ui/desktop.html")
        self.assertIn("let calKey = '';", desktop)
        self.assertIn("if (ck !== calKey) { calKey = ck; glassPos(); renderCal(); }", desktop)
        topbar = self.read("src/ui/topbar.html")
        self.assertIn("const sig = [s.performancePreset, s.language].join('|');", topbar)
        self.assertIn("if (sig !== settingsSig) { settingsSig = sig; refreshTimers(); }", topbar)

    def test_battery_chip_in_topbar_cc_and_settings(self):
        topbar = self.read("src/ui/topbar.html")
        self.assertIn('id="bat"', topbar)
        self.assertIn("function paintBattery(b)", topbar)
        self.assertIn("async function refreshBattery()", topbar)
        self.assertIn("function batteryIcon(pct, plugged)", topbar)
        self.assertIn("$('bat-ic').innerHTML = batteryIcon(pct, !!b.plugged);", topbar)
        self.assertIn("$('bat-txt').textContent = pct + '%';", topbar)
        self.assertIn("$('bat').onclick = () => L.app('settings', ['power']);", topbar)
        self.assertIn("refresh(); refreshBattery();", topbar)
        overlay = self.read("src/ui/overlay.html")
        self.assertIn('id="cc-bat"', overlay)
        self.assertIn("function paintCcBattery(b)", overlay)
        self.assertIn("withTimeout(L.get('/api/stats'), 1500).then(st => paintCcBattery(st && st.battery))", overlay)
        self.assertIn("$('cc-bat').onclick = () => { close(); L.app('settings', ['power']); };", overlay)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn('id="bat-card"', settings)
        self.assertIn("const bat = st && st.battery;", settings)
        self.assertIn("tr('battery.charging', 'Charging')", settings)
        css = self.read("src/ui/css/overlay.css")
        self.assertIn("#cc-bat .batbar i", css)
        self.assertIn('[dir="rtl"] #cc-bat .batbar i { transform-origin: right center; }', css)
        js = self.read("src/ui/js/lumina.js")
        self.assertIn("'battery-charging':", js)
        self.assertIn("'battery-low':", js)

    def test_toasts_rtl_position_in_page_and_shell(self):
        toasts = self.read("src/ui/toasts.html")
        self.assertIn('[dir="rtl"] #stack { right: auto; left: 10px; }', toasts)
        self.assertIn('[dir="rtl"] .toast.out { transform: translateX(-110%) scale(.98); }', toasts)
        self.assertIn('[dir="rtl"] .toast .x { right: auto; left: 8px; }', toasts)
        self.assertIn("const sgn = L.isRTL() ? -1 : 1;", toasts)
        shell = self.read("src/bin/lumina-shell")
        self.assertIn('pos = st.get("toastPosition")', shell)
        self.assertIn('pos = "left" if (st.get("language") or "en") == "ur" else "right"', shell)
        self.assertIn('self.toasts.move(x if pos == "left" else x + W - 400, y + TB)', shell)
        self.assertIn('if "toastPosition" in data and data.get("toastPosition") != getattr(self, "_toast_pos", None):', shell)
        self.assertIn("GLib.idle_add(self._place_toasts)", shell)
        self.assertIn('self._toast_pos = settings.get("toastPosition") if isinstance(settings, dict) else None', shell)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("L.setSettings({ language: newLang, toastPosition: newLang === 'ur' ? 'left' : 'right' })", settings)

    def test_all_apps_cache_desktop_slide_skip_and_abortable_get(self):
        overlay = self.read("src/ui/overlay.html")
        self.assertIn("else pinnedApps.forEach(a => box.appendChild(gi(a)));\n  if (mode === 'start' && !$('p-all').classList.contains('off-r')) renderAllApps();", overlay)
        self.assertNotIn("else pinnedApps.forEach(a => box.appendChild(gi(a)));\n  allListDirty = true;", overlay)
        self.assertIn("apps.forEach(a => byId[a.id] = a); allListDirty = true; }", overlay)
        self.assertIn("L.on('i18n', () => {\n  allListDirty = true;", overlay)
        desktop = self.read("src/ui/desktop.html")
        self.assertIn("if (!L.settings || !L.settings.widgets) return;", desktop)
        js = self.read("src/ui/js/lumina.js")
        self.assertIn("async get(path, params, opts) {", js)
        self.assertIn("const outer = o.signal;", js)
        self.assertIn("outer.addEventListener('abort', () => { try { ctl.abort(); } catch (_) {} }, { once: true });", js)
        self.assertIn("let r = await this._fetch(u, { headers: h, signal: sig }, ms);", js)
        self.assertIn('id="helpbtn"', overlay)
        self.assertIn("$('helpbtn').onclick = () => { close(); openGuide(); };", overlay)

    def test_help_entry_in_settings_welcome_and_command_palette(self):
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("['help', 'Help', 'info'],", settings)
        self.assertIn("help: 'settings.help'", settings)
        self.assertIn("['settings.idx.help.title', 'Help & user guide', 'help manual guide documentation user guide shortcuts', 'help'],", settings)
        self.assertNotIn("settings.help_about", settings)
        self.assertNotIn("id=\"habout\"", settings)
        self.assertNotIn("+ `<div class=\"h2\">${L.esc(tr('settings.help', 'Help & user guide'))}</div>`", settings)
        self.assertIn("async help(pg) {", settings)
        self.assertIn("async function openGuide() {", settings)
        self.assertIn("async function openGuidePath(path) {", settings)
        self.assertIn("help: 'help',", settings)
        self.assertIn("on('guide', 'click', openGuide);", settings)
        self.assertIn("tr('settings.help', 'Help & user guide'), tr('settings.help_sub', 'Open the LuminaOS user guide and documentation'), 'help')", settings)
        welcome = self.read("src/ui/apps/welcome.html")
        self.assertIn('id="guide" data-i18n="welcome.user_guide"', welcome)
        self.assertIn("$('#guide').onclick = async () => {", welcome)
        overlay = self.read("src/ui/overlay.html")
        self.assertIn("tr('cmd.open_guide', 'Open user guide')", overlay)
        self.assertIn("async function openGuide() {", overlay)
        api = self.read("src/lib/lumina/api.py")
        self.assertIn("def help_guide():", api)
        self.assertIn('if p == "/api/help/guide":', api)
        self.assertIn("HELP_DOC_DIRS", api)
        self.assertIn("HELP_DOCS", api)

    def test_help_guide_picks_language_and_reports_missing(self):
        src = API.read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "help_guide")
        with tempfile.TemporaryDirectory() as td:
            doc = Path(td)
            (doc / "USER-GUIDE.md").write_text("# guide")
            (doc / "USER-GUIDE-UR.md").write_text("# urdu")
            (doc / "AI_QUICKSTART.md").write_text("# ai")
            ns = {"os": os, "HELP_DOC_DIRS": (str(doc),), "HELP_DOCS": (
                ("guide", "USER-GUIDE.md", "LuminaOS User Guide"),
                ("guide_ur", "USER-GUIDE-UR.md", "LuminaOS User Guide (Urdu)"),
                ("ai_quick", "AI_QUICKSTART.md", "AI Quick Start"),
                ("ai_readme", "AI_ASSISTANT_README.md", "AI Assistant Manual"),
            ), "get_settings": lambda: {"language": "en"}}
            exec(compile(ast.Module(body=[fn], type_ignores=[]), str(API), "exec"), ns)
            en = ns["help_guide"]()
            self.assertTrue(en["ok"])
            self.assertEqual(en["path"], str(doc / "USER-GUIDE.md"))
            self.assertEqual([g["id"] for g in en["guides"]], ["guide", "guide_ur", "ai_quick"])
            ns["get_settings"] = lambda: {"language": "ur"}
            ur = ns["help_guide"]()
            self.assertEqual(ur["path"], str(doc / "USER-GUIDE-UR.md"))
            self.assertEqual(ur["language"], "ur")
            ns["HELP_DOC_DIRS"] = (str(doc / "missing"),)
            miss = ns["help_guide"]()
            self.assertFalse(miss["ok"])
            self.assertIn("not installed", miss["error"])

    def test_store_catalog_serves_stale_while_refreshing_and_skips_unused_package_managers(self):
        src = API.read_text(encoding="utf-8")
        tree = ast.parse(src)
        names = {"_build_store_catalog", "_refresh_store_catalog", "store_catalog"}
        fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({f.name for f in fns}, names)
        calls = []
        pending = []

        class FakeThread:
            def __init__(self, target=None, daemon=None):
                self.target = target

            def start(self):
                calls.append("thread")
                pending.append(self.target)

        ns = {
            "os": os, "time": time, "threading": types.SimpleNamespace(Thread=FakeThread),
            "shutil": types.SimpleNamespace(which=lambda n: None),
            "sh": lambda cmd, *a, **k: calls.append(cmd) or "",
            "read_json": lambda p, d: {"apps": [{"id": "a", "kind": "apt", "pkg": "pkg-a"}, {"id": "b", "kind": "flatpak", "pkg": "org.b"}], "categories": []},
            "ROOT": "/nonexistent", "_STORE_CATALOG_CACHE": {"t": 0.0, "data": None, "refreshing": False}, "_STORE_CATALOG_TTL": 30.0,
        }
        exec(compile(ast.Module(body=fns, type_ignores=[]), str(API), "exec"), ns)
        first = ns["store_catalog"]()
        self.assertEqual([a["installed"] for a in first["apps"]], [False, False])
        self.assertTrue(any(isinstance(c, list) and c[0] == "dpkg-query" for c in calls))
        self.assertFalse(any(isinstance(c, list) and c[0] == "flatpak" for c in calls))
        calls.clear()
        ns["store_catalog"]()
        self.assertEqual(calls, [])
        ns["_STORE_CATALOG_CACHE"]["t"] = time.time() - 100
        stale = ns["store_catalog"]()
        self.assertIs(stale, first)
        self.assertEqual(calls, ["thread"])
        self.assertEqual(len(pending), 1)
        self.assertTrue(ns["_STORE_CATALOG_CACHE"]["refreshing"])
        pending[0]()
        self.assertFalse(ns["_STORE_CATALOG_CACHE"]["refreshing"])
        self.assertGreater(ns["_STORE_CATALOG_CACHE"]["t"], time.time() - 5)
        self.assertIsNot(ns["_STORE_CATALOG_CACHE"]["data"], first)

    def test_home_index_and_recent_cache_avoid_repeated_walks(self):
        src = API.read_text(encoding="utf-8")
        tree = ast.parse(src)
        names = {"_home_index", "search_files"}
        fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({f.name for f in fns}, names)
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "Documents").mkdir()
            (home / "Documents" / "budget.xlsx").write_text("x")
            (home / ".hidden").mkdir()
            (home / ".hidden" / "budget-secret.txt").write_text("x")
            ns = {"os": os, "time": time, "mimetypes": __import__("mimetypes"), "HOME": str(home),
                  "_HOME_INDEX": {"t": 0.0, "items": None}, "_HOME_INDEX_TTL": 10.0}
            exec(compile(ast.Module(body=fns, type_ignores=[]), str(API), "exec"), ns)
            res = ns["search_files"]("budget")
            self.assertEqual([r["name"] for r in res], ["budget.xlsx"])
            self.assertFalse(res[0]["dir"])
            (home / "Documents" / "budget-2027.xlsx").write_text("x")
            self.assertEqual([r["name"] for r in ns["search_files"]("budget")], ["budget.xlsx"])
            ns["_HOME_INDEX"]["t"] = 0.0
            self.assertEqual(sorted(r["name"] for r in ns["search_files"]("budget")), ["budget-2027.xlsx", "budget.xlsx"])
            self.assertEqual(ns["search_files"]("secret"), [])


class Result(unittest.TextTestResult):
    def getDescription(self, test):
        method = getattr(type(test), test._testMethodName)
        test_line = inspect.getsourcelines(method)[1]
        description = test.shortDescription() or ""
        match = re.match(r"(\w+):", description)
        if match and match[1] in SOURCE_LINES:
            description = location(match[1]) + " " + description
        return "%s [tools/test-performance.py:%s] %s" % (test._testMethodName, test_line, description)


if __name__ == "__main__":
    install_syntax_tests()
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(suite)
    failures = len(result.failures) + len(result.errors)
    print("Python SUMMARY: %s tests, %s passed, %s failures/errors" %
          (result.testsRun, result.testsRun - failures, failures))
    sys.exit(0 if result.wasSuccessful() else 1)
