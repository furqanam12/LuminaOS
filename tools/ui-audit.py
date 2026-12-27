#!/usr/bin/env python3
"""Runtime audit for LuminaOS shell surfaces through the static harness.

Opens each surface in headless Chrome, lets its entrance settle, then reads
computed layout, visibility, feature-specific state and uncaught JS errors from
the page itself.  This is a smoke test for the motion work, not a pixel-diff
replacement.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

PORT = int(os.environ.get("UI_AUDIT_PORT", "7801"))
HTTP_TIMEOUT = 10
BASE = "http://127.0.0.1:%d" % PORT
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".tmp-shots")
PROFILE = os.path.join(OUT, "audit-profile")


def find_chrome():
    """Locate a Chrome/Chromium binary on this machine (env override first)."""
    candidates = [
        os.environ.get("UI_AUDIT_CHROME"),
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

CASES = [
    dict(name="overlay/start", page="overlay.html", pre="open('start');", target="start"),
    dict(name="overlay/cc", page="overlay.html", pre="open('cc');", target="cc"),
    dict(name="overlay/notifications", page="overlay.html", pre="open('notifications');", target="nc"),
    dict(name="overlay/launchpad", page="overlay.html", pre="open('launchpad');", target="launchpad"),
    dict(name="overlay/search", page="overlay.html", pre="open('search');", target="search"),
    dict(name="overlay/command", page="overlay.html", pre="open('command');", target="command"),
    dict(name="overlay/power", page="overlay.html", pre="open('power');", target="power"),
    dict(name="overlay/start/light", page="overlay.html", pre="open('start');", target="start", theme="light"),
    dict(name="overlay/start/subtle", page="overlay.html", pre="Lumina.settings=Object.assign({},Lumina.settings,{motionLevel:'subtle',reduceMotion:true});Lumina.applySettings();open('start');", target="start"),
    dict(name="taskview", page="taskview.html", pre="", target="main", wait=900,
         extra="({tw:document.querySelectorAll('.tw').length,title:document.title})"),
    dict(name="desktop", page="desktop.html", pre="", target="main", wait=2600,
         extra="({icons:document.querySelectorAll('.di').length,boot:!!document.getElementById('boot'),wall:document.querySelectorAll('.wall.on').length})"),
    dict(name="dock", page="dock.html", pre="", target="dock", wait=1000,
         extra="({icons:document.querySelectorAll('#dock .it').length,bell:!!document.getElementById('bell')})"),
    dict(name="topbar/quick", page="topbar.html", pre="", target="bar", wait=500,
         extra="({gear:!!document.getElementById('qs-btn'),panel:!!document.getElementById('qs-panel'),tray:!!document.getElementById('tray')})"),
    dict(name="toasts", page="toasts.html", target="stack", wait=800,
         pre="show({app:'Snip',title:'Screenshot saved',body:'Saved to Pictures'});show({app:'Store',title:'Updates ready',body:'Three apps'});",
         extra="({toasts:document.querySelectorAll('.toast').length,tops:[...document.querySelectorAll('.toast')].map(e=>Math.round(e.getBoundingClientRect().top))})"),
    dict(name="settings/performance", page="apps/settings.html", pre="go('performance');", target="main", wait=1300,
         extra="({motion:document.getElementById('perf-motion')&&document.getElementById('perf-motion').value,dockDisabled:document.getElementById('perf-dock')&&document.getElementById('perf-dock').disabled,rows:document.querySelectorAll('#main .row').length})"),
    dict(name="settings/storage", page="apps/settings.html", pre="go('storage');", target="main", wait=1300,
         extra="({snapCreate:!!document.getElementById('snapcreate'),snapRows:document.querySelectorAll('[data-snapdel]').length})"),
    dict(name="settings/accessibility", page="apps/settings.html", pre="go('accessibility');", target="main", wait=1300,
         extra="({sr:!!document.getElementById('sr'),srChecked:document.getElementById('sr')&&document.getElementById('sr').checked})"),
    dict(name="settings/printers", page="apps/settings.html", pre="go('printers');", target="main", wait=1300,
         extra="({defBtns:document.querySelectorAll('[data-prdef]').length,delBtns:document.querySelectorAll('[data-prdel]').length,find:!!document.getElementById('pfind')})"),
    dict(name="settings/bluetooth", page="apps/settings.html", pre="go('bluetooth');", target="main", wait=1300,
         extra="({devs:document.querySelectorAll('[data-btact]').length,scan:!!document.getElementById('btscan'),radio:!!document.getElementById('bt')})"),
    dict(name="settings/sound", page="apps/settings.html", pre="go('sound');", target="main", wait=1300,
         extra="({devices:document.querySelectorAll('#out-dev option').length,sel:document.getElementById('out-dev')&&document.getElementById('out-dev').value})"),
    dict(name="settings/users", page="apps/settings.html", pre="go('users');", target="main", wait=1300,
         extra="({rows:document.querySelectorAll('[data-usrpw]').length,dels:document.querySelectorAll('[data-usrdel]').length,full:!!document.getElementById('ufull'),pass:!!document.getElementById('upass')})"),
    dict(name="dock/hover", page="dock.html", target="dock", wait=600,
         pre="var d=document.getElementById('dock');d.dispatchEvent(new MouseEvent('mouseenter'));d.dispatchEvent(new MouseEvent('mousemove',{clientX:innerWidth/2,clientY:innerHeight-40,bubbles:true}));",
         extra="({ks:[...document.querySelectorAll('#dock .it')].map(e=>e.style.getPropertyValue('--k')),icons:document.querySelectorAll('#dock .it').length})"),
    dict(name="toasts/swipe", page="toasts.html", target="stack", wait=900,
         pre="show({app:'Snip',title:'Screenshot saved',body:'Saved'});setTimeout(function(){var t=document.querySelector('.toast');var r=t.getBoundingClientRect();['pointerdown','pointermove','pointerup'].forEach(function(ev,i){t.dispatchEvent(new PointerEvent(ev,{bubbles:true,button:0,pointerId:1,clientX:r.right-10+(i?220:0),clientY:r.top+20}));});},200);",
         extra="({toasts:document.querySelectorAll('.toast').length})"),
    dict(name="toasts/queue", page="toasts.html", target="stack", wait=1100,
         pre="for(var i=0;i<6;i++)show({app:'App',title:'Toast '+i,body:'body'});",
         extra="({toasts:document.querySelectorAll('.toast').length})"),
    dict(name="window/minimize-restore", page="apps/files.html", target="win", wait=1500,
         pre="setTimeout(function(){LWin.minimize();setTimeout(function(){L.emit('restored');},500);},100);",
         extra="({state:LWin&&LWin.state,min:!!(LWin&&LWin.minimizing),op:getComputedStyle(document.getElementById('win')).opacity})"),
    dict(name="overlay/start/os-reduced", page="overlay.html", pre="open('start');", target="start", theme="dark",
         flags=["--force-prefers-reduced-motion"],
         extra="({buttonTransition:getComputedStyle(document.querySelector('.btn')).transitionDuration})"),
    dict(name="app/calculator", page="apps/calculator.html", target="main", wait=900,
         extra="({keys:document.querySelectorAll('.k').length})"),
    dict(name="app/notepad", page="apps/notepad.html", target="main", wait=900,
         extra="({editor:!!document.getElementById('ed'),tabs:document.querySelectorAll('.tab').length})"),
    dict(name="app/photos", page="apps/photos.html", target="main", wait=1200,
         extra="({view:!!document.querySelector('.view'),thumbs:document.querySelectorAll('.grid div').length})"),
    dict(name="app/store", page="apps/store.html", target="main", wait=1500,
         extra="({cards:document.querySelectorAll('.ac').length,slides:document.querySelectorAll('.slide').length})"),
    dict(name="app/taskmgr", page="apps/taskmgr.html", target="main", wait=1500,
         extra="({items:document.querySelectorAll('.pitem').length,perf:!!document.querySelector('.perf')})"),
    dict(name="app/welcome", page="apps/welcome.html", target="main", wait=900,
         extra="({slides:document.querySelectorAll('.slide,.step').length})"),
    dict(name="app/setup", page="apps/setup.html", target="main", wait=900, extra="null"),
    dict(name="app/compat", page="apps/compat.html", target="main", wait=900,
         extra="({androidOpen:!!document.getElementById('androidopen'),status:document.querySelectorAll('.status').length})"),
    dict(name="app/check", page="apps/check.html", target="main", wait=1000,
         extra="({pct:document.getElementById('pct')&&document.getElementById('pct').textContent,items:document.querySelectorAll('.item').length,tabs:document.querySelectorAll('.tab').length,warn:document.querySelectorAll('.item.warn').length})"),
    dict(name="app/snip", page="apps/snip.html", target="main", wait=900,
         extra="({shot:!!document.querySelector('.shot')})"),
    dict(name="app/about", page="apps/about.html", target="main", wait=900,
         extra="({logo:!!document.querySelector('.logo')})"),
    dict(name="perf/overlay", page="perf.html", target="card", wait=1200,
         extra="({fps:!!document.getElementById('fps'),card:!!document.getElementById('card')})"),
]


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def arm(act, theme="dark"):
    url = BASE + "/_ctl?" + urllib.parse.urlencode({"act": act, "theme": theme})
    with _OPENER.open(url, timeout=HTTP_TIMEOUT) as resp:
        resp.read()


def audit(case):
    if not CHROME:
        return {"case": case["name"], "ERROR": "Chrome/Chromium not found (set UI_AUDIT_CHROME)"}
    target = case.get("target", "main")
    extra = case.get("extra", "null")
    pre = case.get("pre", "")
    collect = ("""
      var e=document.getElementById(%r);
      var r=e?e.getBoundingClientRect():null, cs=e?getComputedStyle(e):null;
      var extra=null; try { extra=%s; } catch (x) { extra={error:String(x)}; }
      var out={case:%s,page:location.pathname,cls:e?e.className:null,
        rect:r?[Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]:null,
        opacity:cs?cs.opacity:null, visibility:cs?cs.visibility:null,
        transform:cs?cs.transform:null,
        body:[document.body.scrollWidth,document.body.clientWidth,document.body.scrollHeight,document.body.clientHeight],
        hidden:document.hidden, htmlClass:document.documentElement.className,
        active:document.activeElement&&(document.activeElement.id||document.activeElement.tagName),
        errors:(window.__uiErrors||[]).slice(0,8), extra:extra};
      document.title='DIAG '+JSON.stringify(out);
    """ % (target, extra, json.dumps(case["name"])))
    act = "setTimeout(function(){%s setTimeout(function(){%s},%d)},0)" % (pre, collect, case.get("wait", 700))
    arm(act, case.get("theme", "dark"))
    os.makedirs(OUT, exist_ok=True)
    cmd = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-proxy-server",
           "--window-size=1920,1080", "--force-device-scale-factor=1",
           "--user-data-dir=" + PROFILE, "--virtual-time-budget=9000", "--dump-dom",
           BASE + "/ui/" + case["page"]] + case.get("flags", [])
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {"case": case["name"], "ERROR": "chrome timed out"}
    except OSError as e:
        return {"case": case["name"], "ERROR": "chrome failed to start: %s" % e}
    text = p.stdout.decode("utf-8", "replace")
    m = re.search(r"<title>DIAG (\{.*?\})</title>", text, re.S)
    if not m:
        err = p.stderr.decode("utf-8", "replace").strip()[-300:]
        return {"case": case["name"], "ERROR": "no DIAG title", "tail": text[-300:], "stderr": err}
    return json.loads(m.group(1))


def main():
    if not CHROME:
        print("ui-audit: Chrome/Chromium not found (set UI_AUDIT_CHROME)", file=sys.stderr)
        return 2
    results = [audit(c) for c in CASES]
    for r in results:
        print(json.dumps(r, ensure_ascii=False))
    failed = [r for r in results if r.get("ERROR") or r.get("errors")]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
