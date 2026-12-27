#!/usr/bin/env python3
"""LuminaOS AI Assistant tests (file contracts + behavioural security suite).

Behavioural tests live in tools/test-platform.py (AITests) and are executed
here too, so `python tools/test-ai.py` checks both the wiring and the actual
allowlist / key-storage / error-handling behaviour.
"""
import ast
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent


def load_ai_service():
    spec = importlib.util.spec_from_file_location("lumina_ai_service_contract", ROOT / "src/lib/lumina/ai_service.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_platform_tests():
    spec = importlib.util.spec_from_file_location("lumina_test_platform", ROOT / "tools" / "test-platform.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumina_test_platform"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_ai_app_exists():
    app = ROOT / "src/ui/apps/ai-assistant.html"
    assert app.is_file(), "ai-assistant.html missing"
    content = app.read_text(encoding="utf-8")
    for marker in ("AI Assistant", "model-select", "/api/ai/models", "/api/ai/chat",
                   "local-btns", "lumina.js", "window.js", "/api/ai/execute", "/api/ai/config"):
        assert marker in content, f"ai-assistant.html missing {marker}"
    # Rendered LLM text must be HTML-escaped before formatting
    assert "esc(String(text" in content, "assistant output must be escaped"
    assert "confirmed === 'Execute'" not in content, "L.dialog resolves true, not a label"
    print("  [OK] AI Assistant app page exists and escapes output")


def test_ai_icon_exists():
    icon = ROOT / "src/ui/img/apps/ai-assistant.svg"
    assert icon.is_file(), "ai-assistant.svg missing"
    content = icon.read_text(encoding="utf-8")
    assert "svg" in content, "Invalid SVG"
    print("  [OK] AI Assistant icon exists")


def test_ai_desktop_entry():
    desktop = ROOT / "src/data/applications/lumina-ai-assistant.desktop"
    assert desktop.is_file(), "lumina-ai-assistant.desktop missing"
    content = desktop.read_text(encoding="utf-8")
    for marker in ("[Desktop Entry]", "Exec=lumina-app ai-assistant", "Icon=lumina-ai-assistant", "AI Assistant"):
        assert marker in content, f"desktop entry missing {marker}"
    print("  [OK] AI Assistant desktop entry exists")


def test_ai_service_module_and_wrapper():
    core = ROOT / "src/lib/lumina/ai_service.py"
    wrapper = ROOT / "src/libexec/lumina-ai-service"
    assert core.is_file(), "src/lib/lumina/ai_service.py missing"
    assert wrapper.is_file(), "wrapper missing"
    core_src = core.read_text(encoding="utf-8")
    wrap_src = wrapper.read_text(encoding="utf-8")
    for marker in ("class AIHandler", "/api/ai/chat", "Nous", "shell=False", "SAFE_ACTIONS"):
        assert marker in core_src, f"ai_service.py missing {marker}"
    assert "AIHandler" in wrap_src, "wrapper must import AIHandler"
    assert "shell=True" not in core_src, "AI service must never use shell=True"
    ai = load_ai_service()
    assert isinstance(ai.AIHandler, type), "AIHandler must be a class"
    for name in ("resolve_action", "execute", "extract_actions", "get_config", "status"):
        assert callable(getattr(ai, name, None)), f"ai_service missing callable {name}"
    assert ai.SAFE_ACTIONS, "SAFE_ACTIONS must not be empty"
    print("  [OK] AI core module and wrapper present")


def test_ai_api_endpoints():
    api = (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8")
    tree = ast.parse(api)
    routes = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "p":
            for comparator in node.comparators:
                if isinstance(comparator, ast.Constant) and isinstance(comparator.value, str):
                    routes.add(comparator.value)
    for endpoint in ("/api/ai/models", "/api/ai/status", "/api/ai/config", "/api/ai/chat", "/api/ai/execute"):
        assert endpoint in routes, f"API route table missing {endpoint}"
    assert "127.0.0.1:7701" not in api, "AI must be served in-process, not proxied to an unauthenticated port"
    print("  [OK] AI endpoints served in-process via main API")


def test_build_integration():
    build = (ROOT / "build.sh").read_text(encoding="utf-8")
    assert 'install -m 755 "$SRC/libexec/lumina-ai-service"' in build, "AI wrapper not installed from libexec"
    loop = build.split("for b in ", 1)[1].split("; do", 1)[0]
    assert "lumina-ai-service" not in loop, "lumina-ai-service must not be in the src/bin install loop"
    assert "systemctl enable lumina-ai-service" not in build, "AI must never be enabled as a root system service"
    print("  [OK] build.sh installs AI wrapper safely (no root service)")


def test_systemd_unit_is_hardened_user_unit():
    unit = (ROOT / "src/libexec/lumina-ai-service.service").read_text(encoding="utf-8")
    for marker in ("[Unit]", "[Service]", "lumina-ai-service", "NoNewPrivileges=true",
                   "WantedBy=default.target"):
        assert marker in unit, f"unit missing {marker}"
    assert "WantedBy=multi-user.target" not in unit, "AI unit must not be a system service"
    assert "User=root" not in unit
    print("  [OK] AI systemd unit is a hardened user unit")


def test_safe_commands_are_read_only_and_exact():
    core = (ROOT / "src/lib/lumina/ai_service.py").read_text(encoding="utf-8")
    for group in ("system_info", "update_check", "security_scan", "performance"):
        assert group in core, f"Missing safe command group: {group}"
    defs = core.split("SAFE_ACTIONS = {", 1)[1].split("FORBIDDEN_SHELL_CHARS", 1)[0]
    assert "rm -rf" not in defs, "destructive cleanup command must not exist in allowlist definitions"
    assert '"rm"' not in defs and "'rm'" not in defs
    assert "shell=True" not in core
    assert "COMMAND_INDEX.get(" in core and "re.search(safe_info" not in core
    ai = load_ai_service()
    assert ai.SAFE_ACTIONS, "SAFE_ACTIONS must not be empty"
    for aid, action in ai.SAFE_ACTIONS.items():
        resolved, _ = ai.resolve_action({"action_id": aid})
        assert resolved is not None and resolved["id"] == aid, f"action {aid} must resolve by id"
        for token in action.get("argv") or []:
            assert token not in ("rm", "sudo", "apt-get"), f"unsafe token {token} in {aid}"
            assert re.search(r"[;|&$`\n]", token) is None, f"shell metacharacter in {aid}: {token}"
    action, _ = ai.resolve_action({"command": "free -m"})
    assert action is not None and action["id"] == "memory_info"
    assert ai.resolve_action({"command": "free -m -s 1"})[0] is None
    assert ai.resolve_action({"command": "free -m; id"})[0] is None
    code, out = ai.execute({"command": "free -m; id"})
    assert code == 403 and not out["ok"], "injection command must be refused"
    print("  [OK] Safe action allowlist is read-only and exact-match")


def test_ai_assistant_escapes_markdown_and_matches_allowlist():
    node = shutil.which("node")
    assert node, "node is required for AI assistant runtime checks"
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
    querySelector() { return null; }, querySelectorAll() { return []; } };
  let html = '';
  Object.defineProperty(e, 'innerHTML', { get() { return html; }, set(v) { html = String(v); } });
  Object.defineProperty(e, 'className', { get() { return [...e.classList._s].join(' '); }, set(v) { e.classList._s = new Set(String(v).split(/\s+/).filter(Boolean)); } });
  return e;
}
function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
const html = fs.readFileSync('src/ui/apps/ai-assistant.html', 'utf8');
const blocks = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const root = makeEl('html'), body = makeEl('body');
const document = { documentElement: root, body, createElement: makeEl, getElementById() { return makeEl('div'); },
  querySelector() { return makeEl('div'); }, querySelectorAll() { return []; }, addEventListener() {}, removeEventListener() {} };
const L = { esc, tr: (k, en) => en || k, on() {}, icon() { return ''; }, menu() {}, native() {}, appName: a => a,
  bytes: n => String(n), get: async () => ({}), post: async () => ({ ok: true }), locale: () => 'en-GB', isRTL: () => false,
  qs: new URLSearchParams(''), settings: {}, ready: false, sys: {}, dialog: async () => null, debounce: f => f,
  launch: async () => ({ ok: true }), app: async () => ({ ok: true }), notify() {}, setSettings: async () => ({}),
  ui: async () => ({}), motion: { on() { return false; }, ripple() {}, sync() {}, cancelAll() {} },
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
for (const b of blocks) vm.runInContext(b, ctx, { filename: 'ai-assistant.html' });
const out = vm.runInContext(`JSON.stringify({
  script: fmt('<script>alert(1)</script>'),
  markdown: fmt('**bold** and \`code\`'),
  jsUrl: fmt('[x](javascript:alert(1))'),
  httpsUrl: fmt('[ok](https://example.com/a)'),
  bubble: bubbleHTML('assistant', '<img src=x onerror=alert(1)>', false),
  actions: LOCAL_ACTIONS,
})`, ctx);
console.log(out);
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True,
                            encoding="utf-8", cwd=str(ROOT), timeout=30)
    assert result.returncode == 0, result.stderr or result.stdout
    out = json.loads(result.stdout)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out["script"]
    assert "<script>" not in out["script"]
    assert "<strong>bold</strong>" in out["markdown"]
    assert "<code>code</code>" in out["markdown"]
    assert "<a href=\"javascript:" not in out["jsUrl"]
    assert "[x](javascript:alert(1))" in out["jsUrl"]
    assert '<a href="https://example.com/a" target="_blank" rel="noopener noreferrer">ok</a>' in out["httpsUrl"]
    assert "&lt;img" in out["bubble"] and "<img" not in out["bubble"]
    ai = load_ai_service()
    for aid, action in out["actions"].items():
        assert aid in ai.SAFE_ACTIONS, f"LOCAL_ACTIONS {aid} missing from SAFE_ACTIONS"
        if action.get("cmd"):
            resolved, _ = ai.resolve_action({"command": action["cmd"]})
            assert resolved is not None and resolved["id"] == aid, f"LOCAL_ACTIONS command for {aid} is not canonical"
    print("  [OK] AI assistant escapes rendered output and matches the backend allowlist")


def test_docs_honest():
    readme = ROOT / "AI_ASSISTANT_README.md"
    assert readme.is_file(), "AI_ASSISTANT_README.md missing"
    content = readme.read_text(encoding="utf-8")
    assert len(content) > 1000
    assert "encrypted" not in content.lower() or "not encrypted" in content.lower() or "keyring" in content.lower()
    print("  [OK] AI documentation present")


def main():
    print("=" * 60)
    print("LuminaOS AI Assistant - Test Suite")
    print("=" * 60)
    tests = [test_ai_app_exists, test_ai_icon_exists, test_ai_desktop_entry,
             test_ai_service_module_and_wrapper, test_ai_api_endpoints, test_build_integration,
             test_systemd_unit_is_hardened_user_unit, test_safe_commands_are_read_only_and_exact,
             test_ai_assistant_escapes_markdown_and_matches_allowlist, test_docs_honest]
    failed = []
    for t in tests:
        try:
            t()
        except AssertionError as e:
            print(f"  [FAIL] {t.__name__}: {e}")
            failed.append(t.__name__)
        except Exception as e:
            print(f"  [ERROR] {t.__name__}: {e}")
            failed.append(t.__name__)

    # Behavioural suite (real allowlist / key / error tests)
    mod = load_platform_tests()
    suite = unittest.TestLoader().loadTestsFromTestCase(mod.AITests)
    print("  Running behavioural AI tests...")
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        failed.append("AITests")

    print("=" * 60)
    if failed:
        print("Failed:", ", ".join(failed))
        sys.exit(1)
    print("All AI Assistant tests passed (files + behaviour)!")


if __name__ == "__main__":
    main()
