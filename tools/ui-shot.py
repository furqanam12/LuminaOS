"""Screenshot a LuminaOS shell surface through the static harness."""
import os, subprocess, sys, time, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", ".tmp-shots")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 7801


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
    urllib.request.urlopen("http://127.0.0.1:%d/_ctl?%s" % (PORT, urllib.parse.urlencode(q))).read()


def shot(page, name, open_=None, theme="dark", w=1920, h=1080, wait=2600, events=None, act=None):
    os.makedirs(OUT, exist_ok=True)
    arm(open_, theme, events, act)
    url = "http://127.0.0.1:%d/ui/%s" % (PORT, page)
    out = os.path.join(OUT, name + ".png")
    if os.path.exists(out):
        os.remove(out)
    prof = os.path.join(HERE, "..", ".tmp-shots", "prof-" + name)
    cmd = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
           "--force-device-scale-factor=1", "--window-size=%d,%d" % (w, h),
           "--user-data-dir=" + prof,
           "--virtual-time-budget=%d" % max(2500, wait),
           "--screenshot=" + out, url]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    print(("OK  " if os.path.exists(out) else "FAIL") + " " + out)


if __name__ == "__main__":
    args = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    shot(args.get("page", "overlay.html"), args.get("name", "shot"),
         args.get("open"), args.get("theme", "dark"),
         int(args.get("w", 1920)), int(args.get("h", 1080)), int(args.get("wait", 2600)),
         act=args.get("act"))
