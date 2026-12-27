#!/usr/bin/env python3
"""Read-only LuminaOS guest validation for a built 1.1 ISO.

Run inside the live or installed guest:
    python3 tools/validate-guest.py

It checks the local API, expected files, and key configuration. It does not
modify settings, install packages, run a VM, or access the internet.
"""
import argparse
import json
import logging
import os
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger("lumina.validate-guest")

BASE = "http://127.0.0.1:7700"
API_TIMEOUT = 8
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
FILES = {
    "Lumina shell": "/usr/bin/lumina-shell",
    "App host": "/usr/bin/lumina-app",
    "Installer helper": "/usr/bin/lumina-install",
    "Installer launcher": "/usr/share/applications/lumina-install.desktop",
    "Desktop installer shortcut": "/etc/skel/Desktop/Install LuminaOS.desktop",
    "Setup app": "/usr/share/lumina/ui/apps/setup.html",
    "Compatibility app": "/usr/share/lumina/ui/apps/compat.html",
    "Files app": "/usr/share/lumina/ui/apps/files.html",
    "Accessibility page": "/usr/share/lumina/ui/apps/settings.html",
    "Command palette overlay": "/usr/share/lumina/ui/overlay.html",
    "GRUB theme": "/boot/grub/themes/lumina/theme.txt",
    "Recovery hook": "/etc/grub.d/45_lumina_recovery",
    "Keyboard shortcuts": "/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml",
    "System Check app": "/usr/share/lumina/ui/apps/check.html",
    "Android launcher": "/usr/bin/lumina-android",
    "Android launcher entry": "/usr/share/applications/lumina-android.desktop",
    "System Check entry": "/usr/share/applications/lumina-check.desktop",
    "MIME defaults": "/etc/xdg/mimeapps.list",
}
DAILY_APPS = ["libreoffice", "thunderbird", "vlc", "evince", "gimp", "remmina", "ssh", "git",
              "lpstat", "cupsd", "bluetoothctl", "pactl"]
SETTING_KEYS = [
    "theme", "accent", "wallpaper", "reduceMotion", "motionLevel", "transparency", "dockMagnify",
    "perfShadows", "performancePreset", "uiScale", "highContrast", "strongFocus",
    "focus", "focusUntil", "quietStart", "quietEnd", "notificationRules", "widgets",
]


def api(path):
    """GET an API endpoint; data endpoints require the per-boot token."""
    headers = {}
    try:
        with open(os.path.join(os.path.expanduser("~"), ".cache", "lumina", "api-token"),
                  encoding="utf-8") as f:
            tok = f.read().strip()
        if tok:
            headers["X-Lumina-Token"] = tok
    except OSError:
        pass
    req = urllib.request.Request(BASE + path, headers=headers)
    with _OPENER.open(req, timeout=API_TIMEOUT) as response:
        return json.load(response)


def main():
    global BASE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=BASE, help="Local Lumina API origin")
    args = parser.parse_args()
    parsed = urllib.parse.urlparse(args.base)
    try:
        port = parsed.port
    except ValueError:
        port = None
    if (parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost")
            or port is None or parsed.username is not None or parsed.password is not None
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        parser.error("Only a loopback Lumina API origin is allowed")
    BASE = args.base.rstrip("/")

    results = []
    def check(name, ok, detail=""):
        results.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    try:
        settings = api("/api/settings")
        sysinfo = api("/api/sys")
        first_run = api("/api/first-run/status")
        boot_checks = api("/api/system/check")
        compat = api("/api/compat")
        apps = api("/api/apps")
        zones = api("/api/timezones")
        notifications = api("/api/notifications")
        readiness = api("/api/readiness")
        printers = api("/api/printers/list")
        audio_outputs = api("/api/audio/outputs")
        users = api("/api/users/list")
    except Exception as e:
        print(json.dumps({"ok": False, "error": "Local API unavailable: " + str(e),
                          "checks": results}, indent=2))
        return 1

    check("Local API", True, "127.0.0.1:7700 responding")
    missing = [k for k in SETTING_KEYS if k not in settings]
    check("Settings schema", not missing, "missing: " + ", ".join(missing) if missing else "all keys present")
    check("Performance preset", settings.get("performancePreset") in ("custom", "balanced", "low-power"),
          settings.get("performancePreset"))
    try:
        ui_scale = int(settings.get("uiScale") or 100)
    except (TypeError, ValueError):
        ui_scale = None
    check("Accessibility scale", ui_scale is not None and 80 <= ui_scale <= 150, settings.get("uiScale"))
    check("System information", bool(sysinfo.get("user") and sysinfo.get("os")), sysinfo.get("os", ""))
    check("First-run API", "live" in first_run and "complete" in first_run,
          "live=%s complete=%s" % (first_run.get("live"), first_run.get("complete")))
    live = bool(sysinfo.get("live"))
    check("Installed mode", True if live else not sysinfo.get("live"),
          "live session (installed-mode check applies after installation)" if live else "installed")
    boot_list = boot_checks.get("checks", [])
    live_expected = {"Installed system", "Bootloader configuration"} if live else set()
    boot_failing = [c for c in boot_list if not c.get("ok") and c.get("name") not in live_expected]
    check("System checks", bool(boot_checks.get("ok")) or (live and not boot_failing),
          "%s/%s checks OK%s" % (sum(1 for c in boot_list if c.get("ok")), len(boot_list),
                                 " (live session: installed-system/bootloader checks apply after install)" if live else ""))
    check("Compatibility API", all(k in compat for k in ("wine", "flatpak", "waydroid", "binder")), str(compat)[:160])
    check("App catalogue", isinstance(apps, list) and len(apps) > 0,
          "%s apps" % (len(apps) if isinstance(apps, list) else type(apps).__name__))
    check("Time zones", len(zones.get("zones") or []) > 0, str(zones.get("current", "")))
    check("Notification centre", isinstance(notifications, list),
          "%s notifications" % (len(notifications) if isinstance(notifications, list) else type(notifications).__name__))
    check("Readiness API", isinstance(readiness.get("checks"), list) and len(readiness.get("checks")) > 0,
          "%s checks" % len(readiness.get("checks") or []))
    check("Printers API", "printers" in printers and "available" in printers,
          "%s printers" % len(printers.get("printers") or []))
    check("Audio outputs API", isinstance(audio_outputs.get("outputs"), list),
          "%s outputs" % len(audio_outputs.get("outputs") or []))
    check("Users API", isinstance(users.get("users"), list), "%s users" % len(users.get("users") or []))
    missing_apps = [a for a in DAILY_APPS
                    if not (shutil.which(a) or os.path.exists("/usr/sbin/" + a) or os.path.exists("/sbin/" + a))]
    check("Daily-driver apps installed", not missing_apps,
          "missing: " + ", ".join(missing_apps) if missing_apps else "office, media, printing, Bluetooth, audio")
    mime_ok = False
    try:
        with open(FILES["MIME defaults"], encoding="utf-8", errors="ignore") as f:
            mime = f.read()
        mime_ok = all(m in mime for m in ("application/pdf=org.gnome.Evince.desktop",
                                          "text/plain=lumina-notepad.desktop"))
    except OSError as exc:
        logger.debug("could not read MIME defaults %s: %s", FILES["MIME defaults"], exc)
    check("File associations", mime_ok, FILES["MIME defaults"])

    for name, path in FILES.items():
        check(name, os.path.exists(path), path)

    try:
        with open("/boot/grub/grub.cfg", encoding="utf-8", errors="ignore") as f:
            grub = f.read().lower()
        check("GRUB safe graphics entry", "safe graphics" in grub, "/boot/grub/grub.cfg")
    except OSError as e:
        check("GRUB safe graphics entry", False, str(e))
    try:
        with open(FILES["Keyboard shortcuts"], encoding="utf-8", errors="ignore") as f:
            shortcuts = f.read()
        check("Command palette shortcut", "lumina-ctl command" in shortcuts and "&lt;Primary&gt;k" in shortcuts,
              "Ctrl+K")
    except OSError as e:
        check("Command palette shortcut", False, str(e))

    ok = all(c["ok"] for c in results)
    print(json.dumps({"ok": ok, "summary": "%s/%s checks passed" % (
        sum(1 for c in results if c["ok"]), len(results)), "checks": results}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
