#!/usr/bin/env python3
"""Regression checks for the LUMI-21 built-in app page audit (P1/P2)."""
import ast
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"


class AppPageAuditTests(unittest.TestCase):
    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_inline_javascript_syntax_all_app_pages(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required for inline JavaScript validation")
        pages = sorted((ROOT / "src/ui/apps").glob("*.html"))
        self.assertEqual(len(pages), 19)
        for path in pages:
            blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", path.read_text(encoding="utf-8"))
            self.assertTrue(blocks, path.name)
            for block in blocks:
                result = subprocess.run([node, "--check"], input=block, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, path.name + ": " + result.stderr)

    def test_settings_apps_page_does_not_crash(self):
        settings = self.read("src/ui/apps/settings.html")
        self.assertNotIn("querySelector('[data-go=\"\"]')", settings)
        self.assertIn("id: 'open-store'", settings)
        self.assertIn("on('open-store', 'click', () => L.app('store'))", settings)
        self.assertIn("if (e.dataset.go) e.onclick = () => go(e.dataset.go)", settings)
        self.assertIn("const apps = await L.get('/api/apps');", settings)

    def test_settings_p2_fixes(self):
        settings = self.read("src/ui/apps/settings.html")
        for marker in ("closest('.row')", "querySelector('.rt small')", "backup: 'backup'",
                       "const msg = (t, err) =>", "data-lens=", "async function lensAction(x)",
                       "Device specifications copied to the clipboard.", "Could not load this page.",
                       "updMode === 'install'", "slider('br', s.brightness ?? 100, 5, 100)",
                       "slider('brt', s.brightness||100, 5, 100)", "Brightness not changed",
                       "Couldn't open network settings", "power('lock', tr('settings.lock', 'Lock'))",
                       "power('suspend', tr('settings.sleep', 'Sleep'))", "power('hibernate', tr('settings.hibernate', 'Hibernate'))",
                       "Could not save that Data Saver setting.", "Could not change this startup app.",
                       "id=\"uinfo\"", "Default settings restored. Your previous configuration was saved as a revision."):
            self.assertIn(marker, settings, "settings.html missing " + marker)

    def test_firewall_toggle_wired_in_settings_and_security_centre(self):
        settings = self.read("src/ui/apps/settings.html")
        security = self.read("src/ui/apps/security.html")
        for src, name in ((settings, "settings.html"), (security, "security.html")):
            for marker in ("/api/firewall/status", "/api/firewall/toggle",
                           "security.firewall.enabled", "!c.ok && c.action"):
                self.assertIn(marker, src, name + " missing " + marker)
        self.assertIn("sw('fw'", settings)
        self.assertIn('id="fw"', security)

    def test_settings_backup_deep_link_resolves(self):
        node = shutil.which("node")
        self.assertIsNotNone(node)
        settings = self.read("src/ui/apps/settings.html")
        m = re.search(r"const PAGE_ARG = \{[\s\S]*?\};", settings)
        fn = re.search(r"function resolvePage\(args\) \{[\s\S]*?\n\}", settings)
        self.assertTrue(m and fn)
        script = (m.group(0) + "\n" + fn.group(0) + "\n"
                  "console.log(JSON.stringify([resolvePage(['backup']), resolvePage(['--page','backup']), resolvePage(['backup-restore'])]));")
        out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), ["backup", "backup", "backup"])

    def test_rescue_kernels_accepts_top_level_array(self):
        node = shutil.which("node")
        self.assertIsNotNone(node)
        rescue = self.read("src/ui/apps/rescue.html")
        m = re.search(r"const ks = ([^;]+);", rescue)
        self.assertTrue(m)
        script = ("const r = {ok:true, kernels:[{version:'6.12', current:true}]};"
                  "const ks = " + m.group(1) + ";console.log(JSON.stringify(ks));")
        out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out)[0]["version"], "6.12")
        for marker in ("failPills(tr('rescue.status_unavailable', 'Status unavailable'))", "r.note || r.message"):
            self.assertIn(marker, rescue)

    def test_compat_wizard_handles_open_path_arguments(self):
        compat = self.read("src/ui/apps/compat.html")
        api = API.read_text(encoding="utf-8")
        for flag in ("--setup-wine", "--setup-android", "--mac-file"):
            self.assertIn(flag, api)
            self.assertIn(flag, compat)
        for marker in ("inspectMac(", "onArgs: handleArgs", "handleArgs(LWin.args)",
                       "if (!r || !r.ok) return error((r && r.error) || tr('compat.term_open_failed', 'Could not open a terminal.'))",
                       "if (!r || !r.ok) return error((r && r.error) || tr('compat.kali_open_failed', 'Could not open the Kali terminal.'))"):
            self.assertIn(marker, compat)

    def test_store_detail_install_and_errors(self):
        store = self.read("src/ui/apps/store.html")
        for marker in ("if ($('#dget')) $('#dget').onclick = () => install([a.id]);",
                       "compatibility === 'Unsupported'", "compatibility === 'Experimental'",
                       "backTo = page || 'home'", "go(backTo || 'home')", "is a command-line app",
                       "Could not start installation", "Could not uninstall"):
            self.assertIn(marker, store)

    def test_files_performance_updates_welcome_photos_fixes(self):
        files = self.read("src/ui/apps/files.html")
        self.assertNotIn("e.key.length > 8", files)
        for marker in ("e.key === 'ArrowLeft' || e.key === 'ArrowRight'", "L.esc(tr('files.folder_suffix', '{name} folder', { name: q.name }))",
                       "if (!e) return; redoStack.push(e)"):
            self.assertIn(marker, files)
        self.assertIn("s.cpu == null ? NaN : Number(s.cpu)", self.read("src/ui/apps/performance.html"))
        updates = self.read("src/ui/apps/updates.html")
        for marker in ("Could not reach the update service.", "dataSaver = !!info.dataSaver"):
            self.assertIn(marker, updates)
        welcome = self.read("src/ui/apps/welcome.html")
        for marker in ("Installer unavailable", "if (!r || !r.ok)"):
            self.assertIn(marker, welcome)
        self.assertIn("Could not load your photos.", self.read("src/ui/apps/photos.html"))

    def test_notepad_snip_calculator_taskmgr_fixes(self):
        notepad = self.read("src/ui/apps/notepad.html")
        for marker in ("syncIn(); renderTabs(); find(1); scheduleDraft();", "newDoc(it.path || null, it.text)",
                       "if (d.sel) ed.setSelectionRange(...d.sel); else ed.setSelectionRange(0, 0);",
                       "renderTabs(); status(); ed.focus(); ed.scrollTop = d.scroll || 0;"):
            self.assertIn(marker, notepad)
        snip = self.read("src/ui/apps/snip.html")
        for marker in ("Screenshot copied to the clipboard.", "Could not copy"):
            self.assertIn(marker, snip)
        self.assertIn("localStorage.calcMem", self.read("src/ui/apps/calculator.html"))
        taskmgr = self.read("src/ui/apps/taskmgr.html")
        for marker in ("Run in Terminal?", "L.post('/api/launch', { id: m.id })"):
            self.assertIn(marker, taskmgr)

    def test_i18n_wired_into_app_pages(self):
        for rel in ("src/ui/apps/settings.html", "src/ui/apps/rescue.html", "src/ui/apps/store.html",
                    "src/ui/apps/files.html", "src/ui/apps/updates.html", "src/ui/apps/security.html",
                    "src/ui/apps/maintenance.html", "src/ui/apps/about.html", "src/ui/apps/welcome.html",
                    "src/ui/apps/notepad.html", "src/ui/apps/calculator.html", "src/ui/apps/photos.html",
                    "src/ui/apps/snip.html", "src/ui/apps/taskmgr.html", "src/ui/apps/performance.html",
                    "src/ui/apps/ai-assistant.html"):
            src = self.read(rel)
            self.assertTrue("L.t(k)" in src or "L.tr(k" in src, rel)
            self.assertIn("L.on('i18n'", src, rel)


class AppRuntimeTests(unittest.TestCase):
    """Run the real inline JS helpers from app pages in Node with a DOM mock."""

    @classmethod
    def setUpClass(cls):
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node is required for app runtime checks")
        script = r"""
const fs = require('fs'), vm = require('vm');
function makeEl(tag) {
  const e = { tagName: (tag || 'div').toUpperCase(), children: [], attrs: {}, dataset: {},
    style: { setProperty() {}, getPropertyValue() { return ''; } },
    classList: { _s: new Set(), add(...n) { n.forEach(x => this._s.add(x)); }, remove(...n) { n.forEach(x => this._s.delete(x)); },
      toggle(n, on) { on = on === undefined ? !this._s.has(n) : !!on; on ? this._s.add(n) : this._s.delete(n); return on; },
      contains(n) { return this._s.has(n); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k]; },
    appendChild(c) { this.children.push(c); return c; }, remove() {}, addEventListener() {}, focus() {},
    querySelector() { return null; }, querySelectorAll() { return []; },
    getBoundingClientRect() { return { left: 0, top: 0, width: 10, height: 10 }; } };
  let html = '';
  Object.defineProperty(e, 'innerHTML', { get() { return html; }, set(v) { html = String(v); } });
  Object.defineProperty(e, 'className', { get() { return [...e.classList._s].join(' '); }, set(v) { e.classList._s = new Set(String(v).split(/\s+/).filter(Boolean)); } });
  return e;
}
function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
function runPage(file) {
  const html = fs.readFileSync(file, 'utf8');
  const blocks = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
  const root = makeEl('html'), body = makeEl('body');
  const document = { documentElement: root, body, createElement: makeEl, getElementById() { return makeEl('div'); },
    querySelector() { return makeEl('div'); }, querySelectorAll() { return []; }, addEventListener() {}, removeEventListener() {} };
  const L = { esc, tr: (k, en, vars) => { let s = en || k; if (vars) for (const [a, b] of Object.entries(vars)) s = s.replace('{' + a + '}', b); return s; },
    on() {}, icon() { return ''; }, menu() {}, native() {}, appName: a => a, bytes: n => String(n),
    get: async () => ({}), post: async () => ({ ok: true }), locale: () => 'en-GB', isRTL: () => false,
    qs: new URLSearchParams(''), settings: {}, ready: false, sys: {}, dialog: async () => null, debounce: f => f,
    wallpaper: async () => {}, launch: async () => ({ ok: true }), app: async () => ({ ok: true }), notify() {},
    setSettings: async () => ({}), ui: async () => ({}), motion: { on() { return false; }, ripple() {}, sync() {}, cancelAll() {} },
    initKeyboardNav() {}, applyI18n() {}, applySettings() {}, emit() {} };
  const LWin = { init: () => ({ then() {} }), setTitle() {}, close() {}, minimize() {}, args: [], onArgs: null };
  const ctx = vm.createContext({ document, console, URL, URLSearchParams, location: { search: '', origin: 'http://127.0.0.1' },
    screen: { width: 1280, height: 800 }, innerWidth: 1280, innerHeight: 800,
    setTimeout: () => 1, clearTimeout() {}, setInterval() { return 1; }, clearInterval() {}, requestAnimationFrame() { return 1; },
    cancelAnimationFrame() {}, addEventListener() {}, removeEventListener() {},
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    localStorage: { _d: {}, getItem(k) { return this._d[k] ?? null; }, setItem(k, v) { this._d[k] = String(v); } },
    navigator: { clipboard: { writeText() {}, readText: async () => '' } }, Lumina: L, LWin, CSS: { escape: s => s } });
  ctx.window = ctx;
  for (const b of blocks) vm.runInContext(b, ctx, { filename: file });
  return ctx;
}
const out = {};
const calc = runPage('src/ui/apps/calculator.html');
out.calc = JSON.parse(vm.runInContext('JSON.stringify([evaluate([2,"+",3,"*",4]), evaluate(["(",2,"+",3,")","*",4]), evaluate([2,"^",3,"^",2]), closeParens([2,"+","(",3,"*",4]).join(" ")])', calc));
const store = runPage('src/ui/apps/store.html');
out.store = JSON.parse(vm.runInContext('CAT = {apps:[{id:"a",installed:false,kind:"apt"},{id:"b",installed:true,kind:"apt"},{id:"c",installed:false,kind:"flatpak"},{id:"d",installed:false,kind:"android"},{id:"e",installed:false,kind:"exe"}]}; JSON.stringify(installableIds())', store));
const tm = runPage('src/ui/apps/taskmgr.html');
out.tm = JSON.parse(vm.runInContext('JSON.stringify([heat(25,25), heat(0.1,25), appId({cmd:"lumina-app notepad /tmp/x"}), appId({cmd:"/usr/bin/firefox"}), nameOf({name:"lumina-shell"}), nameOf({name:"weird-proc"})])', tm));
const files = runPage('src/ui/apps/files.html');
out.files = JSON.parse(vm.runInContext('JSON.stringify([nameOf("home:"), nameOf("computer:"), nameOf("search:budget"), nameOf("/home/u/Documents"), nameOf("/"), (()=>{sortKey="size";sortDir=1;return sorted([{name:"b",dir:0,size:20},{name:"a",dir:0,size:10},{name:"z",dir:1,size:0}]).map(x=>x.name);})(), (()=>{sortKey="name";sortDir=-1;return sorted([{name:"a",dir:0,size:1},{name:"b",dir:0,size:2}]).map(x=>x.name);})()])', files));
console.log(JSON.stringify(out));
"""
        result = subprocess.run([node, "-e", script], capture_output=True, text=True,
                                encoding="utf-8", cwd=str(ROOT), timeout=30)
        if result.returncode != 0:
            raise AssertionError(result.stderr or result.stdout)
        cls.out = json.loads(result.stdout)

    def test_calculator_evaluates_precedence_parentheses_and_powers(self):
        self.assertEqual(self.out["calc"], [14, 20, 512, "2 + ( 3 * 4 )"])

    def test_store_installable_ids_filters_installed_and_non_package_kinds(self):
        self.assertEqual(self.out["store"], ["a", "c"])

    def test_taskmgr_heat_app_id_and_friendly_names(self):
        heat, cold, app_id, no_app, friendly, raw = self.out["tm"]
        self.assertTrue(heat.startswith("background:rgba(var(--accent-rgb),"))
        self.assertEqual(cold, "")
        self.assertEqual(app_id, "notepad")
        self.assertIsNone(no_app)
        self.assertEqual(friendly, "Lumina desktop")
        self.assertEqual(raw, "weird-proc")

    def test_files_name_resolution_and_sorting(self):
        home, computer, search, doc, root, by_size, by_name_desc = self.out["files"]
        self.assertEqual([home, computer, search, doc, root], ["Home", "This PC", "Search: budget", "Documents", "System"])
        self.assertEqual(by_size, ["z", "a", "b"])
        self.assertEqual(by_name_desc, ["b", "a"])


class AppWiringTests(unittest.TestCase):
    def test_app_api_references_are_registered_in_api(self):
        tree = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
        routes = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "p":
                for comparator in node.comparators:
                    if isinstance(comparator, ast.Constant) and isinstance(comparator.value, str) and comparator.value.startswith("/api/"):
                        routes.add(comparator.value)
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "startswith" and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "p"):
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("/api/"):
                        routes.add(arg.value + "*")
        self.assertGreaterEqual(len(routes), 150)
        ui = ROOT / "src/ui"
        pages = list((ui / "apps").glob("*.html")) + list(ui.glob("*.html")) + list((ui / "js").glob("*.js"))
        missing = []
        for page in pages:
            for endpoint in re.findall(r"['\"`](/api/[A-Za-z0-9_/-]+)", page.read_text(encoding="utf-8")):
                if endpoint in routes:
                    continue
                if any(route.endswith("*") and endpoint.startswith(route[:-1]) for route in routes):
                    continue
                missing.append((page.name, endpoint))
        self.assertEqual(missing, [], "UI references unregistered API endpoints")

    def test_every_app_page_has_a_lumina_app_window_size(self):
        app = (ROOT / "src/bin/lumina-app").read_text(encoding="utf-8")
        tree = ast.parse(app)
        sizes = None
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SIZES" for t in node.targets):
                sizes = ast.literal_eval(node.value)
                break
        self.assertIsNotNone(sizes)
        pages = {p.stem for p in (ROOT / "src/ui/apps").glob("*.html")}
        self.assertEqual(set(sizes), pages)
        for aid, dims in sizes.items():
            self.assertEqual(len(dims), 2, aid)
            self.assertTrue(all(isinstance(v, int) and v > 0 for v in dims), aid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
