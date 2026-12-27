#!/usr/bin/env python3
"""Motion-system contract tests for LuminaOS.

These are fast, source-level checks for the things that make the animation
system feel professional: one timing vocabulary, compositor-friendly motion,
reduced-motion behaviour, a real window state machine, dock-target geometry,
swipeable notifications, and the Full/Subtle/Off setting.

They do not replace a real GPU/llvmpipe boot; see release/QA_MATRIX.md for that.
"""
import ast
import json
import pathlib
import re
import shutil
import subprocess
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
                       "translateX(${(dir < 0 ? -110 : 110) * sgn}%)",
                       "const sgn = L.isRTL() ? -1 : 1;",
                       '[dir="rtl"] #stack { right: auto; left: 10px; }'):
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

    # ---- Aurora motion layer (LUMI-19) ---------------------------------
    def test_motion_layer_is_shared_and_complete(self):
        for needle in ("L.motion = motion", "springEasing", "springTransform", "flipList",
                       "capture(els)", "origin(el, x, y, opts)", "cancelAll()", "osReduced()",
                       "stagger(i, step, cap)", "ripple(el, e)", "sync()"):
            self.assertIn(needle, LUMINA_JS, needle)
        for preset in ("pop:", "soft:", "snap:", "gentle:"):
            self.assertIn(preset, LUMINA_JS)
        # Springs become a CSS linear() easing so a pop is still two keyframes.
        self.assertIn("'linear('", LUMINA_JS)

    def test_motion_layer_honours_os_reduced_motion(self):
        self.assertIn("matchMedia('(prefers-reduced-motion: reduce)')", LUMINA_JS)
        self.assertIn("motionOn() { return this.motionLevel() === 'full' && !(this.motion && this.motion.osReduced()); }", LUMINA_JS)
        self.assertIn("if (this.motion && this.motion.sync) this.motion.sync();", LUMINA_JS)
        self.assertIn("if (!el || !this.on()) return;", LUMINA_JS)

    def test_no_layout_property_animations_in_shell(self):
        self.assertNotIn("height 200ms", OVERLAY_CSS)
        self.assertNotIn("transition: width", CSS)
        self.assertNotIn("transition: width", OVERLAY_CSS)
        self.assertNotIn("transition: width", WINDOW_CSS)
        self.assertNotIn("margin-left: 65%", OVERLAY_CSS)
        self.assertNotIn("margin-left: 65%", (UI / "apps/maintenance.html").read_text(encoding="utf-8"))
        # Dock magnification is the one documented layout-driven interaction.
        self.assertIn("transition: width 140ms", DOCK)
        for name in ("perf.html", "apps/performance.html", "apps/maintenance.html", "apps/updates.html"):
            src = (UI / name).read_text(encoding="utf-8")
            self.assertIn("scaleX(", src, name)

    def test_entrances_use_backwards_fill(self):
        # A filled animation keeps overriding transform and disables hover/press.
        self.assertIn("animation: popIn 280ms var(--ease-spring) backwards", DESKTOP)
        self.assertIn(".stagger > * { animation: slideUp var(--m-standard) var(--ease-enter) backwards; }", CSS)
        self.assertIn("animation: tIn 240ms var(--ease-enter) backwards", TOASTS)
        self.assertIn("animation: twIn 340ms var(--spring-ui) backwards", TASKVIEW)
        self.assertIn("animation: slideUp 220ms var(--spring-soft) backwards", OVERLAY_CSS)
        self.assertIn("animation: barIn 220ms var(--ease-enter) backwards", (UI / "topbar.html").read_text(encoding="utf-8"))

    def test_will_change_is_ephemeral_only(self):
        self.assertNotIn("will-change", CSS)
        self.assertNotIn("will-change: transform; }", DESKTOP.split("#widgets.sliding", 1)[0])
        self.assertIn("#widgets.sliding { will-change: transform; }", DESKTOP)
        self.assertIn("classList.add('sliding')", DESKTOP)
        self.assertIn("classList.remove('sliding')", DESKTOP)

    def test_menus_are_keyboard_navigable(self):
        for needle in ("m.setAttribute('role', 'menu')", "d.setAttribute('role', 'menuitem')",
                       "ArrowDown", "ArrowUp", "focusAt", "flipY ? 'bottom' : 'top'"):
            self.assertIn(needle, LUMINA_JS, needle)

    def test_osd_and_swipe_live_in_the_notification_strip(self):
        for needle in ("showOsd", "osdIn", "L.on('audio'", "L.on('settings'", "overlayMode === 'cc'",
                       "preset: 'snap'", "classList.add('out')"):
            self.assertIn(needle, TOASTS, needle)
        self.assertIn(".osd", TOASTS)

    def test_switches_and_sliders_are_transform_based(self):
        self.assertIn(".switch:active span::after { transform: scaleX(1.33); }", CSS)
        self.assertIn(".fat-slider .fill", CSS)
        self.assertIn("transform: scaleX(var(--v, 0))", CSS)
        self.assertIn("setProperty('--v'", OVERLAY)

    def test_motion_docs_exist_and_are_linked(self):
        doc = (ROOT / "docs/MOTION-SYSTEM.md").read_text(encoding="utf-8")
        for heading in ("## 1. Motion personality", "## 2. Tokens", "## 3. Choreography rules",
                        "## 4. Motion levels and reduced motion", "## 5. Performance rules",
                        "## 6. Per-surface specification", "## 7. Accessibility",
                        "## 8. Traceability and verification", "## 9. Known limits"):
            self.assertIn(heading, doc, heading)
        self.assertTrue((ROOT / "docs/architecture/ADR-011-motion-system.md").is_file())
        prism = (ROOT / "docs/PRISM-DESIGN-SYSTEM.md").read_text(encoding="utf-8")
        self.assertIn("MOTION-SYSTEM.md", prism)


class MotionRuntimeTests(unittest.TestCase):
    """Execute the real Aurora motion layer from lumina.js in Node with a DOM mock."""

    @classmethod
    def setUpClass(cls):
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node is required for motion runtime checks")
        script = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync('src/ui/js/lumina.js', 'utf8');
const timers = [];
function makeEl(tag) {
  const e = {
    tagName: (tag || 'div').toUpperCase(), children: [], attrs: {}, parentNode: null, dataset: {},
    style: { setProperty(k, v) { this[k] = String(v); }, getPropertyValue(k) { return this[k] || ''; } },
    classList: { _s: new Set(), add(...n) { n.forEach(x => this._s.add(x)); }, remove(...n) { n.forEach(x => this._s.delete(x)); },
      toggle(n, on) { on = on === undefined ? !this._s.has(n) : !!on; on ? this._s.add(n) : this._s.delete(n); return on; },
      contains(n) { return this._s.has(n); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k]; },
    hasAttribute(k) { return k in this.attrs; }, appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    remove() { if (this.parentNode) this.parentNode.children = this.parentNode.children.filter(x => x !== this); this.parentNode = null; },
    addEventListener() {}, removeEventListener() {}, focus() {},
    querySelector() { return null; }, querySelectorAll() { return []; },
    getBoundingClientRect() { return this._rect || { left: 0, top: 0, width: 100, height: 40 }; },
  };
  let html = '';
  Object.defineProperty(e, 'innerHTML', { get() { return html; }, set(v) { html = String(v); } });
  Object.defineProperty(e, 'className', { get() { return [...e.classList._s].join(' '); }, set(v) { e.classList._s = new Set(String(v).split(/\s+/).filter(Boolean)); } });
  return e;
}
const root = makeEl('html'), body = makeEl('body');
const document = {
  documentElement: root, body,
  createElement: tag => makeEl(tag),
  querySelector() { return null; }, querySelectorAll() { return []; },
  addEventListener() {}, removeEventListener() {},
};
let reduced = false;
const context = vm.createContext({
  document, console, URL, URLSearchParams, location: { search: '', origin: 'http://127.0.0.1' },
  screen: { width: 1280, height: 800 }, innerWidth: 1280, innerHeight: 800,
  setTimeout: (fn, ms) => { timers.push(fn); return timers.length; }, clearTimeout() {}, setInterval() { return 1; }, clearInterval() {},
  requestAnimationFrame: () => 1, cancelAnimationFrame() {}, addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ get matches() { return reduced; }, addEventListener() {} }),
  localStorage: { _d: {}, getItem(k) { return this._d[k] ?? null; }, setItem(k, v) { this._d[k] = String(v); } },
});
context.window = context;
vm.runInContext(src, context, { filename: 'lumina.js' });
const L = context.Lumina;
const out = {};
out.stagger = [0, 1, 2, 6, 7, 10].map(i => L.motion.stagger(i, 24, 6));
out.staggerDefault = [L.motion.stagger(3), L.motion.stagger(-2)];
const se = L.motion.springEasing('pop');
out.spring = { css: se.css.slice(0, 7), ends: se.css.slice(-1), dur: se.duration, cached: L.motion.springEasing('pop') === se };
out.springSoft = L.motion.springEasing('soft').duration;
out.springObj = L.motion.springEasing({ preset: 'snap' }).css.slice(0, 7);
L.settings = { motionLevel: 'full', effectiveMotionLevel: 'full' };
out.full = { level: L.motion.level(), on: L.motion.on(), dur: L.motion.duration(300), durShort: L.motion.duration(80) };
L.settings = { motionLevel: 'subtle', effectiveMotionLevel: 'subtle' };
out.subtle = { on: L.motion.on(), dur: L.motion.duration(300), durShort: L.motion.duration(80) };
L.settings = { motionLevel: 'off', effectiveMotionLevel: 'off' };
out.off = { on: L.motion.on(), dur: L.motion.duration(300) };
L.settings = { motionLevel: 'full', effectiveMotionLevel: 'full' };
reduced = true;
out.osReduced = { os: L.motion.osReduced(), on: L.motion.on(), dur: L.motion.duration(300) };
reduced = false;
const el = makeEl('div'); const animCalls = [];
function attachAnim(node) {
  node.animate = (frames, opts) => { const a = { frames, opts, cancelled: false, cancel() { this.cancelled = true; animCalls.push('cancelled'); }, finished: Promise.resolve() }; animCalls.push({ frames, opts, anim: a }); return a; };
}
attachAnim(el);
const a = L.motion.play(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 300 });
out.playFull = { hasAnim: !!a, calls: animCalls.length, dur: animCalls[0].opts.duration };
L.settings = { motionLevel: 'subtle', effectiveMotionLevel: 'subtle' };
const a2 = L.motion.play(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 300 });
out.playSubtle = { isNull: a2 === null, calls: animCalls.length };
const aForce = L.motion.play(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 300, force: true });
out.playForce = { hasAnim: !!aForce, dur: animCalls[animCalls.length - 1].opts.duration };
L.settings = { motionLevel: 'off', effectiveMotionLevel: 'off' };
const a3 = L.motion.play(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 300 });
out.playOff = { isNull: a3 === null, calls: animCalls.length };
L.settings = { motionLevel: 'full', effectiveMotionLevel: 'full' };
L.motion.play(el, [{ transform: 'scale(.9)' }, { transform: 'none' }], { easing: { preset: 'pop' } });
out.playSpring = { dur: animCalls[animCalls.length - 1].opts.duration, easing: String(animCalls[animCalls.length - 1].opts.easing).slice(0, 7) };
const oel = makeEl('div'); oel._rect = { left: 100, top: 50, width: 200, height: 100 }; attachAnim(oel);
L.motion.origin(oel, 150, 100);
out.origin = oel.style.transformOrigin;
L.motion.origin(oel, -50, 999);
out.originClamp = oel.style.transformOrigin;
const cap = L.motion.capture([oel, null]);
out.capture = cap.size;
const rel = makeEl('button'); rel._rect = { left: 0, top: 0, width: 40, height: 20 };
L.motion.ripple(rel, { clientX: 10, clientY: 10 });
out.ripple = { children: rel.children.length, cls: rel.children[0] && rel.children[0].className, rip: rel.classList.contains('rip'), css: rel.children[0] && rel.children[0].style.cssText };
timers.splice(0).forEach(fn => fn());
out.rippleAfter = rel.children.length;
L.settings = { motionLevel: 'off', effectiveMotionLevel: 'off' };
const relOff = makeEl('button'); L.motion.ripple(relOff, {});
out.rippleOff = relOff.children.length;
let updates = [];
L.motion.spring({ from: 0, to: 1, onUpdate: (v) => updates.push(v), onComplete: () => updates.push('done') });
out.springOff = updates;
L.settings = { motionLevel: 'full', effectiveMotionLevel: 'full' };
let cancelled = false;
const h = L.motion.spring({ from: 0, to: 1, onCancel: () => { cancelled = true; } });
out.springTracked = L.motion._springs.size;
h.cancel();
out.springCancel = { size: L.motion._springs.size, cancelled };
const before = L.motion.capture([oel]);
oel._rect = { left: 130, top: 50, width: 200, height: 100 };
const n0 = animCalls.length;
L.motion.flip([oel], before);
out.flip = { calls: animCalls.length - n0, frames: animCalls[animCalls.length - 1] && animCalls[animCalls.length - 1].frames[0].transform };
const c1 = makeEl('div'); c1.dataset.id = 'a'; c1._rect = { left: 0, top: 0, width: 10, height: 10 }; attachAnim(c1);
const c2 = makeEl('div'); c2.dataset.id = 'b'; c2._rect = { left: 0, top: 20, width: 10, height: 10 }; attachAnim(c2);
const container = { children: [c1, c2] };
const n1 = animCalls.length;
L.motion.flipList(container, () => { c2._rect = { left: 0, top: 40, width: 10, height: 10 }; });
out.flipList = { calls: animCalls.length - n1, frames: animCalls[animCalls.length - 1] && animCalls[animCalls.length - 1].frames[0].transform };
L.motion.sync();
const tracked = L.motion.play(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 200 });
L.settings = { motionLevel: 'subtle', effectiveMotionLevel: 'subtle' };
L.motion.sync();
out.syncCancel = { trackedCancelled: tracked.cancelled, anims: L.motion._anims.size };
L.applySettings();
out.classesSubtle = { reduce: root.classList.contains('reduce-motion'), subtle: root.classList.contains('motion-subtle'), off: root.classList.contains('motion-off'), stored: context.localStorage.getItem('lumina-motion') };
L.settings = { motionLevel: 'off', effectiveMotionLevel: 'off' };
L.applySettings();
out.classesOff = { reduce: root.classList.contains('reduce-motion'), subtle: root.classList.contains('motion-subtle'), off: root.classList.contains('motion-off'), stored: context.localStorage.getItem('lumina-motion') };
L.settings = { motionLevel: 'full', effectiveMotionLevel: 'full' };
L.applySettings();
out.classesFull = { reduce: root.classList.contains('reduce-motion'), subtle: root.classList.contains('motion-subtle'), off: root.classList.contains('motion-off'), stored: context.localStorage.getItem('lumina-motion') };
console.log(JSON.stringify(out));
"""
        result = subprocess.run([node, "-e", script], capture_output=True, text=True,
                                encoding="utf-8", cwd=str(ROOT), timeout=30)
        if result.returncode != 0:
            raise AssertionError(result.stderr or result.stdout)
        cls.out = json.loads(result.stdout)

    def test_stagger_is_capped_and_never_negative(self):
        self.assertEqual(self.out["stagger"], [0, 24, 48, 144, 144, 144])
        self.assertEqual(self.out["staggerDefault"], [72, 0])

    def test_spring_easing_builds_cached_linear_curves(self):
        spring = self.out["spring"]
        self.assertEqual(spring["css"], "linear(")
        self.assertEqual(spring["ends"], ")")
        self.assertGreater(spring["dur"], 120)
        self.assertLessEqual(spring["dur"], 900)
        self.assertTrue(spring["cached"])
        self.assertNotEqual(self.out["springSoft"], spring["dur"])
        self.assertEqual(self.out["springObj"], "linear(")

    def test_duration_and_on_follow_level_and_os_reduced_motion(self):
        self.assertEqual(self.out["full"], {"level": "full", "on": True, "dur": 300, "durShort": 80})
        self.assertEqual(self.out["subtle"], {"on": False, "dur": 120, "durShort": 80})
        self.assertEqual(self.out["off"], {"on": False, "dur": 0})
        self.assertEqual(self.out["osReduced"], {"os": True, "on": False, "dur": 0})

    def test_play_respects_motion_gate_and_spring_easing(self):
        self.assertTrue(self.out["playFull"]["hasAnim"])
        self.assertEqual(self.out["playFull"]["dur"], 300)
        self.assertTrue(self.out["playSubtle"]["isNull"])
        self.assertEqual(self.out["playSubtle"]["calls"], 1)
        self.assertTrue(self.out["playForce"]["hasAnim"])
        self.assertEqual(self.out["playForce"]["dur"], 300)
        self.assertTrue(self.out["playOff"]["isNull"])
        self.assertEqual(self.out["playSpring"]["easing"], "linear(")
        self.assertEqual(self.out["playSpring"]["dur"], self.out["spring"]["dur"])

    def test_origin_capture_ripple_and_flip_are_real(self):
        self.assertEqual(self.out["origin"], "25.0% 50.0%")
        self.assertEqual(self.out["originClamp"], "0.0% 100.0%")
        self.assertEqual(self.out["capture"], 1)
        ripple = self.out["ripple"]
        self.assertEqual(ripple["children"], 1)
        self.assertEqual(ripple["cls"], "ripple")
        self.assertTrue(ripple["rip"])
        self.assertIn("width:44px", ripple["css"])
        self.assertEqual(self.out["rippleAfter"], 0)
        self.assertEqual(self.out["rippleOff"], 0)
        self.assertEqual(self.out["flip"], {"calls": 1, "frames": "translate(-30px, 0px)"})
        self.assertEqual(self.out["flipList"], {"calls": 1, "frames": "translate(0px, -20px)"})

    def test_spring_off_completes_immediately_and_cancel_untracks(self):
        self.assertEqual(self.out["springOff"], [1, "done"])
        self.assertEqual(self.out["springTracked"], 1)
        self.assertEqual(self.out["springCancel"], {"size": 0, "cancelled": True})

    def test_sync_cancels_tracked_animations_when_motion_drops(self):
        self.assertEqual(self.out["syncCancel"], {"trackedCancelled": True, "anims": 0})

    def test_apply_settings_toggles_motion_classes_and_stores_level(self):
        self.assertEqual(self.out["classesSubtle"], {"reduce": True, "subtle": True, "off": False, "stored": "subtle"})
        self.assertEqual(self.out["classesOff"], {"reduce": True, "subtle": False, "off": True, "stored": "off"})
        self.assertEqual(self.out["classesFull"], {"reduce": False, "subtle": False, "off": False, "stored": "full"})

    def test_motion_token_durations_are_ordered(self):
        tokens = dict(re.findall(r"(--m-[a-z]+):\s*(\d+)ms", CSS))
        order = ["--m-feedback", "--m-swift", "--m-standard", "--m-spatial", "--m-screen"]
        values = [int(tokens[name]) for name in order]
        self.assertEqual(values, sorted(values))
        self.assertEqual(len(set(values)), len(values))


if __name__ == "__main__":
    unittest.main(verbosity=2)
