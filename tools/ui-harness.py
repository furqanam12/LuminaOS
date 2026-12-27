"""Static harness for the LuminaOS shell UI.

Serves src/ui over HTTP and mocks the /api surface so each shell surface can be
rendered in a real browser at 1920x1080 without a VM.

  GET /_ctl?open=start   -> arms an overlay event for the next SSE connection
  GET /_shot?page=overlay.html&open=start&w=1920&h=1080  -> just arms state
"""
import json, logging, os, time, threading, mimetypes
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import urllib.parse

logger = logging.getLogger("lumina.ui-harness")

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI = os.path.join(TREE, "src", "ui")
PORT = int(os.environ.get("HARNESS_PORT", "7801"))

CTL = {"open": None, "events": []}
LOCK = threading.Lock()

APPS = [
    ("lumina-files.desktop", "File Explorer", "Browse files and folders", "system-file-manager", ["files", "folder"]),
    ("lumina-store.desktop", "Lumina Store", "Install apps", "lumina-store", ["store", "apps"]),
    ("lumina-notepad.desktop", "Notepad", "Write notes", "lumina-notepad", ["text", "editor"]),
    ("lumina-calculator.desktop", "Calculator", "Do arithmetic", "lumina-calculator", ["math"]),
    ("lumina-settings.desktop", "Settings", "Change system settings", "lumina-settings", ["preferences"]),
    ("lumina-taskmgr.desktop", "Task Manager", "Monitor processes", "lumina-taskmgr", ["processes"]),
    ("firefox-esr.desktop", "Firefox ESR", "Browse the web", "firefox-esr", ["browser", "web"]),
    ("lumina-terminal.desktop", "Terminal", "Command line", "lumina-terminal", ["shell", "console"]),
    ("lumina-kali-terminal.desktop", "Kali Linux Terminal", "Security tooling shell", "lumina-kali-terminal", ["kali"]),
    ("lumina-snip.desktop", "Snip", "Capture the screen", "lumina-snip", ["screenshot"]),
    ("lumina-photos.desktop", "Photos", "View pictures", "lumina-photos", ["images"]),
    ("lumina-welcome.desktop", "Welcome", "Guided tour", "lumina-welcome", ["tour"]),
    ("lumina-about.desktop", "About LuminaOS", "Version information", "lumina-about", ["info"]),
    ("lumina-compat.desktop", "Compatibility Wizard", "Run Windows and Android apps", "lumina-compat", ["wine"]),
    ("lumina-setup.desktop", "First-run setup", "Finish setting up", "lumina-setup", ["setup"]),
    ("lumina-install.desktop", "Install LuminaOS", "Install to disk", "lumina-install", ["installer"]),
    ("lumina-perf.desktop", "Performance", "System monitor overlay", "lumina-perf", ["monitor"]),
]

SETTINGS = {
    "theme": "dark", "accent": "#ff375f", "wallpaper": "aurora.jpg", "reduceMotion": False, "motionLevel": "full",
    "transparency": True, "dockSize": 44, "dockMagnify": True, "clock24": True, "focus": False,
    "focusUntil": 0, "quietStart": "", "quietEnd": "", "notificationRules": {}, "widgets": False,
    "pinned": ["lumina-files.desktop", "lumina-terminal.desktop", "lumina-settings.desktop"],
    "startPinned": ["lumina-files.desktop", "lumina-store.desktop", "lumina-notepad.desktop",
                    "lumina-calculator.desktop", "lumina-settings.desktop", "lumina-taskmgr.desktop",
                    "firefox-esr.desktop", "lumina-terminal.desktop", "lumina-snip.desktop",
                    "lumina-photos.desktop", "lumina-welcome.desktop", "lumina-about.desktop"],
    "brightness": 100, "nightLight": False, "blank": 0, "uiScale": 100, "highContrast": False,
    "strongFocus": False, "screenReader": False, "performancePreset": "balanced", "perfShadows": True,
}

NOTIFS = [
    {"id": "1", "app": "Snip", "title": "Screenshot saved", "body": "Copied to clipboard and saved to Pictures/Screenshots",
     "time": time.time() - 7200, "icon": "lumina-snip", "actions": [{"label": "Open", "id": "open"}]},
    {"id": "2", "app": "Lumina Store", "title": "3 updates available", "body": "Notepad, Photos and Settings have updates.",
     "time": time.time() - 300, "icon": "lumina-store", "actions": []},
]


def app_obj(a):
    return {"id": a[0], "name": a[1], "comment": a[2], "generic": a[2], "icon": a[3], "keywords": a[4]}


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception as exc:
            logger.debug("client disconnected before response was written: %s", exc)

    def _json(self, o, code=200):
        self._send(code, o)

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        p = u.path
        q = dict(urllib.parse.parse_qsl(u.query))

        if p == "/_delay":
            ms = min(8000, max(0, int(q.get("ms", "1500"))))
            time.sleep(ms / 1000.0)
            png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
                   b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00"
                   b"\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")
            return self._send(200, png, "image/png")

        if p == "/_ctl":
            with LOCK:
                CTL["open"] = q.get("open") or None
                CTL["events"] = json.loads(q.get("events") or "[]")
                CTL["theme"] = q.get("theme") or "dark"
                CTL["act"] = q.get("act") or None
            return self._json({"ok": True})

        if p == "/api/events":
            # A real SSE stream never ends, which keeps headless Chrome waiting
            # forever.  Reply immediately and let the client retry; the surface
            # under test is opened by the injected snippet below instead.
            return self._json({"error": "harness"}, 503)

        if p == "/api/settings":
            s = dict(SETTINGS)
            s["theme"] = CTL.get("theme") or "dark"
            return self._json(s)
        if p == "/api/wallpapers":
            names = sorted(n for n in os.listdir(os.path.join(UI, "img", "wallpapers")) if n.endswith(".jpg"))
            return self._json({"items": [{"name": n, "url": "/api/wallpaper/file?name=" + n} for n in names],
                               "credits": []})
        if p == "/api/store/jobs":
            return self._json([])
        if p == "/api/store":
            items = [
                ("libreoffice", "LibreOffice", "Office suite", "libreoffice", "productivity", "filetext", "deb", True, True),
                ("wine", "Wine", "Run Windows applications", "wine", "compatibility", "windows", "deb", False, True),
                ("steam", "Steam", "Games and Proton", "steam", "games", "rocket", "flatpak", False, False),
                ("vlc", "VLC", "Media player", "vlc", "media", "play", "deb", True, True),
                ("gimp", "GIMP", "Image editor", "gimp", "graphics", "image", "flatpak", False, False),
            ]
            apps = [{"id": i, "name": n, "desc": d, "pkg": pkg, "category": c, "icon": ic,
                     "kind": k, "installed": inst, "essential": ess}
                    for i, n, d, pkg, c, ic, k, inst, ess in items]
            cats = [{"id": "productivity", "name": "Productivity", "icon": "filetext"},
                    {"id": "compatibility", "name": "Compatibility", "icon": "windows"},
                    {"id": "games", "name": "Games", "icon": "rocket"},
                    {"id": "media", "name": "Music & Video", "icon": "play"},
                    {"id": "graphics", "name": "Graphics", "icon": "image"}]
            return self._json({"apps": apps, "categories": cats})
        if p == "/api/procs":
            return self._json([
                {"pid": 101, "name": "lumina-shell", "user": "furqan", "cpu": 2.4, "mem": 240 * 2**20, "io": 120000, "status": "running", "nice": 0, "cmd": "lumina-shell", "app": True},
                {"pid": 102, "name": "files", "user": "furqan", "cpu": 0.8, "mem": 120 * 2**20, "io": 8000, "status": "running", "nice": 0, "cmd": "lumina-app files", "app": True},
                {"pid": 220, "name": "Xorg", "user": "root", "cpu": 1.1, "mem": 90 * 2**20, "io": 4000, "status": "sleeping", "nice": 0, "cmd": "/usr/lib/xorg/Xorg", "app": False},
            ])
        if p == "/api/apps":
            return self._json([app_obj(a) for a in APPS])
        if p == "/api/windows":
            return self._json([
                {"xid": 1001, "title": "File Explorer — Home", "appId": "lumina-files.desktop", "app": "File Explorer",
                 "icon": "", "active": True, "minimized": False, "maximized": False, "workspace": 0, "pid": 1, "class": "Lumina"},
                {"xid": 1002, "title": "Settings — Display", "appId": "lumina-settings.desktop", "app": "Settings",
                 "icon": "", "active": False, "minimized": False, "maximized": False, "workspace": 0, "pid": 1, "class": "Lumina"},
                {"xid": 1003, "title": "Terminal", "appId": "lumina-terminal.desktop", "app": "Terminal",
                 "icon": "", "active": False, "minimized": True, "maximized": False, "workspace": 0, "pid": 1, "class": "Lumina"},
            ])
        if p == "/api/workspaces":
            return self._json({"count": 4, "active": 0})
        if p == "/api/sys":
            return self._json({"user": "furqan", "fullname": "Muhammad Furqan", "hostname": "luminaos-pc",
                               "kernel": "6.12.0", "version": "1.1", "live": False, "cpu": "Intel", "mem": 8192,
                               "disk": 64, "gpu": "llvmpipe", "uptime": 3600})
        if p == "/api/fs/places":
            return self._json({"home": "C:/Users/Demo", "places": [
                {"name": "Home", "path": "C:/Users/Demo", "icon": "home"},
                {"name": "Desktop", "path": "C:/Users/Demo/Desktop", "icon": "desktop"},
                {"name": "Documents", "path": "C:/Users/Demo/Documents", "icon": "filetext"},
                {"name": "Downloads", "path": "C:/Users/Demo/Downloads", "icon": "download"},
                {"name": "Pictures", "path": "C:/Users/Demo/Pictures", "icon": "image"},
                {"name": "Trash", "path": "C:/Users/Demo/.local/share/Trash/files", "icon": "trash"},
            ], "drives": [
                {"dev": "/dev/sda1", "name": "LuminaOS", "mount": "/", "size": 40 * 2**30,
                 "used": 12 * 2**30, "free": 28 * 2**30, "removable": False},
                {"dev": "/dev/sdb1", "name": "USB Stick", "mount": "/media/usb", "size": 16 * 2**30,
                 "used": 6 * 2**30, "free": 10 * 2**30, "removable": True},
            ]})
        if p == "/api/fs/list":
            return self._json({"path": q.get("path", ""), "items": [
                {"name": "Documents", "path": "C:/Users/Demo/Documents", "dir": True, "size": 0, "mtime": 0, "mime": "inode/directory"},
                {"name": "Pictures", "path": "C:/Users/Demo/Pictures", "dir": True, "size": 0, "mtime": 0, "mime": "inode/directory"},
                {"name": "notes.txt", "path": "C:/Users/Demo/notes.txt", "dir": False, "size": 1024, "mtime": 0, "mime": "text/plain"},
                {"name": "report.pdf", "path": "C:/Users/Demo/report.pdf", "dir": False, "size": 204800, "mtime": 0, "mime": "application/pdf"},
                {"name": "Screenshot 1.png", "path": "C:/Users/Demo/s1.png", "dir": False, "size": 2048, "mtime": 0, "mime": "image/png"},
            ]})
        if p == "/api/fs/drives":
            return self._json([
                {"dev": "/dev/sda1", "name": "LuminaOS", "mount": "/", "size": 40 * 2**30,
                 "used": 12 * 2**30, "free": 28 * 2**30, "removable": False},
                {"dev": "/dev/sdb1", "name": "USB Stick", "mount": "/media/usb", "size": 16 * 2**30,
                 "used": 6 * 2**30, "free": 10 * 2**30, "removable": True},
            ])
        if p == "/api/fs/recent":
            return self._json([
                {"name": "report.pdf", "path": "C:/Users/Demo/report.pdf", "mime": "application/pdf", "modified": "2026-12-05T10:00:00"},
                {"name": "notes.txt", "path": "C:/Users/Demo/notes.txt", "mime": "text/plain", "modified": "2026-12-04T09:00:00"},
            ])
        if p == "/api/fs/search":
            return self._json({"items": []})
        if p == "/api/notifications":
            return self._json(NOTIFS)
        if p == "/api/audio":
            return self._json({"available": True, "volume": 62, "muted": False})
        if p == "/api/net":
            return self._json({"available": True, "enabled": True,
                               "primary": {"type": "wifi", "connection": "Home Wi-Fi"}})
        if p == "/api/bt":
            return self._json({"available": True, "enabled": True, "devices": [
                {"address": "AA:BB:CC:DD:EE:01", "name": "WH-1000XM5", "connected": True},
                {"address": "AA:BB:CC:DD:EE:02", "name": "MX Master 3S", "connected": False}]})
        if p == "/api/input/touchpad":
            return self._json({"ok": True, "available": True, "touchpad": True,
                               "devices": [{"id": "14", "name": "SynPS/2 Synaptics TouchPad", "touchpad": True}],
                               "pointer": 0, "tapToClick": True, "naturalScroll": False,
                               "disableWhileTyping": True, "scrollMethod": "twofinger",
                               "current": {"accelSpeed": "0.000000", "tapping": "1",
                                           "naturalScrolling": "0", "disableWhileTyping": "1",
                                           "scrollMethod": "1, 0, 0"}})
        if p == "/api/audio/outputs":
            return self._json({"outputs": [
                {"name": "alsa_output.pci-0000_00_1f", "description": "Built-in Speakers", "default": True},
                {"name": "alsa_output.hdmi", "description": "HDMI / DisplayPort", "default": False}]})
        if p == "/api/printers/list":
            return self._json({"available": True, "default": "Office-Printer", "printers": [
                {"name": "Office-Printer", "default": True, "status": "idle"},
                {"name": "PDF", "default": False, "status": "idle"}]})
        if p == "/api/users/list":
            return self._json({"users": [
                {"name": "lumina", "uid": 1000, "home": "/home/lumina", "shell": "/bin/bash", "fullname": "Lumina User"},
                {"name": "alex", "uid": 1001, "home": "/home/alex", "shell": "/bin/bash", "fullname": "Alex Morgan"}]})
        if p == "/api/readiness":
            return self._json({"ok": False, "categories": ["System", "Work", "Media", "Compatibility", "Hardware", "Security"],
                               "checks": [
                                   {"cat": "System", "name": "Installed system", "ok": True, "detail": "Running from disk", "hint": ""},
                                   {"cat": "Work", "name": "Web browser", "ok": True, "detail": "firefox-esr", "hint": ""},
                                   {"cat": "Work", "name": "Office suite (Writer, Calc, Impress)", "ok": True, "detail": "LibreOffice installed", "hint": ""},
                                   {"cat": "Media", "name": "Video & music player", "ok": True, "detail": "VLC", "hint": ""},
                                   {"cat": "Compatibility", "name": "Windows programs (Wine)", "ok": True, "detail": "wine-10.0", "hint": ""},
                                   {"cat": "Compatibility", "name": "Android apps (Waydroid)", "ok": False, "detail": "Live session", "hint": "Compatibility Wizard > Set up Android"},
                                   {"cat": "Hardware", "name": "Bluetooth", "ok": True, "detail": "BlueZ installed", "hint": ""},
                                   {"cat": "Security", "name": "Firewall (UFW)", "ok": True, "detail": "Installed", "hint": ""}]})
        if p == "/api/compat":
            return self._json({"wine": True, "wineVersion": "wine-10.0", "winePrefix": True, "bottles": False,
                               "proton": False, "waydroid": True, "waydroidImage": False, "waydroidLive": False,
                               "binder": True, "flatpak": True, "sessionType": "x11", "wayland": False, "weston": True,
                               "snap": False, "appimage": True, "darling": False, "alien": False, "kali": False, "kaliTools": []})
        if p == "/api/stats":
            return self._json({"cpu": 14.2, "percpu": [12.0, 16.0, 9.5, 18.4],
                               "mem": {"used": 3.4 * 2**30, "total": 8 * 2**30, "percent": 41.0},
                               "swap": {"used": 0, "total": 2 * 2**30},
                               "disk": {"used": 12 * 2**30, "total": 40 * 2**30},
                               "diskRead": 120000, "diskWrite": 40000,
                               "netRecv": 88000, "netSent": 21000,
                               "procs": 187, "uptime": 3600, "freq": 2400})
        if p == "/api/snapshots":
            return self._json({"supported": True, "filesystem": "btrfs", "btrfs": True,
                               "rootSubvolume": True, "dir": "/.snapshots",
                               "items": [{"name": "20261213-120000", "created": 1797163200},
                                         {"name": "20261206-120000", "created": 1796558400}]})
        if p == "/api/auth/token":
            return self._json({"token": ""})
        if p.startswith("/api/wallpaper/"):
            f = os.path.join(UI, "img", "wallpapers", "aurora.jpg")
            with open(f, "rb") as fh:
                return self._send(200, fh.read(), "image/jpeg")
        if p == "/api/icon" or p.startswith("/api/icon?"):
            f = os.path.join(UI, "img", "app-generic.svg")
            with open(f, "rb") as fh:
                return self._send(200, fh.read(), "image/svg+xml")
        if p.startswith("/api/fs/thumb") or p.startswith("/api/winicon") or p.startswith("/api/winthumb"):
            return self._send(404, b"", "text/plain")
        if p.startswith("/api/"):
            return self._json({})

        # static
        rel = p.lstrip("/")
        if rel.startswith("ui/"):
            rel = rel[3:]
        if not rel or rel == "":
            rel = "desktop.html"
        fp = os.path.normpath(os.path.join(UI, rel))
        if not fp.startswith(os.path.normpath(UI)) or not os.path.isfile(fp):
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if fp.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        if fp.endswith(".js"):
            ctype = "text/javascript; charset=utf-8"
        if fp.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        if fp.endswith(".svg"):
            ctype = "image/svg+xml"
        with open(fp, "rb") as fh:
            data = fh.read()
        if fp.endswith(".html"):
            stub = (b"<script>window.EventSource=function(){this.close=function(){};"
                    b"this.onmessage=null;this.onerror=null;this.onopen=null;};</script>")
            data = data.replace(b'<script src="js/lumina.js">', stub + b'<script src="js/lumina.js">')
            # Collect uncaught errors before any page script runs so the audit
            # harness can report JS regressions alongside screenshots.
            errs = (b"<script>window.__uiErrors=[];"
                    b"addEventListener('error',function(e){__uiErrors.push(String(e.message||e.error||'error'))});"
                    b"addEventListener('unhandledrejection',function(e){__uiErrors.push('rejection: '+String(e.reason))});</script>")
            if b"<head>" in data:
                data = data.replace(b"<head>", b"<head>" + errs, 1)
            # Shell pages are transparent overlays in the real session; paint the
            # wallpaper here so glass contrast can be judged.
            if b'class="wall"' not in data:
                data = data.replace(b"</head>", b'<style>html,body{background:#0b0b10 url("/api/wallpaper/file?name=aurora.jpg") center/cover no-repeat fixed}</style></head>')
            if CTL.get("open"):
                inject = ("<script>setTimeout(function(){try{open(%r)}catch(e){"
                          "try{L.ui(%r)}catch(e2){}}},300)</script>" % (CTL["open"], CTL["open"]))
                data = data.replace(b"</body>", inject.encode() + b"</body>")
            if CTL.get("act"):
                extra = ("<script>setTimeout(function(){try{%s}catch(e){console.log('act failed',e)}},1100)</script>"
                         % CTL["act"])
                data = data.replace(b"</body>", extra.encode() + b"</body>")
            # A blocking image holds back the load event until the surface has
            # rendered, so the screenshot is not taken on a blank page.
            data = data.replace(b"</body>", b'<img src="/_delay?ms=2000" style="position:fixed;opacity:0;width:1px;height:1px" alt="">' + b"</body>")
        self._send(200, data, ctype)

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            body = {}
        if self.path.startswith("/api/ui"):
            with LOCK:
                CTL["events"] = CTL.get("events") or []
                CTL["last"] = body
            return self._json({"ok": True})
        if self.path.startswith("/api/settings"):
            SETTINGS.update({k: v for k, v in body.items()})
            return self._json(SETTINGS)
        if self.path.startswith("/api/window"):
            return self._json({"ok": True})
        return self._json({"ok": True})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    print("harness on http://127.0.0.1:%d" % PORT, flush=True)
    srv.serve_forever()
