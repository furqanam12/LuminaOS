"""Screenshot a LuminaOS shell surface through the static harness."""
import os, re, shutil, subprocess, sys, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", ".tmp-shots")
PORT = int(os.environ.get("UI_SHOT_PORT", "7801"))
HTTP_TIMEOUT = 10
NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def find_chrome():
    """Locate a Chrome/Chromium binary on this machine (env override first)."""
    candidates = [
        os.environ.get("UI_SHOT_CHROME"),
        os.environ.get("CHROME"),
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        shutil.which("chrome"),
        shutil.which("msedge"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


CHROME = find_chrome()


def arm(open_=None, theme="dark", events=None, act=None):
    q = {}
    if open_:
        q["open"] = open_
    q["theme"] = theme
    if events:
        import json
        q["events"] = json.dumps(events)
    if act:
        q["act"] = act
    url = "http://127.0.0.1:%d/_ctl?%s" % (PORT, urllib.parse.urlencode(q))
    with _OPENER.open(url, timeout=HTTP_TIMEOUT) as resp:
        resp.read()


def shot(page, name, open_=None, theme="dark", w=1920, h=1080, wait=2600, events=None, act=None):
    if not NAME_RE.match(name) or name in (".", ".."):
        raise ValueError("invalid screenshot name: %r" % name)
    if not CHROME:
        print("ui-shot: Chrome/Chromium not found (set UI_SHOT_CHROME)", file=sys.stderr)
        return False
    os.makedirs(OUT, exist_ok=True)
    arm(open_, theme, events, act)
    url = "http://127.0.0.1:%d/ui/%s" % (PORT, urllib.parse.quote(page, safe="/"))
    out = os.path.join(OUT, name + ".png")
    if os.path.exists(out):
        os.remove(out)
    prof = os.path.join(OUT, "prof-" + name)
    cmd = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
           "--force-device-scale-factor=1", "--window-size=%d,%d" % (w, h),
           "--user-data-dir=" + prof,
           "--virtual-time-budget=%d" % max(2500, wait),
           "--screenshot=" + out, url]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    except (subprocess.TimeoutExpired, OSError) as e:
        print("FAIL " + out + " (" + str(e) + ")")
        return False
    ok = os.path.exists(out)
    print(("OK  " if ok else "FAIL") + " " + out)
    return ok


if __name__ == "__main__":
    args = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    ok = shot(args.get("page", "overlay.html"), args.get("name", "shot"),
              args.get("open"), args.get("theme", "dark"),
              int(args.get("w", 1920)), int(args.get("h", 1080)), int(args.get("wait", 2600)),
              act=args.get("act"))
    sys.exit(0 if ok else 1)
