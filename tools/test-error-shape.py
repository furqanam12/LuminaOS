#!/usr/bin/env python3
"""API error-shape consistency tests (LUMI-123).

Starts the real API server from src/lib/lumina/api.py on a free loopback port
with a temporary HOME and its own session token, then checks that error
responses use one shape: JSON {"ok": false, "error": "<non-empty string>"}
with an appropriate HTTP status (4xx for client errors, 5xx for server or
backend failures).  Endpoint-specific fields (msg, persisted, outputs, items,
...) must survive alongside ok/error because the UI reads them.

Run standalone:  python tools/test-error-shape.py
"""
import contextlib
import http.client
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src" / "lib" / "lumina"
API_FILE = LIB / "api.py"
JS_FILE = ROOT / "src" / "ui" / "js" / "lumina.js"


def _install_windows_pwd_shim(home):
    """Minimal pwd module so api.py can be imported on Windows."""
    if "pwd" in sys.modules:
        return
    import getpass

    user = os.environ.get("USERNAME") or getpass.getuser()

    class _Passwd:
        def __init__(self, name):
            self.pw_name = name
            self.pw_uid = 1000
            self.pw_gid = 1000
            self.pw_dir = home
            self.pw_shell = os.environ.get("COMSPEC", "cmd.exe")
            self.pw_gecos = name

    pwd = types.ModuleType("pwd")
    pwd.getpwuid = lambda uid: _Passwd(user)
    pwd.getpwnam = lambda name: _Passwd(name)
    pwd.getpwall = lambda: [_Passwd(user)]
    sys.modules["pwd"] = pwd


class Response:
    def __init__(self, status, raw, headers):
        self.status = status
        self.raw = raw
        self.headers = headers
        try:
            self.json = json.loads(raw.decode("utf-8"))
        except Exception:
            self.json = None

    @property
    def text(self):
        return self.raw.decode("utf-8", "replace")


class ApiHarness:
    """Starts the real API in-process against a temporary HOME."""

    def __init__(self):
        self.tmp = None
        self.api = None
        self.server = None
        self.port = None
        self.token = None
        self._saved_env = {}
        self._modules_before = set()

    def start(self):
        self.tmp = tempfile.mkdtemp(prefix="lumina-error-shape-")
        env = {
            "HOME": self.tmp,
            "USERPROFILE": self.tmp,  # Windows os.path.expanduser("~")
            "LUMINA_ROOT": str(ROOT / "src"),
            "LUMINA_CLIPBOARD": "0",
            "LUMINA_API_LOG": "0",
            "LUMINA_PORT": "0",
        }
        for key, value in env.items():
            self._saved_env[key] = os.environ.get(key)
            os.environ[key] = value
        if os.name == "nt":
            _install_windows_pwd_shim(self.tmp)
        if str(LIB) not in sys.path:
            sys.path.insert(0, str(LIB))
        self._modules_before = set(sys.modules)
        spec = importlib.util.spec_from_file_location("lumina_api_error_shape", str(API_FILE))
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        self.api = module
        self.server = module.serve(None, port=0)
        self.port = self.server.server_address[1]
        token_file = os.path.join(self.tmp, ".cache", "lumina", "api-token")
        with open(token_file, encoding="utf-8") as f:
            self.token = f.read().strip()
        if not self.token:
            raise AssertionError("API did not create a session token in the temporary HOME")

    def stop(self):
        if self.server is not None:
            with contextlib.suppress(Exception):
                self.server.shutdown()
                self.server.server_close()
            self.server = None
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        for name in list(sys.modules):
            if name not in self._modules_before:
                mod = sys.modules.get(name)
                path = getattr(mod, "__file__", None) or ""
                if path and os.path.realpath(path).startswith(os.path.realpath(str(LIB))):
                    sys.modules.pop(name, None)
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.tmp = None

    def reset_rate_limits(self):
        if self.api is not None:
            with self.api._rate_lock:
                self.api._rate_state.clear()

    def request(self, method, path, body=None, headers=None, raw_body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        hdrs = dict(headers or {})
        data = raw_body
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        try:
            conn.request(method, path, body=data, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read()
            status = resp.status
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        finally:
            conn.close()
        return Response(status, raw, resp_headers)

    def auth(self, extra=None):
        headers = {"X-Lumina-Token": self.token}
        if extra:
            headers.update(extra)
        return headers

    def get(self, path, headers=None):
        return self.request("GET", path, headers=headers or self.auth())

    def post(self, path, body=None, headers=None):
        return self.request("POST", path, body=body if body is not None else {},
                            headers=headers or self.auth())


class ErrorShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness = ApiHarness()
        cls.harness.start()

    @classmethod
    def tearDownClass(cls):
        cls.harness.stop()

    def setUp(self):
        self.harness.reset_rate_limits()

    def assertErrorShape(self, resp):
        self.assertIsInstance(resp.json, dict, "non-JSON error body: %r" % resp.text[:400])
        self.assertIs(resp.json.get("ok"), False, "ok must be false: %s" % resp.text[:400])
        err = resp.json.get("error")
        self.assertIsInstance(err, str, "error must be a string: %s" % resp.text[:400])
        self.assertTrue(err.strip(), "error must not be empty: %s" % resp.text[:400])
        return resp.json

    def assertError(self, resp, status, contains=None):
        self.assertEqual(resp.status, status, "HTTP %s: %s" % (resp.status, resp.text[:400]))
        body = self.assertErrorShape(resp)
        if contains is not None:
            self.assertIn(contains, body["error"])
        return body

    # ---------------------------------------------------------------- unit tests
    def test_error_payload_normalizes_shapes(self):
        error_payload = self.harness.api.error_payload
        self.assertEqual(error_payload(404, {"error": "not found"}),
                         {"ok": False, "error": "not found"})
        self.assertEqual(error_payload(500, {"ok": True, "error": "boom"}),
                         {"ok": False, "error": "boom"})
        self.assertEqual(error_payload(400, {"ok": False}),
                         {"ok": False, "error": "Request failed (HTTP 400)"})
        self.assertEqual(error_payload(400, {"ok": False, "error": ""}),
                         {"ok": False, "error": "Request failed (HTTP 400)"})
        self.assertEqual(error_payload(400, {"ok": False, "error": None, "msg": "command failed"}),
                         {"ok": False, "error": "command failed", "msg": "command failed"})
        self.assertEqual(error_payload(500, {"ok": False, "note": "could not write settings"}),
                         {"ok": False, "error": "could not write settings", "note": "could not write settings"})
        self.assertEqual(error_payload(400, {"ok": False, "error": 42}),
                         {"ok": False, "error": "42"})
        body = {"ok": False, "error": "bad", "persisted": False, "outputs": [1, 2]}
        out = error_payload(400, body)
        self.assertEqual(out, {"ok": False, "error": "bad", "persisted": False, "outputs": [1, 2]})
        self.assertIsNot(out, body, "error_payload must not mutate the caller's dict")
        self.assertEqual(error_payload(400, "plain text"), "plain text")

    def test_exception_status_mapping(self):
        exception_status = self.harness.api.exception_status
        psutil = self.harness.api.psutil
        self.assertEqual(exception_status(FileNotFoundError("x")), 404)
        self.assertEqual(exception_status(PermissionError("x")), 403)
        self.assertEqual(exception_status(ValueError("x")), 400)
        self.assertEqual(exception_status(KeyError("x")), 400)
        self.assertEqual(exception_status(TypeError("x")), 400)
        self.assertEqual(exception_status(RuntimeError("x")), 500)
        self.assertEqual(exception_status(psutil.NoSuchProcess(12345)), 404)
        self.assertEqual(exception_status(psutil.AccessDenied(12345)), 403)

    # ---------------------------------------------------------------- transport gates
    def test_gate_errors_have_standard_shape(self):
        evil = self.harness.request("GET", "/api/health", headers={"Origin": "http://evil.example"})
        self.assertError(evil, 403, "forbidden origin")
        rebind = self.harness.request("GET", "/api/health", headers={"Host": "evil.example"})
        self.assertError(rebind, 403, "forbidden origin")
        cross = self.harness.request("GET", "/api/health", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertError(cross, 403, "forbidden origin")
        form = self.harness.request("POST", "/api/settings", raw_body=b"{}",
                                    headers={"X-Lumina-Token": self.harness.token,
                                             "Content-Type": "text/plain"})
        self.assertError(form, 403, "forbidden origin")

    def test_auth_errors_have_standard_shape(self):
        get = self.harness.request("GET", "/api/settings")
        self.assertError(get, 401, "authentication required")
        post = self.harness.request("POST", "/api/settings", {"theme": "light"})
        self.assertError(post, 401, "authentication required")
        unknown = self.harness.request("POST", "/api/definitely-not-a-route", {})
        self.assertError(unknown, 401, "authentication required")
        wrong = self.harness.request("POST", "/api/settings", {"theme": "light"},
                                     headers={"X-Lumina-Token": "not-the-token"})
        self.assertError(wrong, 401, "authentication required")

    def test_unknown_routes_and_bad_bodies_have_standard_shape(self):
        get = self.harness.get("/api/definitely-not-a-route")
        self.assertError(get, 404, "unknown endpoint /api/definitely-not-a-route")
        post = self.harness.post("/api/definitely-not-a-route", {})
        self.assertError(post, 404, "unknown endpoint /api/definitely-not-a-route")
        bad_json = self.harness.request("POST", "/api/settings", raw_body=b"{not json",
                                        headers=self.harness.auth({"Content-Type": "application/json"}))
        self.assertError(bad_json, 400, "Invalid JSON body")
        not_object = self.harness.request("POST", "/api/settings", raw_body=b"[]",
                                          headers=self.harness.auth({"Content-Type": "application/json"}))
        self.assertError(not_object, 400, "JSON body must be an object")
        health = self.harness.request("GET", "/api/health")
        self.assertEqual(health.status, 200)
        self.assertIs(health.json.get("ok"), True)

    # ---------------------------------------------------------------- validation errors
    def test_validation_errors_are_4xx_with_standard_shape(self):
        cases = [
            ("POST", "/api/settings", {"language": "xx"}, 400, "Unsupported language"),
            ("POST", "/api/settings", {"wallpaper": "no-such-file.jpg"}, 400, "That picture could not be found"),
            ("POST", "/api/app/open", {"id": "Bad Id!"}, 400, "invalid app id"),
            ("POST", "/api/app/open", {"id": "no-such-app"}, 404, "unknown app"),
            ("POST", "/api/open-url", {"url": "javascript:alert(1)"}, 400, "Only http and https links can be opened"),
            ("POST", "/api/input/accel", {"value": 99}, 400, "Pointer speed must be between -10 and 10"),
            ("POST", "/api/input/touchpad", {"scrollMethod": "bogus"}, 400, "scrollMethod must be twofinger, edge or both"),
            ("POST", "/api/input/touchpad", {}, 400, "No touchpad setting provided"),
            ("POST", "/api/settings/import", {}, 400, "Expected a LuminaOS settings export"),
            ("POST", "/api/drafts", {"action": "bogus"}, 400, "Unknown draft action"),
            ("POST", "/api/drafts", {"action": "save", "text": 5}, 400, "Draft text must be a string"),
            ("POST", "/api/service", {"action": "explode", "name": "ssh"}, 400, "Invalid service action"),
            ("POST", "/api/service", {"action": "start", "name": "../bad"}, 400, "Invalid service name"),
            ("POST", "/api/snapshots", {"action": "create", "name": ".hidden"}, 400, "Invalid snapshot name"),
            ("POST", "/api/snapshots", {"action": "delete"}, 400, "Snapshot name is required"),
            ("POST", "/api/snapshots", {"action": "bogus"}, 400, "Unknown snapshot action"),
            ("POST", "/api/timezone", {"zone": "../etc"}, 400, "Invalid timezone"),
            ("POST", "/api/hostname", {"name": "-bad-"}, 400, "Use letters, digits and hyphens"),
            ("POST", "/api/terminal", {"mode": "bogus"}, 400, "Unknown terminal mode"),
            ("POST", "/api/compat/setup", {"what": "bogus"}, 400, "Unknown compatibility setup action."),
            ("POST", "/api/compat/setup", {"what": "darling"}, 400, "Darling is not bundled"),
            ("POST", "/api/power/profile", {"profile": "bogus"}, 400, "unknown profile"),
            ("POST", "/api/display/brightness", {"level": "abc"}, 400, "level must be a number from 0 to 100"),
            ("POST", "/api/audio/input/set", {"device": "bad device!"}, 400, "Invalid input device"),
            ("POST", "/api/backup/create", {"scopes": "settings"}, 400, "scopes must be a list of strings"),
            ("POST", "/api/backup/create", {"scopes": ["bogus"]}, 400, "Unknown backup scope"),
            ("POST", "/api/backup/restore", {}, 400, "Choose a backup file to restore"),
            ("POST", "/api/backup/restore", {"src": "/no/such/backup.tar.gz"}, 400, "Backup file was not found"),
            ("POST", "/api/users/add", {"name": "Bad Name", "password": "longenough1"}, 400, "Use lowercase letters"),
            ("POST", "/api/users/add", {"name": "root", "password": "longenough1"}, 400, "reserved"),
            ("POST", "/api/users/add", {"name": "alice", "password": ""}, 400, "A password is required."),
            ("POST", "/api/users/remove", {"name": "Bad Name"}, 400, "Invalid username."),
            ("POST", "/api/users/password", {"name": "root", "password": "longenough1"}, 400, "The root account cannot be changed here."),
            ("POST", "/api/accessibility/keyboard", {"layout": "de"}, 400, "Unsupported keyboard layout"),
            ("POST", "/api/accessibility/cursor-size", {"size": "abc"}, 400, "size must be 16-96"),
            ("POST", "/api/data-saver", {}, 400, "No valid Data Saver setting provided"),
            ("POST", "/api/settings/restore", {"rev": "abc"}, 400, "A numeric revision is required"),
            ("POST", "/api/settings/restore", {"rev": 999999}, 404, "Revision not found"),
            ("POST", "/api/rescue/os", {"action": "bogus"}, 400, "Unknown OS recovery action"),
            ("POST", "/api/rescue/reinstall", {"confirm": "no"}, 400, "Exact confirmation phrase is required"),
            ("POST", "/api/ops/cancel", {"id": "nope"}, 400, "Operation not found"),
            ("POST", "/api/ops/retry", {"id": "nope"}, 400, "Operation not found"),
            ("POST", "/api/privacy/clear", {"key": "bogus"}, 400, "Unknown privacy item"),
            ("POST", "/api/spaces/activate", {"id": "nope"}, 400, "Unknown Space"),
            ("POST", "/api/compat/profiles", {}, 400, "Application name is required"),
            ("POST", "/api/hardware/certification", {}, 400, "Missing required certification fields"),
            ("POST", "/api/bt", {"action": "pair", "address": "nope"}, 400, "Invalid Bluetooth address"),
            ("POST", "/api/bt", {"action": "bogus"}, 400, "Unknown Bluetooth action"),
            ("POST", "/api/audio/output/set", {"device": "no-such-sink"}, 400, "Unknown output device"),
            ("POST", "/api/display", {"output": "bad output!", "mode": "bogus"}, 400, "Invalid display output or mode"),
            ("POST", "/api/clipboard/copy", {"index": 9999}, 400, "index out of range"),
            ("POST", "/api/clipboard/clear", {"index": "abc"}, 400, "Could not clear the clipboard history"),
            ("POST", "/api/ai/config", {"api_key": "short"}, 400, "Enter a valid API key"),
            ("POST", "/api/ai/execute", {"action": "bogus"}, 403, "not in the read-only diagnostic allowlist"),
            ("GET", "/api/ops?id=nope", None, 404, "Operation not found"),
            ("GET", "/api/winthumb?xid=abc", None, 400, "invalid window id"),
            ("GET", "/api/fs/read?path=" + urllib.parse.quote(os.path.join(self.harness.tmp, "missing.txt"), safe=""),
             None, 404, "not found"),
            ("GET", "/api/fs/thumb?path=" + urllib.parse.quote(os.path.join(self.harness.tmp, "missing.jpg"), safe=""),
             None, 404, "not found"),
            ("GET", "/api/fs/list?path=" + urllib.parse.quote(os.path.join(self.harness.tmp, "missing-dir"), safe=""),
             None, 404, "Folder not found"),
        ]
        for method, path, body, status, contains in cases:
            with self.subTest(method=method, path=path, body=body):
                self.harness.reset_rate_limits()
                resp = self.harness.get(path) if method == "GET" else self.harness.post(path, body)
                self.assertError(resp, status, contains)

    def test_error_payloads_keep_endpoint_specific_fields(self):
        display = self.harness.post("/api/display", {"output": "bad output!", "mode": "bogus"})
        body = self.assertError(display, 400, "Invalid display output or mode")
        self.assertEqual(body.get("msg"), "Invalid display output or mode")
        audio = self.harness.post("/api/audio/output/set", {"device": "no-such-sink"})
        body = self.assertError(audio, 400, "Unknown output device")
        self.assertIsInstance(body.get("outputs"), list)
        listing = self.harness.get("/api/fs/list?path=" + urllib.parse.quote(
            os.path.join(self.harness.tmp, "missing-dir"), safe=""))
        body = self.assertError(listing, 404, "Folder not found")
        self.assertEqual(body.get("items"), [])
        self.assertIn("path", body)
        self.assertNotIn("status", body, "internal status hint must not leak into the response")

    # ---------------------------------------------------------------- filesystem errors
    def test_filesystem_errors_use_proper_statuses(self):
        tmp = self.harness.tmp
        existing = os.path.join(tmp, "existing.txt")
        with open(existing, "w", encoding="utf-8") as f:
            f.write("hello")
        other = os.path.join(tmp, "other.txt")
        with open(other, "w", encoding="utf-8") as f:
            f.write("other")

        conflict = self.harness.post("/api/fs/rename", {"path": existing, "name": "other.txt"})
        self.assertError(conflict, 409, "A file with that name already exists.")

        bad_mode = self.harness.post("/api/fs/permissions", {"path": existing, "mode": "1000"})
        self.assertError(bad_mode, 400, "Permission mode must be between 000 and 777")

        missing_mode = self.harness.post("/api/fs/permissions", {"path": os.path.join(tmp, "missing.txt")})
        self.assertError(missing_mode, 404)

        missing_archive = self.harness.post("/api/fs/archive/extract", {"path": os.path.join(tmp, "missing.zip")})
        self.assertError(missing_archive, 400, "Archive not found")

        missing_copy = self.harness.post("/api/fs/copy", {"paths": [os.path.join(tmp, "missing.txt")], "dest": tmp})
        self.assertError(missing_copy, 404)

        missing_restore = self.harness.post("/api/fs/restore", {"path": os.path.join(tmp, "missing.txt")})
        self.assertError(missing_restore, 404, "Item not found in the Trash")

        big = os.path.join(tmp, "big.txt")
        with open(big, "wb") as f:
            f.truncate(8 * 1024 * 1024 + 1)
        too_big = self.harness.get("/api/fs/read?path=" + urllib.parse.quote(big, safe=""))
        self.assertError(too_big, 413, "File too large")

        if shutil.which("gio") is None:
            trash = self.harness.post("/api/fs/trash", {"paths": [existing]})
            self.assertError(trash, 500, "Could not move the items to the Trash")

    def test_thumbnails_privacy_off_is_404_with_standard_shape(self):
        pic = os.path.join(self.harness.tmp, "pic.png")
        with open(pic, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
        previews = os.path.join(self.harness.tmp, ".cache", "lumina", "wallpreviews")
        try:
            off = self.harness.post("/api/settings", {"privacyThumbnails": False})
            self.assertEqual(off.status, 200, off.text[:300])
            thumb = self.harness.get("/api/fs/thumb?path=" + urllib.parse.quote(pic, safe=""))
            self.assertError(thumb, 404, "Thumbnails are turned off in Privacy settings")
            # Wallpaper previews are not generated either: the original is served.
            prev = self.harness.get("/api/wallpaper/preview?name=aurora.jpg")
            self.assertEqual(prev.status, 200, prev.text[:200])
            self.assertFalse(os.path.isdir(previews), "wallpaper preview cache was created while previews are off")
        finally:
            self.harness.reset_rate_limits()
            self.harness.post("/api/settings", {"privacyThumbnails": True})

    # ---------------------------------------------------------------- service unavailable
    def test_unavailable_components_are_503_with_standard_shape(self):
        snip = self.harness.post("/api/snip", {})
        self.assertError(snip, 503, "The desktop shell is not running.")
        window = self.harness.post("/api/window", {"xid": 1, "action": "activate"})
        self.assertError(window, 503, "The desktop shell is not running.")
        launch = self.harness.post("/api/launch", {"id": "files"})
        self.assertError(launch, 503, "The desktop shell is not running.")
        if not (shutil.which("lumina-install") or os.path.exists("/usr/bin/lumina-install")):
            installer = self.harness.post("/api/install/launch", {})
            self.assertError(installer, 503, "The installer is not available in this session")
        if shutil.which("nm-connection-editor") is None:
            editor = self.harness.post("/api/network/editor", {})
            self.assertError(editor, 503, "Network connection editor is not installed")
        if shutil.which("light-locker-command") is None and shutil.which("dm-tool") is None:
            lock = self.harness.post("/api/power", {"action": "lock"})
            self.assertError(lock, 503, "No trusted session locker is available")
        if shutil.which("bluetoothctl") is None and shutil.which("rfkill") is None:
            bt = self.harness.post("/api/bt", {"enabled": True})
            self.assertError(bt, 503, "BlueZ (bluetoothctl) and rfkill are not installed")
        terminals = ("xfce4-terminal", "x-terminal-emulator", "gnome-terminal", "mate-terminal",
                     "lxterminal", "xterm", "lumina-terminal")
        if not any(shutil.which(t) for t in terminals) and not os.path.exists("/usr/bin/lumina-terminal"):
            term = self.harness.post("/api/terminal", {"mode": "standard"})
            self.assertError(term, 503, "No terminal emulator found")
        if shutil.which("xinput") is None:
            accel = self.harness.post("/api/input/accel", {"value": 0})
            self.assertError(accel, 503, "xinput is not installed")
        if shutil.which("xclip") is None:
            pic = os.path.join(self.harness.tmp, "clip.png")
            with open(pic, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n")
            clip = self.harness.post("/api/clipboard/image", {"path": pic})
            self.assertError(clip, 503, "xclip is not installed")
        if shutil.which("onboard") is None:
            onboard = self.harness.post("/api/accessibility/onboard", {"enable": True})
            self.assertError(onboard, 400, "onboard is not installed")
        if shutil.which("xmag") is None:
            mag = self.harness.post("/api/accessibility/magnifier", {"enable": True})
            self.assertError(mag, 400, "xmag is not installed")
        if shutil.which("xkbset") is None:
            sticky = self.harness.post("/api/accessibility/sticky", {"enable": True})
            self.assertError(sticky, 400)

    # ---------------------------------------------------------------- backend failures
    def test_backend_command_failures_are_5xx_with_error_text(self):
        def check(resp, expected_status):
            if resp.status == 200:
                return  # the host actually performed the operation; nothing to assert
            self.assertError(resp, expected_status)

        check(self.harness.post("/api/service", {"action": "start", "name": "lumina-no-such-service"}), 500)
        check(self.harness.post("/api/timezone", {"zone": "Invalid/Zone"}), 500)
        check(self.harness.post("/api/hostname", {"name": "lumina-test-host"}), 500)
        check(self.harness.post("/api/users/add", {"name": "lumitest", "password": "longenough1"}), 500)
        check(self.harness.post("/api/printers/add", {"name": "lumitest", "uri": "ipp://127.0.0.1/x"}), 500)
        check(self.harness.post("/api/net", {"connect": "no-such-ssid", "password": "x"}), 400)
        if os.name == "nt":
            # os.getuid() does not exist on Windows; the route fails before PAM.
            check(self.harness.post("/api/password", {"old": "wrong-old", "new": "longenough1"}), 500)
        else:
            pw = self.harness.post("/api/password", {"old": "definitely-wrong-old", "new": "longenough1"})
            self.assertError(pw, 400, "Current password is wrong.")

    def test_ai_domain_errors_keep_ok_false_and_error(self):
        chat = self.harness.post("/api/ai/chat", {})
        self.assertIn(chat.status, (200, 400), chat.text[:300])
        self.assertErrorShape(chat)

    # ---------------------------------------------------------------- source guards
    def test_send_normalizes_http_errors(self):
        src = API_FILE.read_text(encoding="utf-8")
        m = re.search(r"def _send\(self.*?\n    def ", src, re.S)
        self.assertTrue(m, "_send not found")
        self.assertIn("error_payload(code, body)", m.group(0))

    def test_no_error_responses_sent_with_200(self):
        src = API_FILE.read_text(encoding="utf-8")
        self.assertNotIn('_send(200, {"ok": False', src)
        self.assertNotIn('_send(200, {"ok": rc == 0', src)
        self.assertNotIn('_send(200, {"ok": ok,', src)
        self.assertNotIn('"error": None', src)

    def test_ui_client_reads_error_and_ok_fields(self):
        js = JS_FILE.read_text(encoding="utf-8")
        # L.get / L.post parse the JSON body regardless of HTTP status, so
        # proper 4xx/5xx statuses do not break the UI's r.ok / r.error checks.
        self.assertIn("return ct.includes('json') ? r.json() : r.text();", js)
        self.assertIn("return r.json().catch(() => ({}));", js)
        self.assertIn("r.error", js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
