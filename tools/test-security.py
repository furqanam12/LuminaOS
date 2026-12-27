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
import contextlib
import http.client
import json
import os
import queue
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
    """AST-extract module-level functions/classes/assignments by name."""
    body = [n for n in API_TREE.body
            if (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name in names)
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
            "hashlib": __import__("hashlib"), "re": re,
            "secrets": secrets, "json": __import__("json"),
            "CACHE": cls.tmp.name,
            "TOKEN_FILE": os.path.join(cls.tmp.name, "api-token"),
            "PKG_HELPER": "/usr/libexec/lumina/lumina-pkg",
            # rate limiting state
            "RATE_LIMITS": {"default": {"max_requests": 60, "window_secs": 10},
                            "mutating": {"max_requests": 30, "window_secs": 10},
                            "auth": {"max_requests": 10, "window_secs": 60},
                            "asset": {"max_requests": 1200, "window_secs": 10},
                            "search": {"max_requests": 30, "window_secs": 10},
                            "thumb": {"max_requests": 600, "window_secs": 10},
                            "metrics": {"max_requests": 180, "window_secs": 10}},
            "_rate_state": {}, "_rate_lock": threading.Lock(),
            "AUDIT_FILE": os.path.join(cls.tmp.name, "audit.log"),
            "AUDIT_MAX_BYTES": 512 * 1024,
            "_AUDIT_LOCK": threading.Lock(), "_AUDIT_BUF": [],
            "_AUDIT_FLUSH_AT": 16, "_AUDIT_FLUSH_SECS": 2.0, "_AUDIT_LAST": 0.0,
            "HOME": cls.tmp.name,
            "UI": os.path.join(cls.tmp.name, "ui"),
            "UFW_CONF": os.path.join(cls.tmp.name, "ufw.conf"),
            "shutil": shutil,
            # priv probe replaced in individual tests
            "sh_rc": lambda cmd, timeout=8, inp=None: (1, "denied"),
        }
        exec(extract({"api_token", "ensure_token", "token_ok", "rate_check", "rate_key",
                      "rate_bucket", "acquire_heavy_slot", "release_heavy_slot",
                      "audit_log", "_audit_flush", "safe_path", "priv_prefix",
                      "wallpaper_file", "_inside_dir", "_is_image_name", "thumb_source",
                      "_icon_roots", "_icon_name_allowed", "_icon_path_allowed",
                      "_valid_password", "ufw_enabled", "find_bin", "SYSTEM_BIN_DIRS",
                      "IMAGE_EXTS", "ICON_ROOTS",
                      "RATE_LIMITS", "RATE_BUCKETS", "ASSET_PREFIXES", "HEAVY_CONCURRENCY", "_heavy_slots",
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

    def test_token_ok_fails_closed_without_token(self):
        # A missing/unreadable token file must refuse requests, never open them.
        try:
            os.unlink(self.api["TOKEN_FILE"])
        except OSError:
            pass
        anyhdr = types.SimpleNamespace(get=lambda k, d=None: "anything")
        self.assertFalse(self.api["token_ok"](anyhdr))
        self.assertFalse(self.api["token_ok"]({}))
        self.api["ensure_token"](rotate=True)

    def test_token_ok_non_ascii_header_is_false(self):
        # hmac.compare_digest on str raises TypeError for non-ASCII; bytes compare must not.
        tok = self.api["ensure_token"]()
        hdr = types.SimpleNamespace(get=lambda k, d=None: "t\u00f6k\u00e9n-\u00fcnicode")
        self.assertFalse(self.api["token_ok"](hdr))
        good = types.SimpleNamespace(get=lambda k, d=None: tok)
        self.assertTrue(self.api["token_ok"](good))

    def test_ensure_token_fallback_is_0600(self):
        # If the atomic replace fails, the fallback write must still be 0600.
        with patch.object(os, "replace", side_effect=OSError("cross-device")):
            tok = self.api["ensure_token"](rotate=True)
        self.assertTrue(tok)
        self.assertEqual(self.api["api_token"](), tok)
        if os.name == "posix":
            self.assertEqual(os.stat(self.api["TOKEN_FILE"]).st_mode & 0o777, 0o600)
        self.api["ensure_token"](rotate=True)

    def test_ensure_token_fails_closed_when_write_fails(self):
        with patch.object(os, "open", side_effect=OSError("read-only cache")):
            with self.assertRaises(OSError):
                self.api["ensure_token"](rotate=True)
        self.api["ensure_token"](rotate=True)


class OriginPolicyTests(BaseApiTests):
    """Handler._origin_allowed / _cors_headers / _token_ok, bound to a stub."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        exec(extract_handler_methods({"_origin_allowed", "_cors_headers", "_token_ok", "_rate_key"}), cls.api)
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

    def test_rate_key_separates_authenticated_and_anonymous(self):
        tok = self.api["ensure_token"]()
        stub = lambda headers: types.SimpleNamespace(
            headers=headers, client_address=("127.0.0.1", 1234))
        authed = self.api["_rate_key"](stub({"X-Lumina-Token": tok}), None)
        anon = self.api["_rate_key"](stub({}), None)
        self.assertTrue(authed.startswith("token:"))
        self.assertTrue(anon.startswith("ip:"))
        self.assertNotEqual(authed, anon)
        self.assertNotIn(tok, authed)  # key is a digest, not the raw token


class TokenBootstrapHttpTests(unittest.TestCase):
    """End-to-end HTTP regression for the removed token bootstrap.

    A local process that cannot read the 0600 token file can forge any header
    (Sec-Fetch-Site: same-origin, Referer, Origin) but must never receive the
    session token.  Requests that carry the real token keep working.
    """

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="lumina-http-")
        env = {"HOME": cls.tmp.name, "USERPROFILE": cls.tmp.name}
        fake_ps = types.ModuleType("psutil")
        fake_ps.cpu_count = lambda: 1
        fake_ps.virtual_memory = lambda: types.SimpleNamespace(total=1)
        fake_ps.boot_time = lambda: 0
        fake_ps.net_io_counters = lambda: None
        fake_pwd = types.ModuleType("pwd")
        fake_pwd.getpwuid = lambda uid: types.SimpleNamespace(
            pw_name="lumina", pw_gecos="Lumina", pw_dir=cls.tmp.name)
        saved_mods = {k: sys.modules.get(k) for k in ("psutil", "pwd")}
        saved_path = list(sys.path)
        sys.modules["psutil"] = fake_ps
        sys.modules["pwd"] = fake_pwd
        try:
            with patch.dict(os.environ, env):
                ns = {"__name__": "lumina.api_http_test", "__file__": str(API)}
                exec(compile(API_SRC, str(API), "exec"), ns)
        finally:
            sys.path[:] = saved_path
            for k, v in saved_mods.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
        cls.api = ns
        cls.token = ns["ensure_token"](rotate=True)
        cls.srv = ns["ThreadingHTTPServer"](("127.0.0.1", 0), ns["Handler"])
        cls.srv.daemon_threads = True
        port = cls.srv.server_address[1]
        cls.port = port
        ns["ALLOWED_HOSTS"] = {"127.0.0.1:%d" % port, "localhost:%d" % port,
                               "[::1]:%d" % port}
        ns["ALLOWED_ORIGINS"] = {"http://127.0.0.1:%d" % port,
                                 "http://localhost:%d" % port,
                                 "http://[::1]:%d" % port}
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        with contextlib.suppress(Exception):
            cls.srv.shutdown()
            cls.srv.server_close()
        cls.tmp.cleanup()

    def _request(self, method, path, headers=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": "127.0.0.1:%d" % self.port}
        h.update(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h.setdefault("Content-Type", "application/json")
        try:
            conn.request(method, path, body=data, headers=h)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def test_forged_same_origin_header_cannot_fetch_token(self):
        for hdrs in (
            {"Sec-Fetch-Site": "same-origin"},
            {"Referer": "http://127.0.0.1:%d/ui/desktop.html" % self.port},
            {"Sec-Fetch-Site": "same-origin",
             "Origin": "http://127.0.0.1:%d" % self.port},
        ):
            status, raw = self._request("GET", "/api/auth/token", hdrs)
            self.assertIn(status, (403, 404), (hdrs, status, raw))
            self.assertNotIn(self.token.encode(), raw)
            self.assertNotIn(b'"token"', raw)

    def test_token_endpoint_returns_404_even_with_valid_token(self):
        status, raw = self._request("GET", "/api/auth/token",
                                    {"X-Lumina-Token": self.token})
        self.assertEqual(status, 404)
        self.assertNotIn(self.token.encode(), raw)

    def test_data_get_with_forged_header_and_no_token_is_refused(self):
        status, raw = self._request("GET", "/api/settings",
                                    {"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(status, 401)
        self.assertNotIn(self.token.encode(), raw)

    def test_data_get_with_real_token_works(self):
        status, raw = self._request("GET", "/api/settings",
                                    {"X-Lumina-Token": self.token})
        self.assertEqual(status, 200, raw)
        self.assertIn("theme", json.loads(raw.decode("utf-8")))

    def test_post_without_token_refused_and_with_token_works(self):
        status, _raw = self._request("POST", "/api/settings", body={})
        self.assertEqual(status, 401)
        status, raw = self._request("POST", "/api/settings",
                                    {"X-Lumina-Token": self.token}, body={})
        self.assertEqual(status, 200, raw)
        self.assertIn("theme", json.loads(raw.decode("utf-8")))


class RateLimitTests(BaseApiTests):
    def test_rate_limit_kicks_in(self):
        ip = "10.9.9.9"
        allowed = sum(1 for _ in range(35) if self.api["rate_check"](ip, "mutating"))
        self.assertEqual(allowed, 30)  # 31st request in the window is refused

    def test_icons_and_wallpapers_have_their_own_budget(self):
        # A screenful of <img> tags (dock + desktop icons + wallpaper + blur)
        # must not consume the data endpoint budget; the old shared 60/10s
        # bucket returned 429 for the tail of that burst, so the shell painted
        # broken-image glyphs and a black desktop on every login.
        ip = "10.9.9.10"
        allowed = sum(1 for _ in range(600) if self.api["rate_check"](ip, "asset"))
        self.assertEqual(allowed, 600)
        self.assertTrue(self.api["rate_check"](ip, "default"))

    def test_unauthenticated_client_cannot_exhaust_ui_budget(self):
        # All local clients share 127.0.0.1: the anonymous bucket can be
        # exhausted, but the authenticated session keeps its own budget.
        anon = self.api["rate_key"](None, "127.0.0.1")
        authed = self.api["rate_key"]("session-token", "127.0.0.1")
        self.assertEqual(sum(1 for _ in range(61) if self.api["rate_check"](anon, "default")), 60)
        self.assertFalse(self.api["rate_check"](anon, "default"))
        self.assertTrue(self.api["rate_check"](authed, "default"))
        self.assertTrue(self.api["rate_check"](authed, "mutating"))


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


class AssetConfinementTests(BaseApiTests):
    """P0-3: tokenless GET asset routes must never read arbitrary files."""

    def test_wallpaper_file_rejects_absolute_traversal_and_non_images(self):
        wf = self.api["wallpaper_file"]
        ui_wall = os.path.realpath(os.path.join(self.api["UI"], "img", "wallpapers"))
        user_wall = os.path.realpath(os.path.join(self.api["HOME"], ".local", "share", "lumina", "wallpapers"))
        self.assertEqual(wf("/etc/passwd"), "")
        self.assertEqual(wf("/etc/passwd.jpg"), "")
        self.assertEqual(wf("../../etc/passwd"), "")
        self.assertEqual(wf("user:../../etc/passwd"), "")
        self.assertEqual(wf("user:/etc/passwd"), "")
        self.assertEqual(wf("user:notes.txt"), "")
        self.assertEqual(wf("notes.txt"), "")
        self.assertEqual(wf(""), "")
        self.assertEqual(wf("aurora.jpg"), os.path.join(ui_wall, "aurora.jpg"))
        self.assertEqual(wf("user:shot.jpg"), os.path.join(user_wall, "shot.jpg"))

    def test_icon_route_theme_icons_only(self):
        allowed = self.api["_icon_name_allowed"]
        path_ok = self.api["_icon_path_allowed"]
        self.assertFalse(allowed("/etc/passwd"))
        self.assertFalse(allowed("/home/user/.cache/lumina/api-token"))
        self.assertFalse(allowed("../../etc/passwd"))
        self.assertFalse(allowed("a/b"))
        self.assertFalse(allowed(""))
        self.assertTrue(allowed("utilities-terminal"))
        self.assertTrue(allowed("org.gnome.Terminal"))
        self.assertTrue(allowed("/usr/share/icons/Adwaita/16x16/apps/x.png"))
        self.assertFalse(path_ok("/etc/passwd"))
        self.assertFalse(path_ok("/home/user/.cache/lumina/api-token"))
        self.assertTrue(path_ok(os.path.join(self.api["HOME"], ".local", "share", "icons", "x.png")))

    def test_fs_thumb_only_images_under_home(self):
        home = self.api["HOME"]
        os.makedirs(home, exist_ok=True)
        img = os.path.join(home, "picture.jpg")
        txt = os.path.join(home, "notes.txt")
        with open(img, "wb") as f:
            f.write(b"x")
        with open(txt, "w") as f:
            f.write("x")
        ts = self.api["thumb_source"]
        self.assertEqual(ts(img), os.path.realpath(img))
        self.assertEqual(ts(txt), "")
        self.assertEqual(ts("/etc/passwd"), "")
        self.assertEqual(ts("/etc/passwd.jpg"), "")
        self.assertEqual(ts(os.path.join(home, "..", "outside.jpg")), "")
        self.assertEqual(ts(""), "")

    def test_open_get_asset_routes_confined_in_source(self):
        m = re.search(r"OPEN_GET = frozenset\(\((.*?)\)\)", API_SRC, re.S)
        items = re.findall(r'"(/[^"]+)"', m.group(1))
        self.assertNotIn("/api/winthumb", items)
        self.assertIn("/api/fs/thumb", items)
        self.assertIn("/api/wallpaper/file", items)
        # winthumb requires the token and accepts digits only
        self.assertIn('re.fullmatch(r"\\d{1,12}", xid)', API_SRC)
        # fs/thumb resolves through thumb_source (home + image only)
        self.assertIn('src = thumb_source(q.get("path"))', API_SRC)
        # wallpaper routes resolve through the confined wallpaper_file
        self.assertIn('if os.path.isabs(name) or "/" in name', API_SRC)
        # icon route validates name and resolved path
        self.assertIn("_icon_name_allowed(name)", API_SRC)
        self.assertIn("_icon_path_allowed(f)", API_SRC)


class HelperHardeningTests(BaseApiTests):
    def test_ufw_enabled_reads_conf(self):
        conf = self.api["UFW_CONF"]
        with open(conf, "w") as f:
            f.write("ENABLED=yes\n")
        self.assertTrue(self.api["ufw_enabled"]())
        with open(conf, "w") as f:
            f.write('ENABLED="no"\n')
        self.assertFalse(self.api["ufw_enabled"]())
        os.unlink(conf)
        self.assertFalse(self.api["ufw_enabled"]())

    def test_find_bin_checks_system_dirs_when_path_misses_sbin(self):
        with tempfile.TemporaryDirectory(prefix="lumina-bin-") as tmp:
            p = os.path.join(tmp, "ufw")
            with open(p, "w") as f:
                f.write("#!/bin/sh\n")
            os.chmod(p, 0o755)
            self.api["SYSTEM_BIN_DIRS"] = (tmp,)
            self.api["shutil"] = types.SimpleNamespace(which=lambda name: None)
            self.assertEqual(self.api["find_bin"]("ufw"), p)
            self.assertIsNone(self.api["find_bin"]("not-there"))
            self.api["shutil"] = types.SimpleNamespace(which=lambda name: "/usr/bin/" + name)
            self.assertEqual(self.api["find_bin"]("ufw"), "/usr/bin/ufw")

    def test_firewall_status_and_toggle_use_find_bin(self):
        m = re.search(r'if p == "/api/firewall/status":(.*?)if p == ', API_SRC, re.S)
        self.assertTrue(m)
        self.assertIn('find_bin("ufw")', m.group(1))
        self.assertIn('"installed"', m.group(1))
        m2 = re.search(r'if p == "/api/firewall/toggle":(.*?)if p == ', API_SRC, re.S)
        self.assertTrue(m2)
        self.assertIn('find_bin("ufw")', m2.group(1))
        self.assertIn('"effective"', m2.group(1))

    def test_default_firewall_config_and_helper(self):
        conf = (ROOT / "system/etc/ufw/ufw.conf").read_text(encoding="utf-8")
        self.assertIn("ENABLED=yes", conf)
        defaults = (ROOT / "system/etc/default/ufw").read_text(encoding="utf-8")
        self.assertIn('DEFAULT_INPUT_POLICY="DROP"', defaults)
        self.assertIn('DEFAULT_OUTPUT_POLICY="ACCEPT"', defaults)
        self.assertIn('DEFAULT_FORWARD_POLICY="DROP"', defaults)
        self.assertIn("IPV6=yes", defaults)
        self.assertIn("systemctl enable ufw.service", BUILD)
        m = re.search(r"firewall-enable\)(.*?);;", PKG, re.S)
        self.assertTrue(m)
        self.assertIn("default deny incoming", m.group(1))
        self.assertIn("default allow outgoing", m.group(1))
        self.assertIn("--force enable", m.group(1))
        m2 = re.search(r"firewall-disable\)(.*?);;", PKG, re.S)
        self.assertTrue(m2)
        self.assertIn("disable", m2.group(1))

    def test_passing_checks_use_none_action_and_ui_hides_next(self):
        for needle in (
            'action=T("security.action.none", "None.") if tok',
            'action=T("security.action.none", "None.") if world_safe',
            'action=T("security.action.none", "None.") if gate_ok',
            'action=T("security.action.none", "None.") if audit_ok',
            'action=T("security.action.none", "None.") if timer_ok',
            'action=T("security.action.none", "None.") if fw_ok',
            'action=T("security.action.none", "None.") if encrypted',
            'action=T("security.action.none", "None.") if lock_ok',
            'action=T("security.action.none", "None.") if recent',
            'action=T("security.action.none", "None.") if rec_ok',
            'action=T("security.action.none", "None.") if not live',
            'action=T("security.action.none", "None.") if ok',
        ):
            self.assertIn(needle, API_SRC)
        for bad in ("rebuild from this source tree", "rebuild the ISO to install the GRUB recovery menu",
                    "Install ufw from the Store"):
            self.assertNotIn(bad, API_SRC)
        for rel in ("src/ui/apps/security.html", "src/ui/apps/settings.html"):
            html = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("!c.ok && c.action", html, rel)

    def test_security_status_actions_are_honest_when_checks_pass(self):
        bins = {"ufw": "/usr/sbin/ufw",
                "light-locker-command": "/usr/bin/light-locker-command",
                "light-locker": "/usr/bin/light-locker"}
        res = self._run_security_status(bins=bins, ufw_on=True,
                                        files={"/etc/grub.d/45_lumina_recovery"})
        by = {c["name"]: c for c in res["checks"]}
        self.assertTrue(by["Firewall (UFW)"]["ok"])
        self.assertEqual(by["Firewall (UFW)"]["status"], "Enabled")
        self.assertEqual(by["Firewall (UFW)"]["action"], "None.")
        self.assertTrue(by["Session lock"]["ok"])
        self.assertEqual(by["Session lock"]["action"], "None.")
        self.assertNotIn("Install", by["Session lock"]["action"])
        self.assertTrue(by["Recovery"]["ok"])
        self.assertEqual(by["Recovery"]["action"], "None.")
        self.assertNotIn("rebuild", by["Recovery"]["action"])
        self.assertTrue(by["Installed system"]["ok"])
        self.assertEqual(by["Installed system"]["action"], "None.")
        self.assertNotIn("Install LuminaOS", by["Installed system"]["action"])

    def test_security_status_firewall_and_lock_failures_point_at_real_controls(self):
        res = self._run_security_status(bins={"ufw": "/usr/sbin/ufw"}, ufw_on=False)
        by = {c["name"]: c for c in res["checks"]}
        fw = by["Firewall (UFW)"]
        self.assertFalse(fw["ok"])
        self.assertEqual(fw["status"], "Disabled")
        self.assertIn("Settings > Security", fw["action"])
        lock = by["Session lock"]
        self.assertFalse(lock["ok"])
        self.assertIn("sudo apt install light-locker", lock["action"])
        res2 = self._run_security_status(bins={})
        by2 = {c["name"]: c for c in res2["checks"]}
        fw2 = by2["Firewall (UFW)"]
        self.assertEqual(fw2["status"], "Unsupported")
        self.assertIn("sudo apt install ufw", fw2["action"])
        self.assertNotIn("Store", fw2["action"])

    def _run_security_status(self, bins=None, ufw_on=False, live=False, files=None):
        found = bins or {}
        tmp = tempfile.mkdtemp(prefix="lumina-sec-status-")
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        audit = os.path.join(tmp, "audit.log")
        open(audit, "a").close()
        token = os.path.join(tmp, "api-token")
        with open(token, "w") as f:
            f.write("tok")
        wanted = set(files or [])

        class FakePath:
            def isfile(self, p):
                return p in wanted or os.path.isfile(p)

            def isdir(self, p):
                return False

            def exists(self, p):
                return p in wanted or os.path.exists(p)

            def basename(self, p):
                return os.path.basename(p)

            def join(self, *a):
                return os.path.join(*a)

            def getmtime(self, p):
                return os.path.getmtime(p)

        class FakeOS:
            name = os.name
            W_OK = os.W_OK
            X_OK = os.X_OK
            path = FakePath()

            def access(self, p, mode):
                if p in wanted:
                    return True
                return os.access(p, mode)

            def stat(self, p):
                return os.stat(p)

        ns = {
            "_i18n": types.SimpleNamespace(
                translate=lambda lang, key, default=None, vars=None: (default or key)),
            "current_language": lambda: "en",
            "api_token": lambda: "tok", "TOKEN_FILE": token,
            "AUDIT_FILE": audit, "HOME": tmp, "CONF_DIR": tmp, "CACHE": tmp,
            "sh": lambda *a, **k: "", "sh_rc": lambda *a, **k: (0, ""),
            "find_bin": lambda name: found.get(name),
            "ufw_enabled": lambda: ufw_on,
            "is_live_session": lambda: live,
            "snapshots_info": lambda: {"supported": False},
            "token_ok": lambda h: bool(h.get("X-Lumina-Token")),
            "_backup": types.SimpleNamespace(read_registry=lambda home: {}),
            "shutil": types.SimpleNamespace(which=lambda name: None),
            "glob": types.SimpleNamespace(glob=lambda pat: []),
            "json": json, "re": re, "time": time, "os": FakeOS(),
        }
        tree = ast.parse(API_SRC, filename=str(API))
        fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "security_status"][0]
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(API), "exec"), ns)
        return ns["security_status"]()

    def test_valid_password(self):
        vp = self.api["_valid_password"]
        self.assertTrue(vp("correct horse battery staple"))
        self.assertFalse(vp(""))
        self.assertFalse(vp("line\nbreak"))
        self.assertFalse(vp("carriage\rreturn"))
        self.assertFalse(vp("nul\x00byte"))
        self.assertFalse(vp("x" * 300))

    def test_audit_rotation_chmods_rotated_file(self):
        audit = self.api["AUDIT_FILE"]
        old_max = self.api["AUDIT_MAX_BYTES"]
        try:
            with open(audit, "w") as f:
                f.write("x" * 100)
            if os.name == "posix":
                os.chmod(audit, 0o664)
            self.api["AUDIT_MAX_BYTES"] = 10
            self.api["_AUDIT_BUF"].append("line\n")
            self.api["_audit_flush"]()
            self.assertTrue(os.path.exists(audit + ".1"))
            if os.name == "posix":
                self.assertEqual(os.stat(audit + ".1").st_mode & 0o777, 0o600)
                self.assertEqual(os.stat(audit).st_mode & 0o777, 0o600)
        finally:
            self.api["AUDIT_MAX_BYTES"] = old_max
            for p in (audit, audit + ".1"):
                try:
                    os.unlink(p)
                except OSError:
                    pass


class SecurityHardeningContractTests(unittest.TestCase):
    def test_pkg_rejects_option_injection_and_uses_double_dash(self):
        self.assertIn('""|-*|=*', PKG)
        self.assertIn('$APT install --no-install-recommends -- "$@"', PKG)
        self.assertIn('$APT remove -- "$@"', PKG)
        self.assertIn('flatpak install --system -y --noninteractive flathub -- "$@"', PKG)
        self.assertIn('flatpak uninstall --system -y --noninteractive -- "$@"', PKG)
        self.assertIn('$APT install -t kali-rolling -- "$@"', PKG)
        # passwords arrive on stdin, never argv
        self.assertIn('IFS= read -r pass', PKG)
        self.assertNotIn('pass="${3:-}"', PKG)
        self.assertNotIn('pass="${2:-}"', PKG)
        self.assertIn('[ "$name" != "root" ]', PKG)
        self.assertIn('"$uid" -ge 1000', PKG)
        # API regex rejects leading '-'
        self.assertIn('r"[a-zA-Z0-9][a-zA-Z0-9.+_-]*"', API_SRC)
        self.assertNotIn('r"[a-zA-Z0-9.+_-]+"', API_SRC)

    def test_passwords_not_in_privileged_argv(self):
        self.assertNotIn('["user-passwd", user, str(b.get("new", ""))]', API_SRC)
        self.assertNotIn('["user-passwd", name, password]', API_SRC)
        self.assertNotIn('["user-add", name, full, password]', API_SRC)
        self.assertIn('["user-passwd", user], 30, inp=new + "\\n"', API_SRC)
        self.assertIn('["user-passwd", name], 30, inp=password + "\\n"', API_SRC)
        self.assertIn('["user-add", name, full], 60, inp=password + "\\n"', API_SRC)
        # account management uses the strict auth bucket
        bucket_line = API_SRC.split('bucket = "auth"', 1)[1].split("else", 1)[0]
        self.assertIn('"/api/users/password"', bucket_line)
        # root/system accounts refused
        self.assertIn('if name == "root":', API_SRC)
        self.assertIn('if uid < 1000:', API_SRC)

    def test_ctl_token_not_in_argv(self):
        self.assertIn("-K -", CTL)
        self.assertIn("X-Lumina-Token", CTL)
        self.assertNotIn("-H X-Lumina-Token:$TOK", CTL)
        self.assertNotIn("$HDR", CTL)

    def test_auto_updates_pipefail(self):
        unit = (ROOT / "src/libexec/lumina-auto-updates.service").read_text(encoding="utf-8")
        self.assertIn("pipefail", unit)
        self.assertIn("/bin/bash -eo pipefail -c", unit)

    def test_backup_private_and_narrow_scope(self):
        bk = (ROOT / "src/lib/lumina/backup.py").read_text(encoding="utf-8")
        self.assertIn("os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)", bk)
        self.assertIn("os.chmod(dest, 0o600)", bk)
        self.assertIn('".config/lumina"', bk)
        self.assertIn('".config/xfce4"', bk)
        self.assertNotIn('(".config", ".local/share/lumina")', bk)
        self.assertNotIn('".config/", ".local/share/lumina/"', bk)
        self.assertIn('"chromium"', bk)

    def test_single_settings_import_route(self):
        self.assertEqual(API_SRC.count('if p == "/api/settings/import":'), 1)
        m = re.search(r'if p == "/api/settings/import":(.*?)if p == ', API_SRC, re.S)
        self.assertIn("key not in DEFAULTS", m.group(1))

    def test_pkg_valid_rejects_leading_dash_live(self):
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("sh not available")
        script = (ROOT / "src/libexec/lumina-pkg").as_posix()
        for args in (["install", "--help"], ["flatpak-install", "-y"], ["install", "=foo"]):
            r = subprocess.run([sh, script] + args, capture_output=True, text=True, timeout=10)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("invalid package", r.stdout + r.stderr)


class ClipboardTests(BaseApiTests):
    """The clipboard history was 100% dead in the shipped tree (nothing ever
    called clipboard_add) plus three latent bugs: string index from the UI
    crashed clear(), 'Copy top item' picked the oldest entry, and the
    history file was world-readable."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import subprocess as _sub
        import shutil as _sh
        cls.api["subprocess"] = _sub
        cls.api["shutil"] = _sh
        exec(extract({"CLIP_DIR", "CLIP_FILE", "CLIP_MAX", "CLIP_MAX_ENTRY",
                      "_clip_lines", "_clip_write", "clipboard_history",
                      "clipboard_add", "clipboard_clear", "clipboard_copy"}), cls.api)
        # module-level side effects of the section are not extracted:
        # create the dir/file (and 0600) exactly as api.py does at import
        os.makedirs(cls.api["CLIP_DIR"], exist_ok=True)
        with open(cls.api["CLIP_FILE"], "w") as f:
            pass
        try:
            os.chmod(cls.api["CLIP_FILE"], 0o600)
            os.chmod(cls.api["CLIP_DIR"], 0o700)
        except OSError:
            pass
        cls.calls = []
        cls._real_run = _sub.run

    def setUp(self):
        # tests run alphabetically against a shared extracted namespace:
        # give every test a clean history file
        with open(self.api["CLIP_FILE"], "w") as f:
            pass

    def test_add_history_newest_first(self):
        self.api["clipboard_add"]("first-entry")
        self.api["clipboard_add"]("second-entry")
        items = self.api["clipboard_history"]()
        self.assertEqual([i["text"] for i in items],
                         ["second-entry", "first-entry"])  # 'top' = newest

    def test_add_ignores_empty_and_duplicates(self):
        self.api["clipboard_add"]("x")
        self.api["clipboard_add"]("x")   # consecutive duplicate
        self.api["clipboard_add"]("")    # empty
        items = self.api["clipboard_history"]()
        self.assertEqual(len(items), 1)

    def test_clear_string_index_from_ui(self):
        # Settings sends index as a string (DOM id) - used to raise TypeError
        self.api["clipboard_add"]("keep-me")
        self.api["clipboard_add"]("drop-me")
        self.assertTrue(self.api["clipboard_clear"](index="0", all=False))
        items = self.api["clipboard_history"]()
        self.assertEqual([i["text"] for i in items], ["keep-me"])

    def test_clear_invalid_index_is_safe(self):
        self.api["clipboard_add"]("safe")
        self.assertFalse(self.api["clipboard_clear"](index="abc"))
        self.assertEqual(len(self.api["clipboard_history"]()), 1)

    def test_copy_newest_first(self):
        self.api["clipboard_add"]("old")
        self.api["clipboard_add"]("new")
        calls = []
        class FakeRun:
            def __call__(self, *a, **k):
                calls.append((a, k.get("input")))
                return types.SimpleNamespace(returncode=0)
        self.api["subprocess"] = types.SimpleNamespace(run=FakeRun())
        r = self.api["clipboard_copy"](0)   # 'Copy top item'
        self.assertTrue(r["ok"])
        self.assertEqual(calls[0][1], "new")  # newest, not the oldest
        r = self.api["clipboard_copy"](99)
        self.assertFalse(r["ok"])

    def test_entry_size_cap(self):
        self.api["clipboard_add"]("A" * (8 * 1024 + 100))
        items = self.api["clipboard_history"]()
        self.assertLessEqual(len(items[0]["text"]), 8 * 1024)

    def test_clipboard_watcher_exists_and_gated(self):
        m = re.search(r"def _clipboard_watcher\(.*?\n(.*?)\n\n# ---", API_SRC, re.S)
        self.assertTrue(m, "_clipboard_watcher missing")
        self.assertIn('shutil.which("xclip")', m.group(1))
        self.assertIn("LUMINA_CLIPBOARD", API_SRC)  # opt-out env var
        m2 = re.search(r"def serve\(shell, port=None\).*?_clipboard_watcher", API_SRC, re.S)
        self.assertTrue(m2, "serve() must start the clipboard watcher")


class AutoUpdatesTests(unittest.TestCase):
    def test_systemd_unit_is_a_valid_shell(self):
        # systemd ExecStart is not a shell: bare && / | are passed to apt-get
        # as literal arguments (the shipped unit was doubly broken - it also
        # was never installed by build.sh)
        unit = (ROOT / "src/libexec/lumina-auto-updates.service").read_text(encoding="utf-8")
        m = re.search(r"ExecStart=(.+)", unit)
        self.assertTrue(m)
        # ExecStart must be wrapped in a shell: systemd would otherwise pass
        # && and | to apt-get as literal arguments.  The pipeline needs
        # pipefail (bash; dash has no pipefail) so a failed apt-get fails the unit.
        self.assertIn("/bin/bash -eo pipefail -c", m.group(1))
        self.assertIn("network-online.target", unit)

    def test_units_installed_and_timer_enabled(self):
        build = (ROOT / "build.sh").read_text(encoding="utf-8")
        self.assertIn("lumina-auto-updates.service", build)
        self.assertIn("lumina-auto-updates.timer", build)
        self.assertIn("enable lumina-auto-updates.timer", build)

    def test_broken_bash_daemon_removed(self):
        self.assertFalse((ROOT / "src/libexec/lumina-clipboard-daemon").exists(),
                         "the broken, never-installed clipboard daemon should be gone")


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
        # The token bootstrap endpoint must never be open (it is removed).
        self.assertNotIn("/api/auth/token", items)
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
        # def + call sites; every privileged operation must go through the helper.
        self.assertGreaterEqual(API_SRC.count("priv_prefix("), 1 + 17)
        for bad in ('"useradd"', '"userdel"', '"lpadmin"', '"chpasswd"'):
            self.assertNotIn(bad, API_SRC, "privileged command %s must run through lumina-pkg" % bad)

    def test_lumina_ctl_sends_token(self):
        self.assertIn("api-token", CTL)
        self.assertIn("X-Lumina-Token", CTL)

    def test_js_client_token_support(self):
        self.assertIn("tokenUrl", JS)
        self.assertIn("'X-Lumina-Token'", JS)
        self.assertIn("?token='", JS)
        self.assertIn("/api/app/open", JS)
        # The UI takes the token from the host-injected global, never from an
        # HTTP bootstrap endpoint or localStorage.
        self.assertIn("window.__LUMINA_TOKEN__", JS)
        self.assertNotIn("/api/auth/token", JS)
        self.assertNotIn("localStorage.getItem('lumina-token')", JS)
        self.assertNotIn("localStorage.setItem('lumina-token'", JS)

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

    def test_html_pages_get_csp_header(self):
        # CSP must be sent by _file (where HTML pages are actually served), not
        # only by _send (which was a dead branch for text/html).
        m = re.search(r"def _file\(self.*?\n    def ", API_SRC, re.S)
        self.assertTrue(m)
        self.assertIn("Content-Security-Policy", m.group(0))
        self.assertIn("CSP_VALUE", m.group(0))
        self.assertIn("Referrer-Policy", m.group(0))

    def test_token_bootstrap_removed(self):
        # The old /api/auth/token endpoint handed the session token to any
        # request carrying forgeable browser same-origin headers.  It is gone:
        # lumina-shell and lumina-app inject the token into their own WebKit
        # pages at document start, and the 0600 file serves native clients.
        m = re.search(r"OPEN_GET = frozenset\(\((.*?)\)\)", API_SRC, re.S)
        self.assertTrue(m, "OPEN_GET missing")
        self.assertNotIn("/api/auth/token", re.findall(r'"(/[^"]+)"', m.group(1)))
        self.assertNotIn('return self._send(200, {"token": ensure_token()})', API_SRC)
        tomb = re.search(
            r'if p == "/api/auth/token":\s*\n\s*audit_log\([^\n]+\)\s*\n'
            r'\s*return self\._send\(404, \{"error": "not found"\}\)', API_SRC)
        self.assertTrue(tomb, "removed token endpoint must return 404")
        # Tokenless asset routes still require browser same-origin headers;
        # data GETs and POSTs still require the token.
        self.assertIn("def _browser_same_origin(self):", API_SRC)
        self.assertIn("Sec-Fetch-Site", API_SRC)
        self.assertIn("Referer", API_SRC)
        m2 = re.search(r"if not authed:(.*?)return self\._send\(401", API_SRC, re.S)
        self.assertTrue(m2, "do_GET token gate not found")
        self.assertIn("_browser_same_origin()", m2.group(1))
        self.assertIn('p != "/api/health"', m2.group(1))
        self.assertIn("authed = self._token_ok(q)", API_SRC)
        # The shell and app hosts inject the token into their own pages.
        shell = (ROOT / "src/bin/lumina-shell").read_text(encoding="utf-8")
        app = (ROOT / "src/bin/lumina-app").read_text(encoding="utf-8")
        for src in (shell, app):
            self.assertIn("window.__LUMINA_TOKEN__", src)
            self.assertIn("UserScript.new", src)
            self.assertIn("UserScriptInjectionTime.START", src)
            self.assertIn("UserContentInjectedFrames.TOP_FRAME", src)
            self.assertIn("location.origin===", src)
            # WebKit URI patterns reject a port; the origin check pins it.
            self.assertIn('["http://127.0.0.1/*"]', src)
        # lumina-ctl and native clients keep reading the 0600 token file.
        self.assertIn("api-token", CTL)
        self.assertIn("X-Lumina-Token", CTL)

    def test_serve_rotates_token_and_avoids_port_collision(self):
        m = re.search(r"def serve\(shell, port=None\):(.*?)(?=\n\ndef |\Z)", API_SRC, re.S)
        self.assertTrue(m)
        body = m.group(1)
        self.assertIn("ensure_token(rotate=True)", body)
        self.assertIn("candidates", body)
        self.assertIn("_write_port_file(actual)", body)
        self.assertIn('os.environ["LUMINA_PORT"] = str(actual)', body)
        m2 = re.search(r"def ensure_token\(rotate=False\).*?(?=\n\ndef |\n# ---)", API_SRC, re.S)
        self.assertTrue(m2)
        self.assertIn("os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)", m2.group(0))

    def test_ai_is_in_process_not_unauthenticated_proxy(self):
        self.assertNotIn("127.0.0.1:7701", API_SRC)
        self.assertIn("_ai.chat(b)", API_SRC)
        self.assertIn("_ai.execute(b, stats_fn=stats, security_status_fn=security_status)", API_SRC)
        self.assertIn("_ai.set_config(b)", API_SRC)
        # AI GET routes must live in route_get, not route_post
        get_part = API_SRC.split("def route_get(self, p, q):", 1)[1].split("def wall_path", 1)[0]
        post_part = API_SRC.split("def route_post(self, p, b):", 1)[1]
        for ep in ("/api/ai/status", "/api/ai/models", "/api/ai/config", "/api/ops"):
            self.assertIn('"%s"' % ep, get_part)
        self.assertNotIn('if p == "/api/ai/models":', post_part)
        self.assertNotIn('if p == "/api/ai/status":', post_part)

    def test_no_fake_success_for_privileged_toggles(self):
        m = re.search(r'if p == "/api/firewall/toggle":(.*?)if p == ', API_SRC, re.S)
        self.assertTrue(m)
        self.assertIn("priv_prefix()", m.group(1))
        self.assertIn("ufw", m.group(1))
        self.assertIn('"effective"', m.group(1))
        m2 = re.search(r'if p == "/api/update/auto":(.*?)if p == ', API_SRC, re.S)
        self.assertTrue(m2)
        self.assertIn("priv_prefix()", m2.group(1))
        self.assertIn("auto_update_timer_state()", m2.group(1))
        ds_src = (ROOT / "src/lib/lumina/data_saver.py").read_text(encoding="utf-8")
        self.assertIn('AUTO_UPDATE_TIMER = "lumina-auto-updates.timer"', ds_src)
        self.assertNotIn("unattended-upgrades", API_SRC)

    def test_backup_routes_use_operation_manager(self):
        m = re.search(r'if p == "/api/backup/create":(.*?)if p == "/api/backup/verify"', API_SRC, re.S)
        self.assertTrue(m)
        self.assertIn("OPS.start(", m.group(0))
        self.assertIn("can_cancel=True", m.group(0))
        self.assertIn('OPS.register_handler("maintenance", "restore"', API_SRC)
        self.assertIn("on_phase", API_SRC)

    def test_session_supervisor_backoff(self):
        sess = (ROOT / "src/bin/lumina-session").read_text(encoding="utf-8")
        self.assertIn("crashes", sess)
        self.assertIn("-ge 5", sess)

    def test_build_wires_101_fixes(self):
        for needle in ("lumina-autologin", "lumina-vbox-setup", "49-lumina.rules"):
            self.assertIn(needle, BUILD)
        for pkg in ("iproute2", "virtualbox-guest-additions-iso"):
            self.assertIn(pkg, PACKAGES)


class RateBucketTests(BaseApiTests):
    """Per-endpoint rate-limit buckets isolate the expensive endpoints."""

    def setUp(self):
        self.api["_heavy_slots"] = {
            name: threading.BoundedSemaphore(limit)
            for name, limit in self.api["HEAVY_CONCURRENCY"].items()
        }

    def test_heavy_endpoints_have_dedicated_buckets(self):
        rb = self.api["rate_bucket"]
        self.assertEqual(rb("/api/fs/search"), "search")
        self.assertEqual(rb("/api/lens/search"), "search")
        self.assertEqual(rb("/api/fs/thumb"), "thumb")
        self.assertEqual(rb("/api/winthumb"), "thumb")
        self.assertEqual(rb("/api/wallpaper/preview"), "thumb")
        self.assertEqual(rb("/api/stats"), "metrics")
        self.assertEqual(rb("/api/sys"), "metrics")
        self.assertEqual(rb("/api/procs"), "metrics")

    def test_category_defaults_are_preserved(self):
        rb = self.api["rate_bucket"]
        self.assertEqual(rb("/api/icon"), "asset")
        self.assertEqual(rb("/api/winicon"), "asset")
        self.assertEqual(rb("/api/wallpaper/blur"), "asset")
        self.assertEqual(rb("/api/wallpaper/file"), "asset")
        self.assertEqual(rb("/api/events"), "asset")
        self.assertEqual(rb("/api/settings"), "default")
        self.assertEqual(rb("/api/fs/list"), "default")
        self.assertEqual(rb("/api/unknown"), "default")

    def test_search_burst_cannot_starve_metrics_or_default(self):
        key = "token:search-burst"
        allowed = sum(1 for _ in range(35) if self.api["rate_check"](key, "search"))
        self.assertEqual(allowed, 30)
        self.assertFalse(self.api["rate_check"](key, "search"))
        # The heavy bucket is isolated: metrics and ordinary data calls keep
        # their own budgets.
        self.assertTrue(self.api["rate_check"](key, "metrics"))
        self.assertTrue(self.api["rate_check"](key, "default"))

    def test_default_burst_cannot_starve_metrics(self):
        key = "token:default-burst"
        allowed = sum(1 for _ in range(65) if self.api["rate_check"](key, "default"))
        self.assertEqual(allowed, 60)
        self.assertFalse(self.api["rate_check"](key, "default"))
        self.assertTrue(self.api["rate_check"](key, "metrics"))

    def test_metrics_and_thumb_budgets(self):
        key = "token:metrics-budget"
        self.assertEqual(sum(1 for _ in range(185) if self.api["rate_check"](key, "metrics")), 180)
        self.assertFalse(self.api["rate_check"](key, "metrics"))
        key2 = "token:thumb-budget"
        self.assertEqual(sum(1 for _ in range(605) if self.api["rate_check"](key2, "thumb")), 600)
        self.assertFalse(self.api["rate_check"](key2, "thumb"))

    def test_heavy_concurrency_caps(self):
        acquire = self.api["acquire_heavy_slot"]
        release = self.api["release_heavy_slot"]
        self.assertIsNone(acquire("metrics"))
        self.assertIsNone(acquire("default"))
        held = []
        try:
            for _ in range(self.api["HEAVY_CONCURRENCY"]["search"]):
                slot = acquire("search")
                self.assertTrue(slot)
                held.append(slot)
            self.assertIs(acquire("search"), False)
            # Thumbnails keep their own slots while search is saturated.
            thumb = acquire("thumb")
            self.assertTrue(thumb)
            release(thumb)
            release(held.pop())
            again = acquire("search")
            self.assertTrue(again)
            held.append(again)
        finally:
            for slot in held:
                release(slot)
        final = acquire("search")
        self.assertTrue(final)
        release(final)


class BoundedServerTests(unittest.TestCase):
    """BoundedThreadingHTTPServer caps concurrent handlers and answers 503."""

    def _load_server(self):
        ns = {"threading": threading, "json": __import__("json"), "os": os,
              "time": time, "queue": queue, "socket": socket,
              "ThreadingHTTPServer": ThreadingHTTPServer, "MAX_WORKERS": 4}
        exec(extract({"BoundedThreadingHTTPServer"}), ns)
        return ns["BoundedThreadingHTTPServer"]

    def test_pool_cap_returns_503_and_releases_slots(self):
        Server = self._load_server()
        release = threading.Event()
        entered = threading.Event()
        entered_lock = threading.Lock()
        entered_count = [0]

        class SlowHandler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                with entered_lock:
                    entered_count[0] += 1
                    if entered_count[0] >= 2:
                        entered.set()
                release.wait(5)
                body = b'{"ok": true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = Server(("127.0.0.1", 0), SlowHandler, max_workers=2)
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        sockets = []

        def open_req():
            s = socket.create_connection(("127.0.0.1", port), timeout=5)
            s.sendall(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            sockets.append(s)
            return s

        def read_all(s):
            data = b""
            while True:
                chunk = s.recv(4096)
                if not chunk:
                    break
                data += chunk
            return data

        try:
            s1, s2 = open_req(), open_req()
            deadline = time.time() + 5
            while time.time() < deadline and not entered.is_set():
                time.sleep(0.01)
            self.assertTrue(entered.is_set())
            self.assertEqual(srv._active, 2)
            # The accept loop is not blocked by the two slow handlers: a third
            # connection is accepted and gets an immediate 503.
            s3 = open_req()
            data = read_all(s3)
            self.assertTrue(data.startswith(b"HTTP/1.1 503"), data[:80])
            self.assertIn(b"server busy", data)
            self.assertEqual(srv._rejected, 1)
            # Releasing the slow handlers frees the slots for new requests.
            release.set()
            for s in (s1, s2):
                self.assertIn(b"200 OK", read_all(s))
            deadline = time.time() + 5
            while time.time() < deadline and srv._active > 0:
                time.sleep(0.01)
            self.assertEqual(srv._active, 0)
            s4 = open_req()
            self.assertIn(b"200 OK", read_all(s4))
        finally:
            release.set()
            for s in sockets:
                try:
                    s.close()
                except OSError:
                    pass
            srv.shutdown()
            srv.server_close()
            thread.join(2)

    def test_serve_uses_bounded_server(self):
        m = re.search(r"def serve\(shell, port=None\):(.*?)(?=\n\ndef |\Z)", API_SRC, re.S)
        self.assertTrue(m)
        self.assertIn("BoundedThreadingHTTPServer((", m.group(1))
        self.assertIn("timeout = REQUEST_TIMEOUT", API_SRC)


class SseReaperTests(unittest.TestCase):
    """Hub reaps queues for disconnected SSE clients."""

    def _load_hub(self, **constants):
        ns = {"queue": queue, "threading": threading, "time": time,
              "json": __import__("json"),
              "SSE_CLIENT_TIMEOUT": 45.0, "SSE_REAP_INTERVAL": 15.0,
              "MAX_SSE_CLIENTS": 8, "SSE_QUEUE_MAX": 500}
        ns.update(constants)
        exec(extract({"Hub"}), ns)
        return ns["Hub"]

    def test_reap_drops_stale_queues_and_keeps_fresh_ones(self):
        Hub = self._load_hub()
        hub = Hub(client_timeout=10.0, reap_interval=60.0)
        stale = hub.add()
        fresh = hub.add()
        self.assertEqual(len(hub.clients), 2)
        now = time.monotonic()
        with hub.lock:
            hub.clients[stale] = now - 100.0
            hub.clients[fresh] = now
        self.assertEqual(hub.reap(now=now), 1)
        self.assertNotIn(stale, hub.clients)
        self.assertIn(fresh, hub.clients)
        hub.remove(fresh)
        self.assertEqual(len(hub.clients), 0)

    def test_touch_keeps_a_client_alive(self):
        Hub = self._load_hub()
        hub = Hub(client_timeout=10.0, reap_interval=60.0)
        q = hub.add()
        with hub.lock:
            hub.clients[q] = time.monotonic() - 100.0
        hub.touch(q)
        self.assertEqual(hub.reap(), 0)
        self.assertIn(q, hub.clients)
        hub.remove(q)

    def test_background_reaper_drops_disconnected_queue(self):
        Hub = self._load_hub()
        hub = Hub(client_timeout=0.05, reap_interval=0.02)
        q = hub.add()
        self.assertIsNotNone(q)
        deadline = time.time() + 3
        while time.time() < deadline and hub.clients:
            time.sleep(0.01)
        self.assertEqual(len(hub.clients), 0)

    def test_max_sse_clients_caps_streams(self):
        Hub = self._load_hub(MAX_SSE_CLIENTS=2)
        hub = Hub(reap_interval=60.0)
        q1 = hub.add()
        q2 = hub.add()
        self.assertIsNotNone(q1)
        self.assertIsNotNone(q2)
        self.assertIsNone(hub.add())
        hub.remove(q1)
        q3 = hub.add()
        self.assertIsNotNone(q3)
        hub.remove(q2)
        hub.remove(q3)

    def test_emit_delivers_and_skips_full_queues(self):
        Hub = self._load_hub(SSE_QUEUE_MAX=2)
        hub = Hub(reap_interval=60.0)
        q = hub.add()
        hub.emit("hello", {"n": 1})
        msg = q.get_nowait()
        self.assertIn('"event": "hello"', msg)
        for i in range(10):
            hub.emit("x", i)  # queue fills; emit must not raise
        self.assertTrue(q.full())
        hub.remove(q)

    def test_sse_route_cleans_up_on_write_failure(self):
        m = re.search(r'if p == "/api/events":(.*?)if p == "/api/settings":', API_SRC, re.S)
        self.assertTrue(m, "SSE route not found")
        body = m.group(1)
        self.assertIn("HUB.add()", body)
        self.assertIn("HUB.touch(qq)", body)
        self.assertIn("HUB.remove(qq)", body)
        self.assertIn("finally:", body)
        self.assertIn("SSE_WRITE_TIMEOUT", body)
        self.assertIn("SSE_PING_SECS", body)
        self.assertIn("503", body)

    def test_sse_endpoint_end_to_end(self):
        script = r'''
import os, socket, sys, tempfile, threading, time, types
root = sys.argv[1]
tmp = tempfile.mkdtemp(prefix="lumina-sse-")
os.environ["HOME"] = tmp
os.environ["USERPROFILE"] = tmp
os.environ["XDG_CONFIG_HOME"] = os.path.join(tmp, ".config")
os.environ["XDG_CACHE_HOME"] = os.path.join(tmp, ".cache")
os.environ["XDG_RUNTIME_DIR"] = os.path.join(tmp, "run")
os.makedirs(os.environ["XDG_RUNTIME_DIR"], exist_ok=True)
fake_ps = types.ModuleType("psutil")
fake_ps.cpu_count = lambda: 1
fake_ps.virtual_memory = lambda: types.SimpleNamespace(total=1)
fake_ps.boot_time = lambda: 0
fake_ps.net_io_counters = lambda: None
sys.modules["psutil"] = fake_ps
fake_pwd = types.ModuleType("pwd")
fake_pwd.getpwuid = lambda uid: types.SimpleNamespace(pw_name="lumina", pw_gecos="Lumina", pw_dir=tmp)
sys.modules["pwd"] = fake_pwd
sys.path.insert(0, os.path.join(root, "src", "lib"))
import lumina.api as api
assert api._ops_mod is sys.modules["lumina.ops"], "dual ops import"
assert "ops" not in sys.modules, "top-level ops duplicate loaded"
srv = api.BoundedThreadingHTTPServer(("127.0.0.1", 0), api.Handler, max_workers=4)
port = srv.server_address[1]
api.ALLOWED_HOSTS = {"127.0.0.1:%d" % port, "localhost:%d" % port, "[::1]:%d" % port}
api.ALLOWED_ORIGINS = {"http://127.0.0.1:%d" % port, "http://localhost:%d" % port, "http://[::1]:%d" % port}
threading.Thread(target=srv.serve_forever, daemon=True).start()
tok = api.ensure_token()
s = socket.create_connection(("127.0.0.1", port), timeout=5)
s.sendall(("GET /api/events?token=%s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % (tok, port)).encode())
buf = b""
deadline = time.time() + 5
while b": hello" not in buf and time.time() < deadline:
    buf += s.recv(4096)
assert b"200 OK" in buf and b": hello" in buf, buf[:200]
assert len(api.HUB.clients) == 1, len(api.HUB.clients)
s.close()
for i in range(10):
    api.HUB.emit("test", i)
    time.sleep(0.05)
deadline = time.time() + 3
while api.HUB.clients and time.time() < deadline:
    time.sleep(0.02)
assert len(api.HUB.clients) == 0, "SSE queue leaked after disconnect"
srv.shutdown()
srv.server_close()
print("SSE E2E OK")
'''
        r = subprocess.run([sys.executable, "-c", script, str(ROOT)],
                           capture_output=True, text=True, timeout=90)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SSE E2E OK", r.stdout)


class HardeningContractTests(unittest.TestCase):
    """Source contracts for the api.py hardening (imports, locks, SSE)."""

    def test_single_ops_import_path(self):
        self.assertEqual(API_SRC.count("from lumina import ops as _ops_mod"), 1)
        self.assertNotIn("import ops as _ops_mod",
                         API_SRC.replace("from lumina import ops as _ops_mod", ""))
        self.assertNotIn("except ImportError", API_SRC.split("import psutil", 1)[0])

    def test_lock_ordering_documented(self):
        m = re.search(r"# -+ lock ordering(.*?)\n\n", API_SRC, re.S)
        self.assertTrue(m, "lock ordering comment block missing")
        block = m.group(1)
        for name in ("OPS.lock", "Hub.lock", "_settings_lock", "_shadow_lock",
                     "_notif_lock", "_stats_lock", "_history_lock", "_drafts_lock",
                     "_wall_cache_lock", "_rate_lock", "_AUDIT_LOCK"):
            self.assertIn(name, block)

    def test_no_nested_locks_or_emit_inside_lock(self):
        tree = ast.parse(API_SRC, filename=str(API))
        lock_names = {"_rate_lock", "_AUDIT_LOCK", "_wall_cache_lock", "_settings_lock",
                      "_shadow_lock", "_notif_lock", "_stats_lock", "_history_lock",
                      "_drafts_lock"}

        def lock_name(node):
            if isinstance(node, ast.Name) and node.id in lock_names:
                return node.id
            if isinstance(node, ast.Attribute) and node.attr == "lock":
                return ast.unparse(node)
            return None

        problems = []

        class Visitor(ast.NodeVisitor):
            def __init__(self):
                self.held = []
                self.func = "?"

            def visit_FunctionDef(self, node):
                old = self.func
                self.func = node.name
                self.generic_visit(node)
                self.func = old

            def visit_With(self, node):
                names = [n for n in (lock_name(it.context_expr) for it in node.items) if n]
                if names:
                    if self.held:
                        problems.append("%s:%d nests %s inside %s" %
                                        (self.func, node.lineno, names, self.held))
                    self.held.extend(names)
                    for st in node.body:
                        self.visit(st)
                    for _ in names:
                        self.held.pop()
                else:
                    self.generic_visit(node)

            def visit_Call(self, node):
                if self.held:
                    fn = ast.unparse(node.func)
                    if fn.startswith("HUB.emit") or fn.startswith("OPS."):
                        problems.append("%s:%d calls %s while holding %s" %
                                        (self.func, node.lineno, fn, self.held))
                self.generic_visit(node)

        Visitor().visit(tree)
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
