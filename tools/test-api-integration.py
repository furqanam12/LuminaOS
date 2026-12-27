#!/usr/bin/env python3
"""End-to-end integration tests for the LuminaOS local API.

Unlike the AST-extraction suites in tools/test-*.py, this file starts the real
HTTP server from src/lib/lumina/api.py on a free loopback port with a temporary
HOME and its own per-session token, then talks to it over HTTP the way the
shell UI and lumina-ctl do.

Run with pytest:   python -m pytest -q tools/test-api-integration.py
or standalone:     python tools/test-api-integration.py

Runs on Windows and Linux.  api.py imports the POSIX ``pwd`` module at module
level, so on Windows a minimal read-only shim is installed before the import;
no Linux-only syscalls are used by the tests themselves.
"""
import contextlib
import http.client
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src" / "lib" / "lumina"

try:
    import pytest
except ImportError:  # standalone mode keeps working without pytest installed
    pytest = None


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
        self.tmp = tempfile.mkdtemp(prefix="lumina-api-it-")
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
        spec = importlib.util.spec_from_file_location("lumina_api_under_test", str(LIB / "api.py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        self.api = module
        token_file = os.path.join(self.tmp, ".cache", "lumina", "api-token")
        if os.path.realpath(module.TOKEN_FILE) != os.path.realpath(token_file):
            raise AssertionError("API token file is not inside the temporary HOME: %s" % module.TOKEN_FILE)
        # A stale token from an earlier session must be rotated by serve().
        os.makedirs(os.path.dirname(token_file), exist_ok=True)
        with open(token_file, "w", encoding="utf-8") as f:
            f.write("stale-token-from-previous-session")
        self.server = module.serve(None, port=0)
        self.port = self.server.server_address[1]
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

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = dict(headers or {})
        data = None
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

    def reset_rate_limits(self):
        lock = getattr(self.api, "_rate_lock", None)
        state = getattr(self.api, "_rate_state", None)
        if lock is not None and state is not None:
            with lock:
                state.clear()

    def auth(self, extra=None):
        headers = {"X-Lumina-Token": self.token}
        if extra:
            headers.update(extra)
        return headers

    def forged_browser_headers(self):
        origin = "http://127.0.0.1:%d" % self.port
        return {
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Dest": "empty",
            "Referer": origin + "/ui/desktop.html",
            "Origin": origin,
        }


if pytest is not None:
    @pytest.fixture(scope="module")
    def api():
        harness = ApiHarness()
        harness.start()
        try:
            yield harness
        finally:
            harness.stop()

    @pytest.fixture(autouse=True)
    def _fresh_rate_limits(api):
        api.reset_rate_limits()
        yield


def test_health_is_open_and_reports_service(api):
    resp = api.request("GET", "/api/health")
    assert resp.status == 200, resp.text
    assert resp.json and resp.json.get("ok") is True
    assert resp.json.get("service") == "lumina-api"


def test_token_file_is_created_in_temp_home_and_rotated(api):
    token_file = os.path.join(api.tmp, ".cache", "lumina", "api-token")
    assert os.path.isfile(token_file)
    assert api.token != "stale-token-from-previous-session", "serve() must rotate a stale token"
    assert len(api.token) >= 32, "session token must carry at least 256 bits of entropy"
    assert api.api.api_token() == api.token
    if os.name == "posix":
        assert os.stat(token_file).st_mode & 0o777 == 0o600


def test_mutating_endpoint_without_token_is_refused(api):
    resp = api.request("POST", "/api/settings", {"theme": "light"})
    assert resp.status in (401, 403), "expected refusal, got %d: %s" % (resp.status, resp.text)
    assert resp.json and "error" in resp.json
    # The refused mutation must not have changed state.
    check = api.request("GET", "/api/settings", headers=api.auth())
    assert check.status == 200
    assert check.json.get("theme") == "dark", "refused POST still changed settings"

    wrong = api.request("POST", "/api/settings", {"theme": "light"},
                        headers={"X-Lumina-Token": "not-the-session-token"})
    assert wrong.status in (401, 403), "wrong token must be refused, got %d" % wrong.status
    check = api.request("GET", "/api/settings", headers=api.auth())
    assert check.json.get("theme") == "dark"

    # A query-string token is accepted for GET (EventSource) but never for POST.
    query = api.request("POST", "/api/settings?token=" + api.token, {"theme": "light"})
    assert query.status in (401, 403), "POST must require the X-Lumina-Token header, got %d" % query.status
    check = api.request("GET", "/api/settings", headers=api.auth())
    assert check.json.get("theme") == "dark"


def test_mutating_endpoint_with_token_succeeds(api):
    resp = api.request("POST", "/api/settings", {"theme": "light"}, headers=api.auth())
    assert resp.status == 200, resp.text
    assert resp.json and resp.json.get("theme") == "light"
    check = api.request("GET", "/api/settings", headers=api.auth())
    assert check.status == 200
    assert check.json.get("theme") == "light"
    settings_file = os.path.join(api.tmp, ".config", "lumina", "settings.json")
    with open(settings_file, encoding="utf-8") as f:
        assert json.load(f).get("theme") == "light"

    drafts = api.request("POST", "/api/drafts", {"action": "save", "id": "it-note", "text": "integration"},
                         headers=api.auth())
    assert drafts.status == 200, drafts.text
    listed = api.request("GET", "/api/drafts", headers=api.auth())
    assert listed.status == 200
    assert any(item.get("id") == "it-note" for item in listed.json.get("items", []))

    # Restore the default so later tests start from a clean state.
    reset = api.request("POST", "/api/settings", {"theme": "dark"}, headers=api.auth())
    assert reset.status == 200 and reset.json.get("theme") == "dark"


def test_data_get_requires_token(api):
    for path in ("/api/settings", "/api/fs/list", "/api/drafts"):
        resp = api.request("GET", path)
        assert resp.status == 401, "%s without token returned %d" % (path, resp.status)
    ok = api.request("GET", "/api/settings", headers=api.auth())
    assert ok.status == 200


def test_unknown_mutating_route_is_default_denied(api):
    anon = api.request("POST", "/api/definitely-not-a-route", {})
    assert anon.status in (401, 403), "unknown POST without token must be refused before routing, got %d" % anon.status
    authed = api.request("POST", "/api/definitely-not-a-route", {}, headers=api.auth())
    assert authed.status == 404


def test_auth_token_endpoint_does_not_leak_to_forged_headers(api):
    """A local process that forges browser same-origin headers must not get the token.

    The endpoint may be removed (404/403) or refuse the request (401); if it
    still answers 200, the session token must not appear in the response.
    """
    attempts = [
        api.forged_browser_headers(),
        {"Sec-Fetch-Site": "same-origin"},
        {"Referer": "http://127.0.0.1:%d/" % api.port},
    ]
    for headers in attempts:
        resp = api.request("GET", "/api/auth/token", headers=headers)
        if resp.status in (401, 403, 404):
            continue
        assert api.token not in resp.text, (
            "GET /api/auth/token leaked the session token to forged headers %r: %s" % (headers, resp.text[:200]))
        for value in resp.headers.values():
            assert api.token not in value, "session token leaked in response headers"


def test_cross_site_and_rebinding_requests_are_rejected(api):
    foreign_origin = api.request("GET", "/api/health", headers={"Origin": "http://evil.example"})
    assert foreign_origin.status == 403
    rebinding = api.request("GET", "/api/health", headers={"Host": "evil.example:%d" % api.port})
    assert rebinding.status == 403
    cross_site = api.request("GET", "/api/health", headers={"Sec-Fetch-Site": "cross-site"})
    assert cross_site.status == 403
    form_post = api.request("POST", "/api/settings", None,
                            headers={"X-Lumina-Token": api.token, "Content-Type": "text/plain"})
    assert form_post.status == 403, "non-JSON POST must be rejected as a cross-site form"


def test_audit_log_never_contains_the_token(api):
    api.request("GET", "/api/settings?token=" + api.token)
    api.request("POST", "/api/settings", {"theme": "dark"}, headers=api.auth())
    api.request("POST", "/api/settings", {"theme": "light"})
    flush = getattr(api.api, "_audit_flush", None)
    if callable(flush):
        flush()
    else:
        time.sleep(2.5)
    audit_file = os.path.join(api.tmp, ".cache", "lumina", "audit.log")
    assert os.path.isfile(audit_file), "audit log was not written"
    with open(audit_file, encoding="utf-8") as f:
        log = f.read()
    assert api.token not in log, "session token was written to the audit log"
    assert "token=" not in log, "query string was written to the audit log"
    assert "/api/settings" in log


def test_lens_controls_are_wired_end_to_end(api):
    home = api.tmp
    docs = os.path.join(home, "Documents")
    private = os.path.join(docs, "Private")
    os.makedirs(private, exist_ok=True)
    with open(os.path.join(docs, "report-final.txt"), "w", encoding="utf-8") as f:
        f.write("quarterly report\n")
    with open(os.path.join(docs, "notes.txt"), "w", encoding="utf-8") as f:
        f.write("buy saffron and cardamom\n")
    with open(os.path.join(private, "diary.txt"), "w", encoding="utf-8") as f:
        f.write("saffron secret\n")
    cache = os.path.join(home, ".cache", "lumina")
    history = os.path.join(cache, "lens-history.json")
    defaults = ["~/.cache", "~/.local/share/Trash", ".git", "node_modules", "__pycache__"]

    status = api.request("GET", "/api/lens/status", headers=api.auth())
    assert status.status == 200, status.text
    assert status.json["historyCount"] == 0
    assert "onlineSearch" not in status.json and "privacyNote" not in status.json

    # Search history: off by default, saved only when switched on.
    api.request("GET", "/api/lens/search?q=report", headers=api.auth())
    assert not os.path.exists(history)
    assert api.request("POST", "/api/settings", {"lensHistory": True}, headers=api.auth()).status == 200
    found = api.request("GET", "/api/lens/search?q=report", headers=api.auth())
    assert any(r["kind"] == "file" and r["title"] == "report-final.txt" for r in found.json["results"])
    with open(history, encoding="utf-8") as f:
        assert json.load(f) == ["report"]
    assert found.json["privacy"]["historyCount"] == 1
    api.request("POST", "/api/settings", {"lensHistory": False}, headers=api.auth())
    api.request("GET", "/api/lens/search?q=notes", headers=api.auth())
    with open(history, encoding="utf-8") as f:
        assert json.load(f) == ["report"]

    # Content indexing: off by default, finds text when switched on.
    off = api.request("GET", "/api/lens/search?q=saffron", headers=api.auth())
    assert not any(r["kind"] == "content" for r in off.json["results"])
    api.request("POST", "/api/settings", {"lensContentIndexing": True}, headers=api.auth())
    on = api.request("GET", "/api/lens/search?q=saffron", headers=api.auth())
    hits = [r for r in on.json["results"] if r["kind"] == "content"]
    assert sorted(r["title"] for r in hits) == ["diary.txt", "notes.txt"], hits
    assert on.json["indexedFiles"] >= 2

    # Excluded directories: adding a folder hides its files and content.
    api.request("POST", "/api/settings", {"lensExcludedDirs": defaults + ["~/Documents/Private"]}, headers=api.auth())
    excl = api.request("GET", "/api/lens/search?q=saffron", headers=api.auth())
    assert [r["title"] for r in excl.json["results"] if r["kind"] == "content"] == ["notes.txt"]

    # Filename search switch changes results.
    api.request("POST", "/api/settings", {"lensFileSearch": False}, headers=api.auth())
    nofiles = api.request("GET", "/api/lens/search?q=report", headers=api.auth())
    assert not any(r["kind"] == "file" for r in nofiles.json["results"])
    api.request("POST", "/api/settings", {"lensFileSearch": True}, headers=api.auth())
    files = api.request("GET", "/api/lens/search?q=report", headers=api.auth())
    assert any(r["kind"] == "file" for r in files.json["results"])

    # Clear history empties the store.
    cleared = api.request("POST", "/api/lens/clear-history", {}, headers=api.auth())
    assert cleared.status == 200 and cleared.json["removed"] is True
    assert not os.path.exists(history)
    assert api.request("GET", "/api/lens/status", headers=api.auth()).json["historyCount"] == 0

    # Invalid values are rejected instead of saved.
    bad = api.request("POST", "/api/settings", {"lensExcludedDirs": "not-a-list"}, headers=api.auth())
    assert bad.status == 400
    bad2 = api.request("POST", "/api/settings", {"lensHistory": "yes"}, headers=api.auth())
    assert bad2.status == 400

    # Restore defaults for later tests.
    api.request("POST", "/api/settings", {"lensContentIndexing": False, "lensFileSearch": True,
                                          "lensExcludedDirs": defaults}, headers=api.auth())
def test_spaces_activate_applies_desktop_and_restores_previous(api):
    state = api.request("GET", "/api/spaces", headers=api.auth())
    assert state.status == 200, state.text
    assert state.json["active"] == "personal"
    assert len(state.json["spaces"]) == 7
    assert all(s["builtin"] for s in state.json["spaces"])
    assert state.json["previous"] is None

    act = api.request("POST", "/api/spaces/activate", {"id": "study"}, headers=api.auth())
    assert act.status == 200, act.text
    assert act.json["ok"] is True
    s = act.json["settings"]
    assert s["wallpaper"] == "dunes.jpg"
    assert s["focus"] is True
    assert s["pinned"] == ["lumina-notepad.desktop", "lumina-calculator.desktop", "org.gnome.Evince.desktop"]
    assert s["performancePreset"] == "balanced"
    saved = api.request("GET", "/api/settings", headers=api.auth()).json
    assert saved["wallpaper"] == "dunes.jpg" and saved["focus"] is True

    state = api.request("GET", "/api/spaces", headers=api.auth()).json
    assert state["active"] == "study"
    assert state["previous"]["active"] == "personal"
    assert state["previous"]["settings"]["wallpaper"] == "aurora.jpg"

    # Presentation switches to the low-power preset: transparency, dock magnification and shadows off.
    pres = api.request("POST", "/api/spaces/activate", {"id": "presentation"}, headers=api.auth())
    assert pres.status == 200, pres.text
    s = pres.json["settings"]
    assert s["performancePreset"] == "low-power"
    assert s["transparency"] is False and s["dockMagnify"] is False and s["perfShadows"] is False
    assert s["powerMotionCap"] == "subtle"
    assert s["wallpaper"] == "loch-reflection.jpg"

    # Restore brings back the Study desktop and the Study Space.
    rest = api.request("POST", "/api/spaces/restore", {}, headers=api.auth())
    assert rest.status == 200, rest.text
    s = rest.json["settings"]
    assert s["wallpaper"] == "dunes.jpg" and s["focus"] is True
    assert s["performancePreset"] == "balanced" and s["transparency"] is True
    state = api.request("GET", "/api/spaces", headers=api.auth()).json
    assert state["active"] == "study" and state["previous"] is None
    again = api.request("POST", "/api/spaces/restore", {}, headers=api.auth())
    assert again.status == 400

    # Save current stores the custom performance profile and activating restores it.
    prof = {"wallpaper": "kirkjufell.jpg", "pinned": ["lumina-terminal.desktop", "lumina-taskmgr.desktop"],
            "focus": False, "performancePreset": "custom", "transparency": False,
            "dockMagnify": True, "perfShadows": False, "powerMotionCap": "subtle"}
    sv = api.request("POST", "/api/spaces/save", {"id": "development", "profile": prof}, headers=api.auth())
    assert sv.status == 200, sv.text
    dev = api.request("POST", "/api/spaces/activate", {"id": "development"}, headers=api.auth())
    assert dev.status == 200, dev.text
    s = dev.json["settings"]
    for key, value in prof.items():
        assert s[key] == value, (key, s[key], value)

    # A wallpaper that does not exist is refused at save time and leaves the Space unchanged.
    bad = api.request("POST", "/api/spaces/save", {"id": "development", "profile": {"wallpaper": "breeze.jpg"}},
                      headers=api.auth())
    assert bad.status == 400 and "picture" in bad.json["error"].lower()
    dev_space = [x for x in api.request("GET", "/api/spaces", headers=api.auth()).json["spaces"]
                 if x["id"] == "development"][0]
    assert dev_space["wallpaper"] == "kirkjufell.jpg"

    # Create starts from the current desktop; delete removes only custom Spaces.
    cr = api.request("POST", "/api/spaces/create", {"name": "Music Lab"}, headers=api.auth())
    assert cr.status == 200, cr.text
    assert cr.json["space"] == "music-lab"
    state = api.request("GET", "/api/spaces", headers=api.auth()).json
    music = [x for x in state["spaces"] if x["id"] == "music-lab"][0]
    assert music["builtin"] is False
    assert music["wallpaper"] == "kirkjufell.jpg"
    assert music["pinned"] == prof["pinned"]
    assert api.request("POST", "/api/spaces/delete", {"id": "music-lab"}, headers=api.auth()).status == 200
    assert api.request("POST", "/api/spaces/delete", {"id": "personal"}, headers=api.auth()).status == 400

    # Leave the default desktop active for the remaining tests.
    back = api.request("POST", "/api/spaces/activate", {"id": "personal"}, headers=api.auth())
    assert back.status == 200, back.text


def _run_standalone():
    harness = ApiHarness()
    harness.start()
    failures = []
    ran = 0
    try:
        tests = [(name, fn) for name, fn in sorted(globals().items())
                 if name.startswith("test_") and callable(fn)]
        for name, fn in tests:
            ran += 1
            harness.reset_rate_limits()
            try:
                fn(harness)
                print("ok   %s" % name)
            except Exception:
                failures.append(name)
                print("FAIL %s" % name)
                traceback.print_exc()
    finally:
        harness.stop()
    print("Ran %d tests" % ran)
    if failures:
        print("FAILED (%d): %s" % (len(failures), ", ".join(failures)))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    if pytest is not None:
        sys.exit(pytest.main([os.path.abspath(__file__), "-q"]))
    sys.exit(_run_standalone())
