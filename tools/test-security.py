#!/usr/bin/env python3
"""Security regression tests for the LuminaOS local API and helpers.

Locks in the 1.1 hardening:
  - CORS/origin/Host policy (no wildcard, no DNS rebinding, no cross-site)
  - per-boot token auth (header + query form, constant-time compare)
  - default-deny POST routing and the minimal OPEN_GET surface
  - CSP and nosniff headers
  - static /ui/ path confinement
  - privilege-escalation probe (priv_prefix)
  - no shell=True string commands left in api.py
  - lumina-pkg archive extraction and AppImage placement
  - lumina-ctl / lumina.js client token support
  - build.sh wiring for the ported 1.0.1 fixes

Runs anywhere Python 3 runs (no GTK/psutil needed): the API functions are
extracted from source via AST, mirroring tools/test-features.py.
"""
import ast
import hmac
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"
API_SRC = API.read_text(encoding="utf-8")
API_TREE = ast.parse(API_SRC, filename=str(API))
PKG = (ROOT / "src/libexec/lumina-pkg").read_text(encoding="utf-8")
CTL = (ROOT / "src/bin/lumina-ctl").read_text(encoding="utf-8")
JS = (ROOT / "src/ui/js/lumina.js").read_text(encoding="utf-8")
BUILD = (ROOT / "build.sh").read_text(encoding="utf-8")
PACKAGES = (ROOT / "packages.list").read_text(encoding="utf-8")


def extract(names):
    """AST-extract module-level functions/assignments by name."""
    body = [n for n in API_TREE.body
            if (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names)
            or (isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
    mod = ast.Module(body=body, type_ignores=[])
    return compile(mod, str(API), "exec")


def extract_handler_methods(names):
    """AST-extract methods from the Handler class body."""
    for n in API_TREE.body:
        if isinstance(n, ast.ClassDef) and n.name == "Handler":
            body = [m for m in n.body
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name in names]
            mod = ast.Module(body=body, type_ignores=[])
            return compile(mod, str(API), "exec")
    raise AssertionError("Handler class not found in api.py")


class BaseApiTests(unittest.TestCase):
    """Functional tests for extracted api.py functions."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="lumina-sec-")
        ns = {
            "os": os, "time": time, "threading": threading, "hmac": hmac,
            "secrets": secrets, "json": __import__("json"),
            "CACHE": cls.tmp.name,
            "TOKEN_FILE": os.path.join(cls.tmp.name, "api-token"),
            "PKG_HELPER": "/usr/libexec/lumina/lumina-pkg",
            # rate limiting state
            "RATE_LIMITS": {"default": {"max_requests": 60, "window_secs": 10},
                            "mutating": {"max_requests": 30, "window_secs": 10},
                            "auth": {"max_requests": 10, "window_secs": 60}},
            "_rate_state": {}, "_rate_lock": threading.Lock(),
            "AUDIT_FILE": os.path.join(cls.tmp.name, "audit.log"),
            "HOME": cls.tmp.name,
            # priv probe replaced in individual tests
            "sh_rc": lambda cmd, timeout=8, inp=None: (1, "denied"),
        }
        exec(extract({"api_token", "ensure_token", "token_ok", "rate_check",
                      "audit_log", "safe_path", "priv_prefix",
                      "gpu_renderer", "display_get", "net_get",
                      "PORT", "ALLOWED_HOSTS", "ALLOWED_ORIGINS"}), ns)
        cls.api = ns


class TokenTests(BaseApiTests):
    def test_token_roundtrip_and_mode(self):
        tok = self.api["ensure_token"]()
        self.assertTrue(tok and len(tok) >= 32)
        # file is 0600 (POSIX only; Windows chmod cannot express it)
        if os.name == "posix":
            self.assertEqual(os.stat(self.api["TOKEN_FILE"]).st_mode & 0o777, 0o600)
        self.assertEqual(self.api["api_token"](), tok)

    def test_token_ok_header(self):
        tok = self.api["ensure_token"]()
        good = types.SimpleNamespace(get=lambda k, d=None: tok)
        bad = types.SimpleNamespace(get=lambda k, d=None: "wrong")
        none = types.SimpleNamespace(get=lambda k, d=None: None)
        self.assertTrue(self.api["token_ok"](good))
        self.assertFalse(self.api["token_ok"](bad))
        self.assertFalse(self.api["token_ok"](none))


class OriginPolicyTests(BaseApiTests):
    """Handler._origin_allowed / _cors_headers / _token_ok, bound to a stub."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        exec(extract_handler_methods({"_origin_allowed", "_cors_headers", "_token_ok"}), cls.api)
        # bind the extracted methods to a stub namespace; staticmethod so the
        # test instance is not passed as the first argument
        cls.origin_allowed = staticmethod(
            lambda headers, command="GET": cls.api["_origin_allowed"](
                types.SimpleNamespace(headers=headers, command=command)))
        cls.cors_headers = staticmethod(
            lambda headers: cls.api["_cors_headers"](
                types.SimpleNamespace(headers=headers)))
        cls.token_ok_q = staticmethod(
            lambda headers, q: cls.api["_token_ok"](
                types.SimpleNamespace(headers=headers), q))

    def H(self, **kw):
        return {k: v for k, v in kw.items()}

    def test_same_origin_allowed(self):
        h = self.H(Host="127.0.0.1:7700", Origin="http://127.0.0.1:7700")
        self.assertTrue(self.origin_allowed(h))

    def test_foreign_origin_rejected(self):
        h = self.H(Host="127.0.0.1:7700", Origin="http://evil.example")
        self.assertFalse(self.origin_allowed(h))

    def test_dns_rebinding_host_rejected(self):
        h = self.H(Host="attacker.example:7700")
        self.assertFalse(self.origin_allowed(h))
        h2 = self.H(Host="127.0.0.1:9999")  # wrong port
        self.assertFalse(self.origin_allowed(h2))

    def test_cross_site_sec_fetch_rejected(self):
        h = self.H(Host="127.0.0.1:7700", **{"Sec-Fetch-Site": "cross-site"})
        self.assertFalse(self.origin_allowed(h))

    def test_form_post_rejected(self):
        # a 'simple' HTML form POST would carry no preflight; only JSON is OK
        h = self.H(Host="127.0.0.1:7700", **{"Content-Type": "application/x-www-form-urlencoded"})
        self.assertFalse(self.origin_allowed(h, command="POST"))
        j = self.H(Host="127.0.0.1:7700", **{"Content-Type": "application/json"})
        self.assertTrue(self.origin_allowed(j, command="POST"))

    def test_no_cors_header_for_foreign_origin(self):
        h = self.H(Origin="http://evil.example")
        self.assertEqual(self.cors_headers(h), {})
        h2 = self.H(Origin="http://localhost:7700")
        self.assertEqual(self.cors_headers(h2), {"Access-Control-Allow-Origin": "http://localhost:7700"})

    def test_query_token_accepted(self):
        tok = self.api["ensure_token"]()
        h = {}  # no header (EventSource)
        self.assertTrue(self.token_ok_q(h, {"token": tok}))
        self.assertFalse(self.token_ok_q(h, {"token": "nope"}))


class RateLimitTests(BaseApiTests):
    def test_rate_limit_kicks_in(self):
        ip = "10.9.9.9"
        allowed = sum(1 for _ in range(35) if self.api["rate_check"](ip, "mutating"))
        self.assertEqual(allowed, 30)  # 31st request in the window is refused


class PrivPrefixTests(BaseApiTests):
    def test_probes_the_helper_not_sudo_true(self):
        calls = []
        def fake_sh_rc(cmd, timeout=8, inp=None):
            calls.append(cmd)
            return (0, "") if cmd == ["sudo", "-n", "-l", "/usr/libexec/lumina/lumina-pkg"] else (1, "")
        self.api["sh_rc"] = fake_sh_rc
        self.assertEqual(self.api["priv_prefix"](),
                         ["sudo", "-n", "/usr/libexec/lumina/lumina-pkg"])
        self.assertIn(["sudo", "-n", "-l", "/usr/libexec/lumina/lumina-pkg"], calls)

    def test_falls_back_to_pkexec(self):
        self.api["sh_rc"] = lambda cmd, timeout=8, inp=None: (1, "denied")
        self.assertEqual(self.api["priv_prefix"](), ["pkexec", "/usr/libexec/lumina/lumina-pkg"])


class SafePathTests(BaseApiTests):
    def test_expanduser_and_abspath(self):
        env = {"HOME": self.tmp.name}
        if os.name == "nt":  # ntpath.expanduser prefers USERPROFILE
            env["USERPROFILE"] = self.tmp.name
        with patch.dict(os.environ, env):
            self.assertEqual(self.api["safe_path"]("~/x").lower(),
                             os.path.join(self.tmp.name, "x").lower())
        self.assertTrue(os.path.isabs(self.api["safe_path"]("rel")))


class SourceContractTests(unittest.TestCase):
    """Guards against re-introducing the fixed weaknesses."""

    def test_no_wildcard_cors(self):
        self.assertNotIn('"Access-Control-Allow-Origin", "*"', API_SRC)

    def test_csp_hardened(self):
        self.assertIn("frame-ancestors 'none'", API_SRC)
        self.assertIn("object-src 'none'", API_SRC)
        self.assertIn("base-uri 'self'", API_SRC)

    def test_nosniff_on_all_responses(self):
        self.assertIn('"X-Content-Type-Options", "nosniff"', API_SRC)

    def test_post_default_deny(self):
        # the auth check must run before any route handler
        m = re.search(r"def route_post\(self, p, b\):(.*?)if p ==", API_SRC, re.S)
        self.assertTrue(m, "route_post not found")
        self.assertIn("token_ok(self.headers)", m.group(1))
        self.assertNotIn("SENSITIVE_POST", API_SRC)

    def test_open_get_surface_is_minimal(self):
        m = re.search(r"OPEN_GET = frozenset\(\((.*?)\)\)", API_SRC, re.S)
        self.assertTrue(m, "OPEN_GET missing")
        items = re.findall(r'"(/[^"]+)"', m.group(1))
        self.assertIn("/api/health", items)
        self.assertIn("/api/auth/token", items)
        # data endpoints must NOT be in the open set
        for forbidden in ("/api/fs/list", "/api/fs/raw", "/api/settings",
                          "/api/procs", "/api/sys", "/api/fs/read"):
            self.assertNotIn(forbidden, items)

    def test_ui_static_confined(self):
        self.assertIn("os.path.realpath(os.path.join(UI", API_SRC)
        self.assertIn('startswith(UI + os.sep)', API_SRC)

    def test_log_message_strips_query(self):
        m = re.search(r"def log_message\(self.*?\n(.*?)def ", API_SRC, re.S)
        self.assertTrue(m)
        self.assertIn('split("?", 1)', m.group(1))

    def test_events_accept_query_token(self):
        m = re.search(r"def _token_ok\(self.*?\n(.*?)\n    def ", API_SRC, re.S)
        self.assertTrue(m)
        self.assertIn('(q or {}).get("token"', m.group(1))
        self.assertIn("compare_digest", m.group(1))

    def test_no_shell_true_string_commands(self):
        # every remaining sh()/sh_rc() call must use list form
        for m in re.finditer(r'\bsh(?:_rc)?\(\s*"([^"]*)"', API_SRC):
            self.fail("string command left in api.py: sh(%r)" % m.group(1))

    def test_app_open_whitelist(self):
        self.assertIn('"/api/app/open"', API_SRC)
        self.assertIn("re.fullmatch", API_SRC)

    def test_priv_prefix_wired_into_routes(self):
        self.assertEqual(API_SRC.count("priv_prefix("), 1 + 4)  # def + 4 call sites

    def test_lumina_ctl_sends_token(self):
        self.assertIn("api-token", CTL)
        self.assertIn("X-Lumina-Token", CTL)

    def test_js_client_token_support(self):
        self.assertIn("tokenUrl", JS)
        self.assertIn("'X-Lumina-Token'", JS)
        self.assertIn("?token='", JS)
        self.assertIn("/api/app/open", JS)

    def test_pkg_safe_extract(self):
        self.assertIn("safe_extract()", PKG)
        self.assertIn("--no-same-owner", PKG)
        self.assertNotIn('tar -xf "$f" -C "$dest"\n', PKG)
        self.assertIn("mktemp -d", PKG)
        self.assertIn("SUDO_USER", PKG)

    def test_validation_tools_send_token(self):
        vg = (ROOT / "tools/validate-guest.py").read_text(encoding="utf-8")
        bm = (ROOT / "tools/benchmark-performance.py").read_text(encoding="utf-8")
        self.assertIn("X-Lumina-Token", vg)
        self.assertIn("X-Lumina-Token", bm)

    def test_audit_log_rotates(self):
        self.assertIn("AUDIT_MAX_BYTES", API_SRC)
        self.assertIn('AUDIT_FILE + ".1"', API_SRC)

    def test_session_supervisor_backoff(self):
        sess = (ROOT / "src/bin/lumina-session").read_text(encoding="utf-8")
        self.assertIn("crashes", sess)
        self.assertIn("-ge 5", sess)

    def test_build_wires_101_fixes(self):
        for needle in ("lumina-autologin", "lumina-vbox-setup", "49-lumina.rules"):
            self.assertIn(needle, BUILD)
        for pkg in ("iproute2", "virtualbox-guest-additions-iso"):
            self.assertIn(pkg, PACKAGES)


if __name__ == "__main__":
    unittest.main(verbosity=2)
