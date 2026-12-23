#!/usr/bin/env python3
"""LuminaOS AI Assistant tests (file contracts + behavioural security suite).

Behavioural tests live in tools/test-platform.py (AITests) and are executed
here too, so `python tools/test-ai.py` checks both the wiring and the actual
allowlist / key-storage / error-handling behaviour.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent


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
    print("  [OK] AI core module and wrapper present")


def test_ai_api_endpoints():
    api = (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8")
    for endpoint in ("/api/ai/models", "/api/ai/status", "/api/ai/config", "/api/ai/chat", "/api/ai/execute"):
        assert endpoint in api, f"API missing {endpoint}"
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
    print("  [OK] Safe action allowlist is read-only and exact-match")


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
             test_docs_honest]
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
