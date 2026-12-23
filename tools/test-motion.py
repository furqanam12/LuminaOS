#!/usr/bin/env python3
"""Motion-system contract tests for LuminaOS.

These are fast, source-level checks for the things that make the animation
system feel professional: one timing vocabulary, compositor-friendly motion,
reduced-motion behaviour, a real window state machine, dock-target geometry,
swipeable notifications, and the Full/Subtle/Off setting.

They do not replace a real GPU/llvmpipe boot; see release/QA_MATRIX.md for that.
"""
import ast
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / "src/ui"
CSS = (UI / "css/lumina.css").read_text(encoding="utf-8")
WINDOW_CSS = (UI / "css/window.css").read_text(encoding="utf-8")
OVERLAY_CSS = (UI / "css/overlay.css").read_text(encoding="utf-8")
WINDOW_JS = (UI / "js/window.js").read_text(encoding="utf-8")
LUMINA_JS = (UI / "js/lumina.js").read_text(encoding="utf-8")
DOCK = (UI / "dock.html").read_text(encoding="utf-8")
TOASTS = (UI / "toasts.html").read_text(encoding="utf-8")
OVERLAY = (UI / "overlay.html").read_text(encoding="utf-8")
TASKVIEW = (UI / "taskview.html").read_text(encoding="utf-8")
DESKTOP = (UI / "desktop.html").read_text(encoding="utf-8")
SETTINGS = (UI / "apps/settings.html").read_text(encoding="utf-8")
API = ROOT / "src/lib/lumina/api.py"
API_SRC = API.read_text(encoding="utf-8")


def isolated_api():
    """Load only the settings/motion nodes so this test has no side effects."""
    tree = ast.parse(API_SRC, filename=str(API))
    functions = {"performance_patch"}
    globals_ = {"DEFAULTS", "PERFORMANCE_PRESETS", "PERFORMANCE_KEYS", "BOOL_PERF_KEYS", "MOTION_LEVELS", "_MOTION_RANK"}
    selected = [n for n in tree.body
                if (isinstance(n, ast.FunctionDef) and n.name in functions)
                or (isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id in globals_ for t in n.targets))]
    namespace = {}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(API), "exec"), namespace)
    return namespace


class MotionContractTests(unittest.TestCase):
    def test_motion_tokens_are_centralised(self):
        for token in ("--m-feedback: 110ms", "--m-swift: 170ms", "--m-standard: 240ms",
                      "--m-spatial: 380ms", "--m-screen: 460ms"):
            self.assertIn(token, CSS)
        for curve in ("--ease-standard:", "--ease-enter:", "--ease-exit:", "--ease-spring:"):
            self.assertIn(curve, CSS)
        # Legacy aliases must resolve to the new tiers, not their old literals.
        self.assertIn("--dur-1: var(--m-feedback)", CSS)
        self.assertIn("--dur-4: var(--m-spatial)", CSS)
        self.assertIn("--t: var(--m-standard)", CSS)

    def test_glass_does_not_promote_every_surface_permanently(self):
        glass = CSS.split(".glass {", 1)[1].split("}", 1)[0]
        self.assertNotIn("will-change", glass)
        # No blank-let promotion anywhere in the shared stylesheet; only the
        # ephemeral toast and the single zoomed photo opt in on their own page.
        self.assertNotIn("will-change", CSS)
        self.assertIn("#dock.hot", DOCK)

    def test_reduced_motion_keeps_comprehension_and_disables_smooth_scroll(self):
        self.assertIn("html.reduce-motion *", CSS)
        self.assertIn("html.motion-off *", CSS)
        self.assertIn("transition-duration: 120ms", CSS)
        self.assertIn("--scroll-smooth: auto", CSS)
        self.assertIn("@media (prefers-reduced-motion: reduce)", CSS)

    def test_theme_transition_is_scoped(self):
        self.assertIn("html.theme-shift", CSS)
        self.assertIn("theme-shift", LUMINA_JS)

    def test_core_shell_durations_are_short(self):
        self.assertIn("animation: dockIn 320ms", DOCK)
        self.assertIn("animation: barIn 220ms", (UI / "topbar.html").read_text(encoding="utf-8"))
        self.assertIn("animation: winOpen 280ms", WINDOW_CSS)
        self.assertIn("animation: winMinGenie 340ms", WINDOW_CSS)
        self.assertIn("animation: winRestore 340ms", WINDOW_CSS)
        self.assertIn("animation: twIn 340ms", TASKVIEW)
        self.assertIn("animation: tIn 240ms", TOASTS)

    def test_window_state_machine_and_cancellable_animation(self):
        for needle in ("state: 'open'", "stopWinAnim", "winAnim.cancel()",
                       "winAnim.finished.then(done)", "W.state = 'closing'",
                       "W.state = 'minimizing'", "W.state = 'open'"):
            self.assertIn(needle, WINDOW_JS)
        self.assertIn("if (W.minimizing || W._closing) return", WINDOW_JS)
        self.assertIn("if (sent || W._closing || !W.minimizing) return", WINDOW_JS)

    def test_windows_use_dock_icon_and_launch_origin(self):
        for needle in ("lumina-dock-icons", "L.dockIcons", "minimizeVector", "lumina-launch-origin"):
            self.assertIn(needle, WINDOW_JS)
        self.assertIn("d.id === 'lumina-' + APP + '.desktop'", WINDOW_JS)
        self.assertIn("lumina-dock-icons", DOCK)
        self.assertIn("rememberOrigin", DOCK)
        self.assertIn("launch(id, src)", OVERLAY)
        self.assertIn("lumina-launch-origin", DESKTOP)

    def test_dock_motion_is_bounded(self):
        self.assertIn("animation: bounce 560ms", DOCK)
        self.assertIn("setTimeout(() => { el.classList.remove('bounce'); delete launching[id]; }, 1300)", DOCK)
        self.assertIn("scheduleGlass", DOCK)
        self.assertIn("Math.round(k * 50) / 50", DOCK)

    def test_toasts_swipe_and_flip_collapse(self):
        for needle in ("pointerdown", "pointermove", "_close", "shiftUp",
                       "translateX(${dir < 0 ? -110 : 110}%)"):
            self.assertIn(needle, TOASTS)
        self.assertNotIn("marginTop = -(", TOASTS)
        self.assertNotIn("margin-top: -(", TOASTS)

    def test_taskview_stops_rerender_storm_and_3d(self):
        self.assertIn("winsSig", TASKVIEW)
        self.assertIn("Date.now() - closeAt > 500", TASKVIEW)
        self.assertNotIn("rotateX(", TASKVIEW)
        self.assertIn("html.software-gpu .tw .th", CSS)

    def test_motion_setting_is_exposed_and_validated(self):
        self.assertIn("perf-motion", SETTINGS)
        self.assertIn("acc-motion", SETTINGS)
        self.assertIn("motionSelect('an')", SETTINGS)
        self.assertIn('"motionLevel": "full"', API_SRC)
        self.assertIn('"powerMotionCap": "subtle"', API_SRC)
        self.assertIn("savedMotionLevel", API_SRC)
        self.assertIn("effectiveMotionLevel", API_SRC)
        self.assertIn("MOTION_LEVELS", API_SRC)

    def test_performance_patch_motion_semantics(self):
        ns = isolated_api()
        patch = ns["performance_patch"]
        # Power presets cap animation workload without overwriting the saved
        # accessibility motion preference (Master Plan 39.2 / Journey 4).
        low = patch({"performancePreset": "low-power"}, ns["DEFAULTS"])
        self.assertEqual(low["powerMotionCap"], "subtle")
        self.assertNotIn("motionLevel", low)
        self.assertNotIn("reduceMotion", low)
        balanced = patch({"performancePreset": "balanced"}, ns["DEFAULTS"])
        self.assertEqual(balanced["powerMotionCap"], "full")
        self.assertNotIn("motionLevel", balanced)
        subtle = patch({"motionLevel": "subtle"}, ns["DEFAULTS"])
        self.assertTrue(subtle["reduceMotion"])
        self.assertNotIn("performancePreset", subtle)
        with self.assertRaises(ValueError):
            patch({"motionLevel": "cinematic"}, ns["DEFAULTS"])
        # Sending an unchanged legacy boolean must not silently reset a preset.
        current = dict(ns["DEFAULTS"], performancePreset="low-power", reduceMotion=True,
                       motionLevel="off")
        self.assertNotIn("motionLevel", patch({"reduceMotion": True}, current))

    def test_no_old_long_entrances_remain_in_core_shell(self):
        for stale in ("dockIn 700ms", "barIn 600ms", "winOpen 440ms",
                      "twIn 560ms", "tIn 460ms"):
            self.assertNotIn(stale, DOCK + WINDOW_CSS + TASKVIEW + TOASTS)

    def test_apps_use_short_staggers(self):
        for name in ("files.html", "store.html", "about.html", "photos.html"):
            src = (UI / "apps" / name).read_text(encoding="utf-8")
            self.assertNotIn("900ms", src, name)
            self.assertNotIn("520ms", src, name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
