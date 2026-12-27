#!/usr/bin/env python3
"""Regression tests for the build/infra helper scripts (LUMI-92).

Covers the bug classes fixed across the build/infra tail: swallowed
exceptions, unbounded threads, missing timeouts, non-atomic writes, path
traversal, hardcoded browser paths and URL-validation bypasses.
"""
import hashlib
import http.client
import importlib.util
import io
import json
import os
import pathlib
import platform
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None


def load_tool(name):
    path = TOOLS / name
    mod_name = "lumi_tool_" + name.replace("-", "_").replace(".", "_")
    spec = importlib.util.spec_from_file_location(mod_name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class HarnessServer:
    def __init__(self, mod, max_threads=None):
        cls = mod.BoundedThreadingHTTPServer
        if max_threads is not None:
            cls = type("TestHarnessServer", (cls,), {"max_threads": max_threads})
        self.srv = cls(("127.0.0.1", 0), mod.H)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def url(self, path):
        return "http://127.0.0.1:%d%s" % (self.port, path)

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=5)


class UiHarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_tool("ui-harness.py")
        cls.orig_ui = cls.mod.UI
        cls.orig_settings = dict(cls.mod.SETTINGS)
        cls.orig_ctl = dict(cls.mod.CTL)

    def tearDown(self):
        self.mod.UI = self.orig_ui
        self.mod.SETTINGS.clear()
        self.mod.SETTINGS.update(self.orig_settings)
        self.mod.CTL.clear()
        self.mod.CTL.update(self.orig_ctl)

    def test_resolve_static_blocks_prefix_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui = os.path.join(tmp, "ui")
            evil = os.path.join(tmp, "ui-evil")
            os.makedirs(ui)
            os.makedirs(evil)
            with open(os.path.join(ui, "desktop.html"), "w", encoding="utf-8") as f:
                f.write("<html></html>")
            with open(os.path.join(evil, "secret.txt"), "w", encoding="utf-8") as f:
                f.write("secret")
            self.mod.UI = ui
            self.assertEqual(self.mod.resolve_static("/desktop.html"),
                             os.path.realpath(os.path.join(ui, "desktop.html")))
            self.assertEqual(self.mod.resolve_static("/"),
                             os.path.realpath(os.path.join(ui, "desktop.html")))
            self.assertIsNone(self.mod.resolve_static("/../ui-evil/secret.txt"))
            self.assertIsNone(self.mod.resolve_static("/..%2fui-evil/secret.txt"))
            self.assertIsNone(self.mod.resolve_static("/missing.html"))

    def test_bounded_threads_rejects_overflow_and_releases_slots(self):
        srv = HarnessServer(self.mod, max_threads=1)
        try:
            results = {}

            def slow():
                try:
                    with OPENER.open(srv.url("/_delay?ms=700"), timeout=5) as r:
                        results["slow"] = r.status
                except Exception as e:  # pragma: no cover - diagnostic
                    results["slow"] = repr(e)

            t = threading.Thread(target=slow)
            t.start()
            time.sleep(0.25)
            try:
                with OPENER.open(srv.url("/_delay?ms=10"), timeout=5) as r:
                    second = r.status
            except urllib.error.HTTPError as e:
                second = e.code
                e.close()
            t.join(timeout=5)
            self.assertEqual(results.get("slow"), 200)
            self.assertEqual(second, 503)
            # The handler thread releases its slot just after the response is
            # sent; allow a short grace period on slow/loaded hosts.
            deadline = time.time() + 3
            status = None
            while time.time() < deadline:
                try:
                    with OPENER.open(srv.url("/api/settings"), timeout=5) as r:
                        status = r.status
                    break
                except urllib.error.HTTPError as e:
                    status = e.code
                    e.close()
                    time.sleep(0.05)
            self.assertEqual(status, 200)
        finally:
            srv.close()

    def test_post_body_limit_and_malformed_requests(self):
        srv = HarnessServer(self.mod)
        try:
            conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
            conn.putrequest("POST", "/api/settings")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(self.mod.MAX_BODY + 1))
            conn.endheaders()
            resp = conn.getresponse()
            self.assertEqual(resp.status, 413)
            resp.read()
            conn.close()

            for path in ("/_ctl?events=not-json", "/_ctl?events=%7B%7D", "/_delay?ms=abc"):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    OPENER.open(srv.url(path), timeout=5).read()
                self.assertEqual(ctx.exception.code, 400, path)
                ctx.exception.close()

            req = urllib.request.Request(srv.url("/api/settings"), data=b"[]",
                                         headers={"Content-Type": "application/json"}, method="POST")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                OPENER.open(req, timeout=5).read()
            self.assertEqual(ctx.exception.code, 400)
            ctx.exception.close()

            req = urllib.request.Request(srv.url("/api/settings"), data=b'{"dockSize":50}',
                                         headers={"Content-Type": "application/json"}, method="POST")
            with OPENER.open(req, timeout=5) as r:
                self.assertEqual(r.status, 200)
            with OPENER.open(srv.url("/api/settings"), timeout=5) as r:
                self.assertEqual(json.load(r)["dockSize"], 50)
            OPENER.open(srv.url("/_ctl?theme=light"), timeout=5).read()
            with OPENER.open(srv.url("/api/settings"), timeout=5) as r:
                self.assertEqual(json.load(r)["theme"], "light")
        finally:
            srv.close()

    def test_ctl_open_escapes_script_close(self):
        srv = HarnessServer(self.mod)
        try:
            payload = "</script><script>alert(1)</script>"
            OPENER.open(srv.url("/_ctl?" + urllib.parse.urlencode({"open": payload})), timeout=5).read()
            with OPENER.open(srv.url("/ui/overlay.html"), timeout=5) as r:
                body = r.read()
            self.assertNotIn(b"</script><script>alert(1)", body)
            self.assertIn(b"<\\/script>", body)
        finally:
            srv.close()


class UiAuditShotTests(unittest.TestCase):
    def test_find_chrome_env_override(self):
        audit = load_tool("ui-audit.py")
        shot = load_tool("ui-shot.py")
        with tempfile.TemporaryDirectory() as tmp:
            fake = os.path.join(tmp, "chrome")
            with open(fake, "wb") as f:
                f.write(b"")
            for var, mod in (("UI_AUDIT_CHROME", audit), ("UI_SHOT_CHROME", shot)):
                old = os.environ.get(var)
                os.environ[var] = fake
                try:
                    self.assertEqual(mod.find_chrome(), fake)
                finally:
                    if old is None:
                        os.environ.pop(var, None)
                    else:
                        os.environ[var] = old

    def test_arm_uses_timeout(self):
        silent = socket.socket()
        silent.bind(("127.0.0.1", 0))
        silent.listen(1)
        port = silent.getsockname()[1]
        conns = []

        def accept():
            try:
                c, _ = silent.accept()
                conns.append(c)
            except OSError:
                pass

        threading.Thread(target=accept, daemon=True).start()
        try:
            for name, call in (("ui-shot.py", lambda m: m.arm("start")),
                               ("ui-audit.py", lambda m: m.arm("open('start')"))):
                mod = load_tool(name)
                old_port, old_timeout = mod.PORT, mod.HTTP_TIMEOUT
                mod.PORT, mod.HTTP_TIMEOUT = port, 0.3
                try:
                    start = time.time()
                    with self.assertRaises(Exception):
                        call(mod)
                    self.assertLess(time.time() - start, 3.0, name)
                finally:
                    mod.PORT, mod.HTTP_TIMEOUT = old_port, old_timeout
        finally:
            silent.close()
            for c in conns:
                c.close()

    def test_ui_shot_rejects_path_traversal_name(self):
        shot = load_tool("ui-shot.py")
        for bad in ("../evil", "a/b", "a\\b", "..", ".", ""):
            with self.assertRaises(ValueError, msg=bad):
                shot.shot("overlay.html", bad)

    def test_ui_audit_handles_missing_chrome_and_timeout(self):
        audit = load_tool("ui-audit.py")
        with tempfile.TemporaryDirectory() as tmp:
            old_chrome, old_arm, old_run = audit.CHROME, audit.arm, audit.subprocess.run
            old_out, old_profile = audit.OUT, audit.PROFILE
            audit.OUT = os.path.join(tmp, "shots")
            audit.PROFILE = os.path.join(audit.OUT, "audit-profile")
            try:
                audit.CHROME = None
                res = audit.audit(audit.CASES[0])
                self.assertIn("not found", res["ERROR"])

                audit.CHROME = "chrome"
                audit.arm = lambda *a, **k: None

                def boom(*a, **k):
                    raise subprocess.TimeoutExpired(a[0] if a else "chrome", 120)

                audit.subprocess.run = boom
                res = audit.audit(audit.CASES[0])
                self.assertIn("timed out", res["ERROR"])
            finally:
                audit.CHROME, audit.arm, audit.subprocess.run = old_chrome, old_arm, old_run
                audit.OUT, audit.PROFILE = old_out, old_profile


@unittest.skipIf(Image is None, "Pillow is not installed")
class BrandRenderTests(unittest.TestCase):
    def test_save_is_atomic_and_handles_bare_filename(self):
        mod = load_tool("brand-render.py")
        img = Image.new("RGB", (4, 4), (1, 2, 3))
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "sub", "x.png")
            mod.save(img, target)
            self.assertTrue(os.path.isfile(target))
            self.assertEqual(os.listdir(os.path.dirname(target)), ["x.png"])
            old = os.getcwd()
            os.chdir(tmp)
            try:
                mod.save(img, "bare.png")
            finally:
                os.chdir(old)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "bare.png")))

            sentinel = b"previous"
            with open(target, "wb") as f:
                f.write(sentinel)

            class Bad:
                def save(self, *a, **k):
                    raise RuntimeError("boom")

            with self.assertRaises(RuntimeError):
                mod.save(Bad(), target)
            with open(target, "rb") as f:
                self.assertEqual(f.read(), sentinel)
            self.assertEqual(sorted(os.listdir(os.path.dirname(target))), ["x.png"])

    def test_load_logo_closes_handle(self):
        mod = load_tool("brand-render.py")
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "logo.png")
            Image.new("RGBA", (8, 8), (255, 0, 0, 255)).save(p)
            out = mod.load_logo(p, 4)
            self.assertEqual(out.size, (4, 4))
            os.remove(p)

    def test_font_missing_gives_clear_error(self):
        mod = load_tool("brand-render.py")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as ctx:
                mod.font(tmp, "regular", 12)
            self.assertIn("cannot load font", str(ctx.exception))


class GenIconsTests(unittest.TestCase):
    def test_gen_icons_atomic_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run([sys.executable, str(TOOLS / "gen-icons.py"), tmp],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            files = sorted(os.listdir(tmp))
            self.assertTrue(files and all(f.endswith(".svg") for f in files), files)
            checked = sorted(p.name for p in (ROOT / "src/ui/img/apps").glob("*.svg"))
            self.assertEqual(files, checked)


class AddXkbTests(unittest.TestCase):
    FIXTURE = (
        "<xkbConfigRegistry><layoutList>\n"
        "    <layout>\n      <configItem>\n        <name>pk</name>\n"
        "        <description>Urdu (Pakistan)</description>\n      </configItem>\n"
        "      <variantList/>\n    </layout>\n"
        "    <layout>\n      <configItem>\n        <name>us</name>\n"
        "        <description>English (US)</description>\n      </configItem>\n"
        "      <variantList/>\n    </layout>\n"
        "</layoutList></xkbConfigRegistry>\n"
    )

    def test_atomic_backup_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = os.path.join(tmp, "evdev.xml")
            with open(fixture, "w", encoding="utf-8", newline="\n") as f:
                f.write(self.FIXTURE)
            if os.name == "posix":
                os.chmod(fixture, 0o640)
            res = subprocess.run([sys.executable, str(TOOLS / "add-xkb-ur.py"), fixture],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("added", res.stdout)
            self.assertEqual(sorted(os.listdir(tmp)), ["evdev.xml", "evdev.xml.bak-lumina"])
            with open(fixture + ".bak-lumina", encoding="utf-8") as f:
                self.assertEqual(f.read(), self.FIXTURE)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(os.stat(fixture).st_mode), 0o640)

            bad = os.path.join(tmp, "bad.xml")
            bad_text = ("<xkbConfigRegistry><layoutList><layout><configItem>"
                        "<name>pk</name></configItem></layout><broken>")
            with open(bad, "w", encoding="utf-8") as f:
                f.write(bad_text)
            res2 = subprocess.run([sys.executable, str(TOOLS / "add-xkb-ur.py"), bad],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(res2.returncode, 1)
            self.assertIn("invalid", res2.stdout)
            with open(bad, encoding="utf-8") as f:
                self.assertEqual(f.read(), bad_text)
            self.assertFalse(os.path.exists(bad + ".bak-lumina"))
            self.assertFalse(os.path.exists(bad + ".tmp-lumina"))


class CalamaresTests(unittest.TestCase):
    def run_script(self, script, path):
        return subprocess.run([sys.executable, str(TOOLS / script), path],
                              capture_output=True, text=True, timeout=30)

    def test_add_cleanup_main_atomic_and_idempotent(self):
        fixture = read("tools/fixtures/calamares-settings-debian-13.0.13.conf")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.conf")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(fixture)
            if os.name == "posix":
                os.chmod(path, 0o640)
            res = self.run_script("calamares-add-cleanup.py", path)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("added lumina-cleanup", res.stdout)
            self.assertEqual(os.listdir(tmp), ["settings.conf"])
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("shellprocess@lumina-cleanup", text)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o640)
            res2 = self.run_script("calamares-add-cleanup.py", path)
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertIn("already present", res2.stdout)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), text)
            missing = self.run_script("calamares-add-cleanup.py", os.path.join(tmp, "missing.conf"))
            self.assertEqual(missing.returncode, 1)
            self.assertIn("not readable", missing.stderr)

    def test_no_media_sources_main_atomic_and_idempotent(self):
        fixture = read("tools/fixtures/calamares-settings-debian-13.0.13.conf")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.conf")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(fixture)
            res = self.run_script("calamares-no-media-sources.py", path)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("removed media-source steps", res.stdout)
            self.assertEqual(os.listdir(tmp), ["settings.conf"])
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for step in ("sources-media", "sources-media-unmount", "sources-final"):
                self.assertNotIn("  - " + step + "\n", text)
            res2 = self.run_script("calamares-no-media-sources.py", path)
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertIn("no media-source steps", res2.stdout)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), text)


@unittest.skipIf(Image is None, "Pillow is not installed")
class MkLockBackdropTests(unittest.TestCase):
    def test_render_atomic(self):
        mod = load_tool("mk-lock-backdrop.py")
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src.jpg")
            Image.new("RGB", (64, 36), (10, 20, 30)).save(src, "JPEG")
            out = os.path.join(tmp, "out", "lock.jpg")
            mod.render(src, out)
            self.assertTrue(os.path.isfile(out))
            with open(out, "rb") as f:
                self.assertEqual(f.read(2), b"\xff\xd8")
            self.assertEqual(os.listdir(os.path.dirname(out)), ["lock.jpg"])


class GenSamplesTests(unittest.TestCase):
    def test_write_deterministic_zip_atomic(self):
        mod = load_tool("gen-samples.py")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("b.txt", "two")
            z.writestr("a.txt", "one")
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "sample.docx"
            mod._write_deterministic_zip(buf.getvalue(), out)
            self.assertTrue(out.is_file())
            self.assertEqual(os.listdir(tmp), ["sample.docx"])
            with zipfile.ZipFile(out) as z:
                self.assertEqual(z.namelist(), ["a.txt", "b.txt"])
                self.assertEqual(z.getinfo("a.txt").date_time, (2026, 1, 1, 0, 0, 0))
            sentinel = b"keep"
            out.write_bytes(sentinel)
            with self.assertRaises(zipfile.BadZipFile):
                mod._write_deterministic_zip(b"not a zip", out)
            self.assertEqual(out.read_bytes(), sentinel)
            self.assertEqual(os.listdir(tmp), ["sample.docx"])

    def test_make_pdf_docx_mp4_atomic(self):
        mod = load_tool("gen-samples.py")
        for name in ("reportlab", "docx", "cv2", "numpy"):
            try:
                __import__(name)
            except ImportError:
                self.skipTest("%s is not installed" % name)
        with tempfile.TemporaryDirectory() as tmp:
            pdf = pathlib.Path(tmp) / "a.pdf"
            mod.make_pdf(pdf)
            self.assertEqual(pdf.read_bytes()[:5], b"%PDF-")
            docx = pathlib.Path(tmp) / "a.docx"
            mod.make_docx(docx)
            self.assertTrue(zipfile.is_zipfile(docx))
            mp4 = pathlib.Path(tmp) / "a.mp4"
            mod.make_mp4(mp4)
            self.assertIn(b"ftyp", mp4.read_bytes()[:64])
            self.assertEqual(sorted(os.listdir(tmp)), ["a.docx", "a.mp4", "a.pdf"])


@unittest.skipIf(Image is None, "Pillow is not installed")
class GenXfwmTests(unittest.TestCase):
    def test_generate_themes_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run([sys.executable, str(TOOLS / "gen-xfwm.py"), tmp],
                                 capture_output=True, text=True, timeout=180)
            self.assertEqual(res.returncode, 0, res.stderr)
            for theme in ("Lumina-Dark", "Lumina-Light"):
                d = os.path.join(tmp, theme, "xfwm4")
                self.assertTrue(os.path.isfile(os.path.join(d, "themerc")))
                self.assertTrue(os.path.isfile(os.path.join(d, "close-active.png")))
                self.assertTrue(os.path.isfile(os.path.join(d, "title-1-active.png")))
            leftovers = []
            for base, _dirs, files in os.walk(tmp):
                leftovers += [f for f in files if f.startswith(".xfwm-")]
            self.assertEqual(leftovers, [])
            with open(os.path.join(tmp, "Lumina-Dark", "xfwm4", "themerc"), encoding="utf-8") as f:
                self.assertIn("active_text_color=#ebebf0", f.read())


class HwCertTests(unittest.TestCase):
    def test_validate_errors_and_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            with open(bad, "w", encoding="utf-8") as f:
                f.write("{not json")
            res = subprocess.run([sys.executable, str(TOOLS / "hw-cert.py"), "validate", bad],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 2)
            self.assertIn("ERROR reading JSON", res.stderr)
            missing = os.path.join(tmp, "missing.json")
            res = subprocess.run([sys.executable, str(TOOLS / "hw-cert.py"), "validate", missing],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 2)
            self.assertIn("ERROR reading JSON", res.stderr)
            rec = os.path.join(tmp, "rec.json")
            with open(rec, "w", encoding="utf-8") as f:
                f.write("{}")
            res = subprocess.run([sys.executable, str(TOOLS / "hw-cert.py"), "validate", rec],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 1)
            self.assertFalse(json.loads(res.stdout)["ok"])
            fields = ("manufacturer", "model", "processor", "ram", "graphics", "storage",
                      "wireless", "bluetooth", "display", "firmware", "luminaVersion", "kernel",
                      "graphicsDriver", "installationResult", "suspendResult", "batteryResult",
                      "knownIssues", "testDate")
            valid = {k: "x" for k in fields}
            valid["certificationLevel"] = "Compatible"
            rec2 = os.path.join(tmp, "valid.json")
            with open(rec2, "w", encoding="utf-8") as f:
                json.dump(valid, f)
            res = subprocess.run([sys.executable, str(TOOLS / "hw-cert.py"), "validate", rec2],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(json.loads(res.stdout)["ok"])
            res = subprocess.run([sys.executable, str(TOOLS / "hw-cert.py")],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 2)


class ValidateGuestTests(unittest.TestCase):
    def test_base_url_validation(self):
        for bad in ("http://evil.example:7700", "http://127.0.0.1:7700@evil.example",
                    "https://127.0.0.1:7700", "http://127.0.0.1", "http://localhost:7700/path"):
            res = subprocess.run([sys.executable, str(TOOLS / "validate-guest.py"), "--base", bad],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 2, bad + ": " + res.stdout + res.stderr)
            self.assertIn("loopback", res.stderr)
        res = subprocess.run([sys.executable, str(TOOLS / "validate-guest.py"),
                              "--base", "http://127.0.0.1:1"],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertIn("Local API unavailable", data["error"])

    def test_api_sends_token_and_times_out(self):
        mod = load_tool("validate-guest.py")
        received = {}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                received["token"] = self.headers.get("X-Lumina-Token")
                body = b'{"ok": true}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as tmp:
            cache = os.path.join(tmp, ".cache", "lumina")
            os.makedirs(cache)
            with open(os.path.join(cache, "api-token"), "w", encoding="utf-8") as f:
                f.write("secret-token\n")
            old_base, old_expand = mod.BASE, os.path.expanduser
            mod.BASE = "http://127.0.0.1:%d" % srv.server_address[1]
            os.path.expanduser = lambda p: tmp
            try:
                self.assertEqual(mod.api("/api/settings"), {"ok": True})
                self.assertEqual(received.get("token"), "secret-token")
            finally:
                mod.BASE, os.path.expanduser = old_base, old_expand
                srv.shutdown()
                srv.server_close()

        silent = socket.socket()
        silent.bind(("127.0.0.1", 0))
        silent.listen(1)
        port = silent.getsockname()[1]
        conns = []

        def accept():
            try:
                c, _ = silent.accept()
                conns.append(c)
            except OSError:
                pass

        threading.Thread(target=accept, daemon=True).start()
        old_base, old_timeout = mod.BASE, mod.API_TIMEOUT
        mod.BASE = "http://127.0.0.1:%d" % port
        mod.API_TIMEOUT = 0.3
        try:
            start = time.time()
            with self.assertRaises(Exception):
                mod.api("/api/settings")
            self.assertLess(time.time() - start, 3.0)
        finally:
            mod.BASE, mod.API_TIMEOUT = old_base, old_timeout
            silent.close()
            for c in conns:
                c.close()


class VerifyInstalledSystemTests(unittest.TestCase):
    def test_usage_and_json(self):
        missing = os.path.join(tempfile.gettempdir(), "lumi92-does-not-exist")
        res = subprocess.run([sys.executable, str(TOOLS / "verify-installed-system.py"), "--root", missing],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 2)
        self.assertIn("Root directory not found", res.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run([sys.executable, str(TOOLS / "verify-installed-system.py"),
                                  "--root", tmp, "--json"],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(json.loads(res.stdout)["ok"])
            os.makedirs(os.path.join(tmp, "etc", "live"))
            res = subprocess.run([sys.executable, str(TOOLS / "verify-installed-system.py"), "--root", tmp],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 1)
            self.assertIn("FAILED", res.stdout)


class BuildManifestTests(unittest.TestCase):
    def test_sbom_and_iso_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            sbom = os.path.join(tmp, "nested", "sbom.json")
            res = subprocess.run([sys.executable, str(TOOLS / "build-manifest.py"), "sbom", sbom],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            with open(sbom, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["format"], "lumina-sbom")
            self.assertEqual(data["packageCount"], len(data["packages"]))
            self.assertEqual(os.listdir(os.path.dirname(sbom)), ["sbom.json"])

            iso = os.path.join(tmp, "fake.iso")
            payload = b"lumina-iso-bytes"
            with open(iso, "wb") as f:
                f.write(payload)
            out = os.path.join(tmp, "out", "manifest.json")
            res = subprocess.run([sys.executable, str(TOOLS / "build-manifest.py"), "iso", iso, out,
                                  "--sbom", sbom, "--repo", tmp],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            with open(out, encoding="utf-8") as f:
                man = json.load(f)
            self.assertEqual(man["iso"]["size"], len(payload))
            self.assertEqual(man["iso"]["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertIsNone(man["gitRevision"])
            self.assertEqual(man["sbom"]["packageCount"], data["packageCount"])
            self.assertEqual(os.listdir(os.path.dirname(out)), ["manifest.json"])

            bad_sbom = os.path.join(tmp, "bad.json")
            with open(bad_sbom, "w", encoding="utf-8") as f:
                f.write("{oops")
            out2 = os.path.join(tmp, "out", "manifest2.json")
            res = subprocess.run([sys.executable, str(TOOLS / "build-manifest.py"), "iso", iso, out2,
                                  "--sbom", bad_sbom, "--repo", tmp],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            with open(out2, encoding="utf-8") as f:
                self.assertIn("error", json.load(f)["sbom"])

            res = subprocess.run([sys.executable, str(TOOLS / "build-manifest.py"), "iso",
                                  os.path.join(tmp, "missing.iso"), out2],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 2)

    def test_iso_pool_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            iso = os.path.join(tmp, "fake.iso")
            with open(iso, "wb") as f:
                f.write(b"iso")
            pool = os.path.join(tmp, "pool", "main")
            dists = os.path.join(tmp, "dists")
            os.makedirs(pool)
            os.makedirs(dists)
            with open(os.path.join(pool, "a.deb"), "wb") as f:
                f.write(b"pkg-a")
            with open(os.path.join(dists, "Release"), "wb") as f:
                f.write(b"release")
            out = os.path.join(tmp, "manifest.json")
            res = subprocess.run([sys.executable, str(TOOLS / "build-manifest.py"), "iso", iso, out,
                                  "--repo", tmp, "--pool", pool, "--pool-dists", dists],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            with open(out, encoding="utf-8") as f:
                man = json.load(f)
            self.assertTrue(man["pool"]["used"])
            self.assertEqual(man["pool"]["fileCount"], 2)
            self.assertEqual(sorted(f["path"] for f in man["pool"]["files"]),
                             ["dists/Release", "pool/a.deb"])
            self.assertIn("note", man)
            out2 = os.path.join(tmp, "manifest2.json")
            res = subprocess.run([sys.executable, str(TOOLS / "build-manifest.py"), "iso", iso, out2,
                                  "--repo", tmp, "--pool", os.path.join(tmp, "missing-pool")],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            with open(out2, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["pool"], {"used": False})


@unittest.skipUnless(shutil.which("bash"), "bash is not installed")
class BuildReleaseTests(unittest.TestCase):
    def test_version_guard_and_atomic_manifest(self):
        src = read("tools/build-release.sh")
        self.assertIn("could not read VERSION from build.sh", src)
        self.assertIn("could not determine free space", src)
        self.assertIn("os.replace(tmp, manifest)", src)
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "tools"))
            shutil.copy2(TOOLS / "build-release.sh", os.path.join(tmp, "tools", "build-release.sh"))
            with open(os.path.join(tmp, "build.sh"), "w", encoding="utf-8") as f:
                f.write("#!/usr/bin/env bash\n# no version here\n")
            res = subprocess.run(["bash", os.path.join(tmp, "tools", "build-release.sh")],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 1)
            self.assertIn("could not read VERSION", res.stderr)

    def test_non_linux_host_is_rejected(self):
        if platform.system() == "Linux":
            self.skipTest("Linux host would proceed to the tool check")
        res = subprocess.run(["bash", str(TOOLS / "build-release.sh")],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 1)
        self.assertIn("requires a Linux host", res.stderr)


@unittest.skipUnless(shutil.which("bash"), "bash is not installed")
class BuildPackagesTests(unittest.TestCase):
    def test_build_deb_helper_contract(self):
        src = read("packaging/build-packages.sh")
        self.assertIn("build_deb()", src)
        self.assertIn("DEB_BUILD=(dpkg-deb --build --root-owner-group)", src)
        self.assertIn('err="$("${DEB_BUILD[@]}" "$dir" "$tmp" 2>&1)"', src)
        self.assertIn('mv -f "$tmp" "$deb"', src)
        self.assertNotIn('"${DEB_BUILD[@]}" "$dir" "$deb" >/dev/null', src)
        res = subprocess.run(["bash", "-n", str(ROOT / "packaging/build-packages.sh")],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_build_deb_fallback_and_failure(self):
        src = read("packaging/build-packages.sh")
        start = src.index("build_deb() {")
        end = src.index("\n}\n", start) + 3
        func = src[start:end]
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "out")
            os.makedirs(out)
            pkg = os.path.join(tmp, "pkg")
            os.makedirs(os.path.join(pkg, "DEBIAN"))
            deb = os.path.join(out, "demo_1.0_amd64.deb")
            out_q = json.dumps(pathlib.Path(out).as_posix())
            pkg_q = json.dumps(pathlib.Path(pkg).as_posix())
            deb_q = json.dumps(pathlib.Path(deb).as_posix())
            script = "\n".join([
                "set -euo pipefail",
                "OUT=%s" % out_q,
                "DEB_BUILD=(dpkg-deb --build --root-owner-group)",
                func,
                'dpkg-deb() { case " $* " in *" --root-owner-group "*)'
                ' echo "unsupported --root-owner-group" >&2; return 2;; esac;'
                ' local target="${@: -1}"; printf deb > "$target"; }',
                'fakeroot() { "$@"; }',
                'build_deb %s %s' % (pkg_q, deb_q),
            ])
            res = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0, res.stderr)
            with open(deb, "rb") as f:
                self.assertEqual(f.read(), b"deb")
            self.assertEqual(os.listdir(out), ["demo_1.0_amd64.deb"])

            os.remove(deb)
            script2 = "\n".join([
                "set -euo pipefail",
                "OUT=%s" % out_q,
                "DEB_BUILD=(dpkg-deb --build --root-owner-group)",
                func,
                'dpkg-deb() { echo "real dpkg-deb error" >&2; return 2; }',
                'fakeroot() { return 3; }',
                'build_deb %s %s' % (pkg_q, deb_q),
            ])
            res2 = subprocess.run(["bash", "-c", script2], capture_output=True, text=True, timeout=30)
            self.assertNotEqual(res2.returncode, 0)
            self.assertIn("real dpkg-deb error", res2.stderr)
            self.assertIn("failed for", res2.stderr)
            self.assertEqual(os.listdir(out), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
