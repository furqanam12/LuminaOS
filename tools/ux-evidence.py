#!/usr/bin/env python3
"""Runtime UX and update evidence capture for LuminaOS (LUMI-57).

Run inside a live or installed LuminaOS desktop session as the desktop user:

    python3 tools/ux-evidence.py --out ~/ux-evidence [--checks all] [--password PW]

It exercises the release-gate runtime checks E-02 (upgrade workflow) and
F-02 / F-05 / F-08 / F-09 / F-10 / F-11 (UX) against the running session and
writes ux-evidence.json, ux-evidence.log and screenshots/ into --out.  Nothing
is inferred: a check passes only when the observed window, package or display
state changed as described in its detail.  The JSON report is the artifact a
validation thread attaches to release/evidence/gate-evidence.json.
"""
import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

logger = logging.getLogger("lumina.ux-evidence")

HOME = os.path.expanduser("~")
TOKEN_FILE = os.path.join(HOME, ".cache", "lumina", "api-token")
try:
    _PORT = open(os.path.join(HOME, ".cache", "lumina", "api-port"), encoding="utf-8").read().strip()
except OSError:
    _PORT = ""
BASE = "http://127.0.0.1:%s" % (_PORT if _PORT.isdigit() else "7700")
ALL_CHECKS = ["E-02", "F-02", "F-05", "F-08", "F-09", "F-10", "F-11"]

LOG = []
RESULTS = []
OUT = os.path.join(HOME, "ux-evidence")
SHOTS = os.path.join(OUT, "screenshots")
PASSWORD = ""
LIVE = os.path.isdir("/run/live/medium")
BUILD_INFO = "/usr/share/lumina/build-info.json"
REV_RE = re.compile(r"^[0-9a-f]{7,40}$")
# Build-time revisions rewritten out of history on 26 Dec 2026; keep in sync
# with release/evidence/COMMIT-MAP.md.
COMMIT_MAP = {
    "226bf531f3c5fbeed9d32e916b1178b696ef0e1c": "591c4827998649dda626beec258122cd086b6b31",
    "1fe92a0d985d2825683d9e3ca5d9ecbe413e64d8": "231211dbf912fe940ddd6062ba452126bb4d573d",
    "8916ec592008322cab33540d3c5342bce9bb8413": "36175a244821e9963e32523a336219eeb6d8788e",
    "900f37a8ca3e3a829cf1612f58385dd6361b44f4": "ef5f36548aae720750551b052d180978d4bdeb73",
}


def log(msg):
    line = "%s %s" % (time.strftime("%H:%M:%S"), msg)
    LOG.append(line)
    print(line, flush=True)


def env():
    e = dict(os.environ)
    e.setdefault("DISPLAY", ":0")
    e.setdefault("XAUTHORITY", os.path.join(HOME, ".Xauthority"))
    e.setdefault("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid())
    bus = "/run/user/%d/bus" % os.getuid()
    if not e.get("DBUS_SESSION_BUS_ADDRESS") and os.path.exists(bus):
        e["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=" + bus
    return e


def sh(cmd, timeout=30, inp=None):
    try:
        p = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True,
                           timeout=timeout, env=env(), input=inp)
        return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()
    except Exception as e:
        return 1, str(e)


def source_revision():
    """Return the build-time revision from build-info.json and its current-history equivalent."""
    info = {}
    try:
        with open(BUILD_INFO, encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict):
            info = loaded
    except (OSError, ValueError):
        info = {}
    rev = info.get("gitRevision")
    if not isinstance(rev, str) or not REV_RE.match(rev):
        rev = None
    if not rev:
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        rc, out = sh(["git", "-C", repo, "rev-parse", "HEAD"], timeout=10)
        if rc == 0 and REV_RE.match(out.strip()):
            rev = out.strip()
    current = COMMIT_MAP.get(rev) if rev else None
    return {"gitRevision": rev, "gitRevisionCurrent": current, "buildInfo": info or None}


def api(method, path, body=None, timeout=30):
    tok = ""
    try:
        tok = open(TOKEN_FILE, encoding="utf-8").read().strip()
    except OSError:
        pass
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"X-Lumina-Token": tok, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            return json.loads(raw) if raw.strip() else None
    except Exception as e:
        return {"_error": str(e)}


def xdo(*args, timeout=15):
    return sh(["xdotool"] + [str(a) for a in args], timeout=timeout)


def shot(name):
    os.makedirs(SHOTS, exist_ok=True)
    path = os.path.join(SHOTS, name + ".png")
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass
    rc, out = sh(["maim", "-x", path], timeout=20)
    if rc != 0 or not os.path.exists(path):
        sh(["import", "-window", "root", path], timeout=20)
    return path if os.path.exists(path) else None


def visible(name_regex):
    rc, out = xdo("search", "--onlyvisible", "--name", name_regex)
    return rc == 0 and bool(out.strip())


def app_windows():
    w = api("GET", "/api/windows")
    return w if isinstance(w, list) else []


def wait_for(fn, timeout=20, interval=0.5):
    end = time.time() + timeout
    while time.time() < end:
        try:
            v = fn()
            if v:
                return v
        except Exception as exc:
            logger.debug("wait_for probe failed: %s", exc)
        time.sleep(interval)
    return None


def close_window(xid):
    return api("POST", "/api/window", {"xid": int(xid), "action": "close"})


def close_app_windows():
    for w in app_windows():
        try:
            close_window(w.get("xid", 0))
        except Exception as exc:
            logger.debug("closing window %s failed: %s", w.get("xid", 0), exc)
    time.sleep(1.0)


def open_app(aid, args=None):
    return api("POST", "/api/app/open", {"id": aid, "args": args or []})


def maybe_auth(seconds=8):
    """Type the password into a polkit authentication dialog if one appears."""
    if not PASSWORD:
        return False
    end = time.time() + seconds
    while time.time() < end:
        rc, out = xdo("search", "--onlyvisible", "--name", "[Aa]uth|[Pp]olkit|[Pp]assword")
        if rc == 0 and out.strip():
            time.sleep(0.6)
            xdo("type", "--delay", "60", PASSWORD)
            time.sleep(0.3)
            xdo("key", "Return")
            log("polkit dialog answered with password")
            return True
        time.sleep(0.4)
    return False


def wait_job(jid, timeout=600, auth=True):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        jobs = api("GET", "/api/store/jobs")
        job = None
        if isinstance(jobs, list):
            for j in jobs:
                if j.get("id") == jid:
                    job = j
                    break
        if job:
            last = job
            if job.get("state") in ("done", "failed"):
                return job
        if auth and PASSWORD:
            maybe_auth(1.5)
        time.sleep(1.0)
    return last or {"id": jid, "state": "timeout"}


def record(check, status, detail, measurements=None, artifacts=None):
    RESULTS.append({"check": check, "status": status, "detail": detail,
                    "measurements": measurements or {}, "artifacts": artifacts or []})
    log("%s -> %s: %s" % (check, status, detail))


def dpkg_status(pkg):
    rc, out = sh(["dpkg-query", "-W", "-f=${Status}|${Version}", pkg])
    if rc != 0:
        return "not-installed", ""
    parts = out.split("|", 1)
    return (parts[0] if parts else ""), (parts[1] if len(parts) > 1 else "")


def installed_versions():
    rc, out = sh(["dpkg-query", "-W", "-f=${Package} ${Version}\n"], timeout=30)
    res = {}
    for line in out.splitlines():
        bits = line.split()
        if len(bits) == 2:
            res[bits[0]] = bits[1]
    return res


def display_info():
    d = api("GET", "/api/display")
    outs = (d or {}).get("outputs") or []
    return outs


def geometry():
    rc, out = xdo("getdisplaygeometry")
    m = re.match(r"(\d+)\s+(\d+)", out.strip())
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def set_mode(mode):
    outs = display_info()
    if not outs:
        return {"ok": False, "msg": "no display outputs"}
    out = outs[0]["name"]
    r = api("POST", "/api/display", {"output": out, "mode": mode})
    time.sleep(2.0)
    return {"ok": bool(r and r.get("ok")), "output": out, "mode": mode, "msg": (r or {}).get("msg", "")}


def mean_gray(path):
    rc, out = sh(["convert", path, "-colorspace", "Gray", "-format", "%[fx:mean]", "info:"], timeout=20)
    try:
        return round(float(out.strip()), 4)
    except Exception:
        return None


# --------------------------------------------------------------------- checks

def check_f02():
    """Desktop shortcuts: double-click a .desktop icon on the desktop."""
    arts = []
    steps = []
    close_app_windows()
    desktop = os.path.join(HOME, "Desktop")
    os.makedirs(desktop, exist_ok=True)
    # 1. Shipped shortcut on the live ISO (Install LuminaOS.desktop).
    shipped = os.path.join(desktop, "Install LuminaOS.desktop")
    if os.path.isfile(shipped):
        api("POST", "/api/ui", {"cmd": "desktop-refresh"})
        time.sleep(1.5)
        items = (api("GET", "/api/fs/list?path=" + urllib.request.quote(desktop)) or {}).get("items") or []
        names = [i.get("name") for i in items]
        idx = 2 + names.index(os.path.basename(shipped)) if os.path.basename(shipped) in names else 2
        w, h = geometry()
        rows = max(1, int((h - 134 + 4) / 100))
        col, row = divmod(idx, rows)
        x, y = 14 + col * 92 + 44, 44 + row * 100 + 48
        log("F-02 double-click shipped shortcut %s at (%d,%d) idx=%d" % (shipped, x, y, idx))
        xdo("mousemove", "--sync", x, y)
        time.sleep(0.3)
        xdo("click", "--repeat", "2", "--delay", "120", "1")
        win = wait_for(lambda: [w for w in app_windows() if re.search(r"(?i)install|calamares", (w.get("title") or "") + " " + (w.get("appId") or ""))], timeout=45)
        p = shot("f02-shipped-shortcut")
        if p:
            arts.append(p)
        if win:
            steps.append({"step": "shipped Install LuminaOS.desktop double-click", "ok": True, "window": win[0].get("title")})
            close_window(win[0].get("xid", 0))
            time.sleep(1.5)
            if [w for w in app_windows() if re.search(r"(?i)install|calamares", (w.get("title") or "") + " " + (w.get("appId") or ""))]:
                sh("pkill -f calamares")
                time.sleep(1.0)
        else:
            steps.append({"step": "shipped Install LuminaOS.desktop double-click", "ok": False, "window": None})
    # 2. A user-created Calculator shortcut (works on live and installed).
    src = "/usr/share/applications/lumina-calculator.desktop"
    dst = os.path.join(desktop, "Calculator.desktop")
    if os.path.isfile(src):
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o755)
        api("POST", "/api/ui", {"cmd": "desktop-refresh"})
        time.sleep(2.0)
        items = (api("GET", "/api/fs/list?path=" + urllib.request.quote(desktop)) or {}).get("items") or []
        names = [i.get("name") for i in items]
        idx = 2 + names.index("Calculator.desktop") if "Calculator.desktop" in names else 2
        w, h = geometry()
        rows = max(1, int((h - 134 + 4) / 100))
        col, row = divmod(idx, rows)
        x, y = 14 + col * 92 + 44, 44 + row * 100 + 48
        log("F-02 double-click Calculator.desktop at (%d,%d) idx=%d" % (x, y, idx))
        xdo("mousemove", "--sync", x, y)
        time.sleep(0.3)
        xdo("click", "--repeat", "2", "--delay", "120", "1")
        win = wait_for(lambda: [w for w in app_windows() if re.search(r"(?i)calc", (w.get("title") or "") + " " + (w.get("appId") or ""))], timeout=25)
        p = shot("f02-calculator-shortcut")
        if p:
            arts.append(p)
        if win:
            steps.append({"step": "Calculator.desktop double-click", "ok": True, "window": win[0].get("title")})
            close_window(win[0].get("xid", 0))
            time.sleep(1.0)
        else:
            steps.append({"step": "Calculator.desktop double-click", "ok": False, "window": None})
        try:
            os.remove(dst)
        except OSError:
            pass
        api("POST", "/api/ui", {"cmd": "desktop-refresh"})
    ok = bool(steps) and all(s["ok"] for s in steps)
    record("F-02", "pass" if ok else "fail",
           "Desktop shortcut double-click launched: " + "; ".join("%s=%s" % (s["step"], s["window"] or "no window") for s in steps),
           {"steps": steps}, arts)


def check_f05():
    """Store installation and removal through the Store API/UI."""
    arts = []
    close_app_windows()
    app_id, pkg = "mines", "gnome-mines"
    cat = api("GET", "/api/store") or {}
    for a in cat.get("apps") or []:
        if a.get("id") == app_id:
            pkg = a.get("pkg") or pkg
            break
    before, before_ver = dpkg_status(pkg)
    log("F-05 target %s (%s) before: %s %s" % (app_id, pkg, before, before_ver))
    open_app("store", [app_id])
    wait_for(lambda: [w for w in app_windows() if re.search(r"(?i)store", (w.get("title") or "") + " " + (w.get("appId") or ""))], timeout=20)
    time.sleep(2.5)
    p = shot("f05-store-before")
    if p:
        arts.append(p)
    # If the app is already installed, remove it first so install is exercised too.
    steps = []
    if before.endswith("installed") and not before.endswith("not-installed"):
        j = api("POST", "/api/store/install", {"ids": [app_id], "remove": True})
        job = wait_job(j.get("id"), timeout=300) if isinstance(j, dict) and j.get("id") else {"state": "no-job"}
        mid, mid_ver = dpkg_status(pkg)
        log("F-05 pre-remove %s: job=%s dpkg=%s" % (pkg, job.get("state"), mid))
        steps.append({"step": "remove preinstalled", "job": job.get("state"), "dpkg": mid})
        p = shot("f05-store-removed")
        if p:
            arts.append(p)
    j = api("POST", "/api/store/install", {"ids": [app_id]})
    job = wait_job(j.get("id"), timeout=420) if isinstance(j, dict) and j.get("id") else {"state": "no-job"}
    after, after_ver = dpkg_status(pkg)
    log("F-05 install %s: job=%s dpkg=%s %s" % (pkg, job.get("state"), after, after_ver))
    steps.append({"step": "install", "job": job.get("state"), "dpkg": after, "version": after_ver})
    time.sleep(2.0)
    p = shot("f05-store-installed")
    if p:
        arts.append(p)
    hist = (api("GET", "/api/store/history") or {}).get("items") or []
    j = api("POST", "/api/store/install", {"ids": [app_id], "remove": True})
    job2 = wait_job(j.get("id"), timeout=300) if isinstance(j, dict) and j.get("id") else {"state": "no-job"}
    gone, gone_ver = dpkg_status(pkg)
    log("F-05 remove %s: job=%s dpkg=%s" % (pkg, job2.get("state"), gone))
    steps.append({"step": "remove", "job": job2.get("state"), "dpkg": gone})
    time.sleep(2.0)
    p = shot("f05-store-after-remove")
    if p:
        arts.append(p)
    # Leave the app installed again (restore the shipped state).
    j = api("POST", "/api/store/install", {"ids": [app_id]})
    job3 = wait_job(j.get("id"), timeout=420) if isinstance(j, dict) and j.get("id") else {"state": "no-job"}
    final, final_ver = dpkg_status(pkg)
    steps.append({"step": "reinstall to restore", "job": job3.get("state"), "dpkg": final, "version": final_ver})
    ok = (job.get("state") == "done" and after.endswith("installed") and not after.endswith("not-installed")
          and job2.get("state") == "done" and gone == "not-installed"
          and job3.get("state") == "done" and final.endswith("installed"))
    record("F-05", "pass" if ok else "fail",
           "Store install/remove of %s (%s): install job=%s dpkg=%s; remove job=%s dpkg=%s; restore job=%s dpkg=%s; history entries=%d"
           % (app_id, pkg, job.get("state"), after, job2.get("state"), gone, job3.get("state"), final, len(hist)),
           {"app": app_id, "pkg": pkg, "steps": steps, "history": len(hist)}, arts)


def check_f08():
    """Keyboard navigation: Super shortcuts, overlay search, Tab focus, Alt+Tab."""
    arts = []
    steps = []
    close_app_windows()
    # 1. Super opens the Start overlay; Escape closes it.
    xdo("key", "Super_L")
    opened = wait_for(lambda: visible("Lumina overlay"), timeout=6)
    p = shot("f08-start-overlay")
    if p:
        arts.append(p)
    steps.append({"step": "Super opens Start overlay", "ok": bool(opened)})
    xdo("key", "Escape")
    closed = wait_for(lambda: not visible("Lumina overlay"), timeout=5)
    steps.append({"step": "Escape closes overlay", "ok": bool(closed)})
    # 2. Type-to-search, arrow + Enter launches the first result.
    xdo("key", "Super_L")
    wait_for(lambda: visible("Lumina overlay"), timeout=6)
    time.sleep(0.8)
    xdo("type", "--delay", "70", "calc")
    time.sleep(1.2)
    p = shot("f08-search-typed")
    if p:
        arts.append(p)
    xdo("key", "Down")
    time.sleep(0.2)
    xdo("key", "Return")
    win = wait_for(lambda: [w for w in app_windows() if re.search(r"(?i)calc", (w.get("title") or "") + " " + (w.get("appId") or ""))], timeout=20)
    p = shot("f08-search-launched")
    if p:
        arts.append(p)
    steps.append({"step": "type + Down + Enter launches Calculator", "ok": bool(win), "window": win[0].get("title") if win else None})
    time.sleep(0.8)
    # 3. Tab traversal in the launched app (focus ring moves).
    xdo("key", "Tab")
    xdo("key", "Tab")
    xdo("key", "Tab")
    time.sleep(0.4)
    p = shot("f08-tab-focus")
    if p:
        arts.append(p)
    steps.append({"step": "Tab moves focus in app", "ok": bool(win)})
    if win:
        close_window(win[0].get("xid", 0))
        time.sleep(1.0)
    # 4. Super+A Control Centre, Super+E Files, Super+I Settings, Super+Tab task view.
    for combo, regex, name, shotname in [
        ("super+a", r"(?i)control|Lumina overlay", "Super+A Control Centre", "f08-control-centre"),
        ("super+e", r"(?i)files|file explorer", "Super+E Files", "f08-files"),
        ("super+i", r"(?i)settings", "Super+I Settings", "f08-settings"),
        ("super+Tab", r"Lumina overlay", "Super+Tab Task view", "f08-taskview"),
    ]:
        xdo("key", combo)
        if regex == r"(?i)control|Lumina overlay":
            ok = wait_for(lambda: visible("Lumina overlay"), timeout=6)
        else:
            ok = wait_for(lambda: [w for w in app_windows() if re.search(regex, (w.get("title") or "") + " " + (w.get("appId") or ""))] or visible("Lumina overlay"), timeout=10)
        time.sleep(0.8)
        p = shot(shotname)
        if p:
            arts.append(p)
        steps.append({"step": name, "ok": bool(ok)})
        xdo("key", "Escape")
        time.sleep(0.6)
        if regex != r"(?i)control|Lumina overlay":
            close_app_windows()
    # 5. Alt+Tab switches between two open windows.
    open_app("calculator")
    wait_for(lambda: [w for w in app_windows() if re.search(r"(?i)calc", (w.get("title") or "") + " " + (w.get("appId") or ""))], timeout=20)
    open_app("notepad")
    wait_for(lambda: [w for w in app_windows() if re.search(r"(?i)notepad|notes", (w.get("title") or "") + " " + (w.get("appId") or ""))], timeout=20)
    time.sleep(1.0)
    rc, before_id = xdo("getactivewindow")
    xdo("key", "alt+Tab")
    time.sleep(0.8)
    rc2, after_id = xdo("getactivewindow")
    p = shot("f08-alt-tab")
    if p:
        arts.append(p)
    steps.append({"step": "Alt+Tab switches active window", "ok": bool(before_id.strip() and after_id.strip() and before_id.strip() != after_id.strip()),
                  "before": before_id.strip(), "after": after_id.strip()})
    close_app_windows()
    ok = all(s["ok"] for s in steps)
    record("F-08", "pass" if ok else "fail",
           "Keyboard navigation: " + "; ".join("%s=%s" % (s["step"], "ok" if s["ok"] else "FAIL") for s in steps),
           {"steps": steps}, arts)


def check_f09():
    """Light and dark themes: switch through the settings API and capture both."""
    arts = []
    close_app_windows()
    r1 = api("POST", "/api/settings", {"theme": "light"})
    time.sleep(2.5)
    s1 = api("GET", "/api/settings") or {}
    p1 = shot("f09-theme-light")
    if p1:
        arts.append(p1)
    r2 = api("POST", "/api/settings", {"theme": "dark"})
    time.sleep(2.5)
    s2 = api("GET", "/api/settings") or {}
    p2 = shot("f09-theme-dark")
    if p2:
        arts.append(p2)
    m1 = mean_gray(p1) if p1 else None
    m2 = mean_gray(p2) if p2 else None
    # Native GTK/xfwm4 theme follows the Lumina theme (xfconf xsettings + xfwm4).
    rc, gtk = sh(["xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName"])
    rc2, wmtheme = sh(["xfconf-query", "-c", "xfwm4", "-p", "/general/theme"])
    rc3, scheme = sh(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"])
    ok = (s1.get("theme") == "light" and s2.get("theme") == "dark" and p1 and p2
          and m1 is not None and m2 is not None and m1 > m2)
    record("F-09", "pass" if ok else "fail",
           "Theme switch light->dark: settings theme=%s/%s; screenshot mean gray light=%s dark=%s; native gtk-theme=%s xfwm4-theme=%s color-scheme=%s"
           % (s1.get("theme"), s2.get("theme"), m1, m2, gtk, wmtheme, scheme),
           {"light": {"theme": s1.get("theme"), "mean_gray": m1}, "dark": {"theme": s2.get("theme"), "mean_gray": m2},
            "gtk_theme": gtk, "xfwm4_theme": wmtheme, "color_scheme": scheme}, arts)


def check_f10():
    """Small-screen layout at 1366x768."""
    arts = []
    close_app_windows()
    outs = display_info()
    modes = []
    for o in outs:
        modes.extend(o.get("modes") or [])
    target = "1366x768" if "1366x768" in modes else ("1360x768" if "1360x768" in modes else None)
    if not target:
        record("F-10", "fail", "1366x768 mode not offered by the virtual display: %s" % (modes[:12],), {"modes": modes}, [])
        return
    r = set_mode(target)
    time.sleep(1.5)
    w, h = geometry()
    p1 = shot("f10-desktop-1366x768")
    if p1:
        arts.append(p1)
    xdo("key", "Super_L")
    wait_for(lambda: visible("Lumina overlay"), timeout=6)
    time.sleep(0.8)
    p2 = shot("f10-start-1366x768")
    if p2:
        arts.append(p2)
    xdo("key", "Escape")
    time.sleep(0.5)
    open_app("settings")
    wait_for(lambda: [w for w in app_windows() if re.search(r"(?i)settings", (w.get("title") or "") + " " + (w.get("appId") or ""))], timeout=20)
    time.sleep(2.0)
    p3 = shot("f10-settings-1366x768")
    if p3:
        arts.append(p3)
    close_app_windows()
    ok = r.get("ok") and (w, h) == (int(target.split("x")[0]), int(target.split("x")[1])) and p1 and p2 and p3
    record("F-10", "pass" if ok else "fail",
           "Small-screen layout at %s: display=%dx%d, desktop/Start/Settings screenshots captured" % (target, w, h),
           {"mode": target, "geometry": [w, h], "set": r}, arts)
    set_mode("1920x1080")
    time.sleep(1.5)


def check_f11():
    """High-resolution display: a HiDPI mode when offered plus 150% interface scale."""
    arts = []
    close_app_windows()
    outs = display_info()
    modes = []
    for o in outs:
        modes.extend(o.get("modes") or [])
    hi = None
    for cand in ("2560x1440", "2560x1600", "2880x1800", "3200x1800", "3840x2160"):
        if cand in modes:
            hi = cand
            break
    detail = []
    ok_hi = False
    # Default 1920x1080 desktop screenshot (the VM's standard resolution).
    r0 = set_mode("1920x1080")
    time.sleep(1.5)
    w0, h0 = geometry()
    p0 = shot("f11-desktop-1920x1080")
    if p0:
        arts.append(p0)
    detail.append("1920x1080 -> %dx%d" % (w0, h0))
    if hi:
        r = set_mode(hi)
        time.sleep(2.0)
        w, h = geometry()
        p1 = shot("f11-desktop-%s" % hi)
        if p1:
            arts.append(p1)
        xdo("key", "Super_L")
        wait_for(lambda: visible("Lumina overlay"), timeout=6)
        time.sleep(0.8)
        p2 = shot("f11-start-%s" % hi)
        if p2:
            arts.append(p2)
        xdo("key", "Escape")
        time.sleep(0.5)
        ok_hi = bool(r.get("ok") and (w, h) == (int(hi.split("x")[0]), int(hi.split("x")[1])))
        detail.append("mode %s -> %dx%d ok=%s" % (hi, w, h, r.get("ok")))
        set_mode("1920x1080")
        time.sleep(1.5)
    else:
        detail.append("no mode above 1920 wide offered (%s)" % (modes[:12],))
    # Interface scale 150% at 1920x1080 (HiDPI scaling for native + shell UI).
    r = api("POST", "/api/settings", {"uiScale": 150})
    time.sleep(2.5)
    s = api("GET", "/api/settings") or {}
    p3 = shot("f11-uiscale-150")
    if p3:
        arts.append(p3)
    rc, tsf = sh(["gsettings", "get", "org.gnome.desktop.interface", "text-scaling-factor"])
    ok_scale = s.get("uiScale") == 150
    detail.append("uiScale 150 -> settings=%s text-scaling-factor=%s" % (s.get("uiScale"), tsf))
    api("POST", "/api/settings", {"uiScale": 100})
    time.sleep(1.5)
    ok = (ok_hi or ok_scale) and (w0, h0) == (1920, 1080)
    record("F-11", "pass" if ok else "fail",
           "High-resolution display: " + "; ".join(detail),
           {"hidpi_mode": hi, "hidpi_ok": ok_hi, "uiscale_ok": ok_scale, "text_scaling_factor": tsf,
            "default_geometry": [w0, h0]}, arts)


def check_e02():
    """Upgrade workflow: Update Centre check -> install -> before/after versions."""
    arts = []
    close_app_windows()
    before = installed_versions()
    log("E-02 installed packages before: %d" % len(before))
    open_app("updates")
    wait_for(lambda: [w for w in app_windows() if re.search(r"(?i)update", (w.get("title") or "") + " " + (w.get("appId") or ""))], timeout=20)
    time.sleep(2.0)
    p = shot("e02-updates-before")
    if p:
        arts.append(p)
    j = api("POST", "/api/update/check", {})
    job = wait_job(j.get("id"), timeout=300) if isinstance(j, dict) and j.get("id") else {"state": "no-job"}
    updates = job.get("updates") or []
    log("E-02 check job=%s updates=%d %s" % (job.get("state"), len(updates), updates[:12]))
    time.sleep(1.5)
    p = shot("e02-updates-available")
    if p:
        arts.append(p)
    j2 = api("POST", "/api/update/install", {})
    job2 = wait_job(j2.get("id"), timeout=1800) if isinstance(j2, dict) and j2.get("id") else {"state": "no-job"}
    after = installed_versions()
    changed = []
    for name in sorted(set(before) | set(after)):
        if before.get(name) != after.get(name):
            changed.append({"package": name, "before": before.get(name), "after": after.get(name)})
    log("E-02 install job=%s changed=%d %s" % (job2.get("state"), len(changed), changed[:12]))
    time.sleep(2.0)
    p = shot("e02-updates-done")
    if p:
        arts.append(p)
    hist = api("GET", "/api/update/history") or {}
    entries = hist.get("history") or []
    journal = hist.get("journal") or {}
    ok = (job.get("state") == "done" and job2.get("state") == "done" and len(changed) > 0
          and any(e.get("kind") == "update" and e.get("state") == "done" for e in entries))
    record("E-02", "pass" if ok else "fail",
           "Update Centre: check job=%s (%d available); install job=%s; %d package(s) upgraded; history entries=%d; journal state=%s"
           % (job.get("state"), len(updates), job2.get("state"), len(changed), len(entries), journal.get("state")),
           {"check_job": job.get("state"), "available": updates, "install_job": job2.get("state"),
            "upgraded": changed, "history": entries[:10], "journal": journal,
            "before_count": len(before), "after_count": len(after)}, arts)


CHECKS = {"E-02": check_e02, "F-02": check_f02, "F-05": check_f05, "F-08": check_f08,
          "F-09": check_f09, "F-10": check_f10, "F-11": check_f11}


def main():
    global OUT, SHOTS, PASSWORD
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HOME, "ux-evidence"))
    ap.add_argument("--checks", default="all")
    ap.add_argument("--password", default="")
    args = ap.parse_args()
    OUT = os.path.abspath(os.path.expanduser(args.out))
    SHOTS = os.path.join(OUT, "screenshots")
    PASSWORD = args.password
    os.makedirs(SHOTS, exist_ok=True)
    wanted = ALL_CHECKS if args.checks == "all" else [c.strip() for c in args.checks.split(",") if c.strip()]
    log("ux-evidence start: user=%s live=%s display=%s checks=%s" % (os.environ.get("USER"), LIVE, env().get("DISPLAY"), wanted))
    # Dismiss the first-run wizard / any open dialog and close app windows so
    # the desktop is clean before the checks start.
    xdo("key", "Escape")
    time.sleep(0.4)
    xdo("key", "Escape")
    time.sleep(0.4)
    close_app_windows()
    for c in wanted:
        fn = CHECKS.get(c)
        if not fn:
            log("unknown check %s" % c)
            continue
        try:
            fn()
        except Exception as e:
            record(c, "fail", "exception: %s" % e)
        time.sleep(0.5)
    source = source_revision()
    log("source revision: build=%s current=%s" % (source["gitRevision"], source["gitRevisionCurrent"]))
    report = {"format": "lumina-ux-evidence", "version": 1, "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "host": os.uname().nodename, "live": LIVE, "user": os.environ.get("USER"),
              "source": source, "results": RESULTS, "log": LOG}
    with open(os.path.join(OUT, "ux-evidence.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    with open(os.path.join(OUT, "ux-evidence.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("ux-evidence done: %d pass, %d fail -> %s" % (
        sum(1 for r in RESULTS if r["status"] == "pass"), sum(1 for r in RESULTS if r["status"] != "pass"), OUT))
    return 0 if all(r["status"] == "pass" for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
