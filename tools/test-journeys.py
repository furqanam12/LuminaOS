#!/usr/bin/env python3
"""Full user-journey harness (Master Plan section 44).

A journey passes only when every step works on a real image, through real
sessions and across a reboot. This harness verifies which steps are backed by
source contracts and marks every reboot/hardware/boot step as runtime-pending.
It never reports a source check as a runtime pass.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    try:
        return (ROOT / rel).read_text(encoding="utf-8")
    except OSError:
        return ""


def has_any(rel, *needles):
    text = _read(rel)
    return all(n in text for n in needles) if needles else bool(text)


def contract(fn, evidence):
    return (fn, evidence)


def runtime_pending(evidence="Requires a freshly built ISO and real hardware/session"):
    return (lambda: False, evidence)


JOURNEYS = [
    {
        "id": 1, "title": "First-time user",
        "steps": [
            ("Boot ISO", runtime_pending("Live ISO boot on a Debian build host")),
            ("Open Welcome", contract(lambda: has_any("src/ui/apps/welcome.html", "Welcome"), "src/ui/apps/welcome.html")),
            ("Select language (English / Urdu)", contract(lambda: has_any("src/ui/apps/settings.html", "s.language === 'ur'") and has_any("src/data/i18n/ur.json", "خوش آمدید"), "src/ui/apps/settings.html + src/data/i18n/ur.json")),
            ("Connect to network", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/net"'), "api.py /api/net")),
            ("Open Files", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/fs/list"'), "api.py /api/fs/list")),
            ("Launch Settings", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/app/open"'), "api.py /api/app/open")),
            ("Change theme", contract(lambda: has_any("src/lib/lumina/api.py", "def apply_native_theme"), "api.py apply_native_theme")),
            ("Install a supported application", contract(lambda: has_any("src/lib/lumina/api.py", "def store_install"), "api.py store_install via lumina-pkg")),
            ("Open the application", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/launch"'), "api.py /api/launch")),
            ("Shut down normally", contract(lambda: has_any("src/lib/lumina/api.py", 'a == "shutdown"'), "api.py /api/power shutdown")),
        ],
    },
    {
        "id": 2, "title": "Installed daily-use system",
        "steps": [
            ("Install onto a disposable test disk", runtime_pending("Calamares installation on test hardware")),
            ("Remove installation media", runtime_pending("Physical/VM media removal")),
            ("Reboot", runtime_pending("Reboot into installed disk")),
            ("Sign in with the new account", contract(lambda: has_any("src/lib/lumina/api.py", "def real_session_lock") and has_any("system/usr/share/polkit-1/rules.d/49-lumina.rules", "subject.active"), "LightDM + polkit + per-session API token")),
            ("Create a document", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/fs/write"'), "api.py /api/fs/write")),
            ("Save it", contract(lambda: has_any("src/lib/lumina/api.py", "def write_json"), "api.py atomic write_json")),
            ("Restart", runtime_pending("Restart with unsaved/saved state")),
            ("Confirm the document remains available", runtime_pending("Runtime persistence check after reboot")),
            ("Confirm personal settings persist", contract(lambda: has_any("src/lib/lumina/api.py", "SETTINGS_FILE") and has_any("src/lib/lumina/api.py", "def _record_revision"), "settings.json + revisions")),
            ("Confirm live-session defaults are absent", contract(lambda: has_any("src/lib/lumina/live_policy.py", "def check_installed_root") and has_any("src/libexec/lumina-live-cleanup", "remove_path /etc/lightdm/lightdm.conf.d/55-lumina-live.conf"), "live_policy.py + lumina-live-cleanup")),
        ],
    },
    {
        "id": 3, "title": "Student workflow",
        "steps": [
            ("Download a PDF", runtime_pending("Browser/network download")),
            ("Open it", contract(lambda: has_any("system/etc/xdg/mimeapps.list", "application/pdf"), "mimeapps.list PDF association")),
            ("Create notes", contract(lambda: has_any("src/ui/apps/notepad.html", "scheduleDraft"), "notepad.html draft autosave")),
            ("Save a document", contract(lambda: has_any("src/ui/apps/notepad.html", "async function save"), "notepad.html save")),
            ("Use Calculator", contract(lambda: has_any("src/ui/apps/calculator.html", "calculate"), "calculator.html")),
            ("Organize files", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/fs/copy"'), "api.py /api/fs/copy")),
            ("Connect a USB drive", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/fs/places"'), "api.py /api/fs/places (udisks2)")),
            ("Copy the assignment", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/fs/copy"'), "api.py /api/fs/copy")),
            ("Safely eject the drive", runtime_pending("Runtime udisks2 eject on physical USB")),
            ("Resume the work after reboot", runtime_pending("Runtime draft/session recovery after reboot")),
        ],
    },
    {
        "id": 4, "title": "Performance profile",
        "steps": [
            ("Select Balanced", contract(lambda: has_any("src/lib/lumina/api.py", '"balanced": {'), "PERFORMANCE_PRESETS balanced")),
            ("Enable accessibility reduced motion", contract(lambda: has_any("src/lib/lumina/api.py", '"motionLevel" in patch'), "performance_patch motionLevel validation")),
            ("Select Low-power", contract(lambda: has_any("src/lib/lumina/api.py", '"powerMotionCap": "subtle"'), "PERFORMANCE_PRESETS low-power")),
            ("Restart the session", runtime_pending("Session restart on booted system")),
            ("Confirm effective settings", contract(lambda: has_any("src/lib/lumina/api.py", "def _effective_motion") and has_any("src/lib/lumina/api.py", '"/api/settings/state"'), "_effective_motion + /api/settings/state")),
            ("Return to Balanced", contract(lambda: has_any("src/lib/lumina/api.py", '"powerMotionCap": "full"'), "balanced powerMotionCap")),
            ("Confirm accessibility preferences remain respected", contract(lambda: has_any("tools/test-performance.py", "test_accessibility_motion_survives_power_profiles"), "test_accessibility_motion_survives_power_profiles")),
            ("Verify standard desktop operation", runtime_pending("Visual/interaction check on real display")),
        ],
    },
    {
        "id": 5, "title": "Update recovery",
        "steps": [
            ("Establish a known working test installation", runtime_pending("Clean installed ISO")),
            ("Apply a controlled test update", contract(lambda: has_any("src/lib/lumina/api.py", "def updates_install"), "api.py updates_install journal")),
            ("Verify application compatibility", runtime_pending("Runtime app launch verification after update")),
            ("Validate recovery from a simulated interrupted update", contract(lambda: has_any("src/lib/lumina/api.py", "def update_recovery_needed") and has_any("src/ui/apps/updates.html", '"/api/update/recover"'), "update journal + repair UI")),
            ("Confirm package consistency", contract(lambda: has_any("src/libexec/lumina-pkg", "dpkg --configure -a"), "lumina-pkg recover")),
            ("Reboot", runtime_pending("Reboot after repair")),
            ("Confirm user data remains intact", runtime_pending("Runtime personal-data verification")),
        ],
    },
    {
        "id": 6, "title": "Laptop workflow",
        "steps": [
            ("Connect Wi-Fi", contract(lambda: has_any("src/lib/lumina/api.py", "NetworkManager"), "NetworkManager integration")),
            ("Open several applications", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/app/open"'), "api.py /api/app/open")),
            ("Connect an external display", contract(lambda: has_any("src/lib/lumina/api.py", '"display" in b'), "api.py /api/display")),
            ("Disconnect AC power", contract(lambda: has_any("src/lib/lumina/api.py", "battery_saving"), "lifecycle.py battery_saving state")),
            ("Close the lid", contract(lambda: has_any("src/bin/lumina-session", "xss-lock --transfer-sleep-lock -- lumina-ctl lock"), "lumina-session xss-lock + light-locker")),
            ("Resume", runtime_pending("Physical lid suspend/resume")),
            ("Change display configuration", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/display"'), "api.py /api/display")),
            ("Reconnect Wi-Fi", runtime_pending("Physical Wi-Fi reconnection")),
            ("Verify audio", contract(lambda: has_any("src/lib/lumina/api.py", "pactl"), "api.py audio output switching")),
            ("Confirm unsaved work remains available", contract(lambda: has_any("src/lib/lumina/api.py", '"/api/drafts"') and has_any("src/ui/apps/notepad.html", "checkDrafts"), "drafts API + Notepad recovery")),
        ],
    },
]


def report():
    out = []
    for j in JOURNEYS:
        steps = []
        for n, (desc, (fn, evidence)) in enumerate(j["steps"], 1):
            ok = bool(fn())
            steps.append({"step": n, "description": desc,
                          "status": "source-verified" if ok else "runtime-pending",
                          "evidence": evidence})
        pending = [s["step"] for s in steps if s["status"] != "source-verified"]
        out.append({
            "id": j["id"], "title": j["title"],
            "status": "runtime-pending" if pending else "source-verified",
            "steps": steps, "pendingStepNumbers": pending,
        })
    return {
        "ok": True,
        "format": "lumina-journey-report",
        "version": 1,
        "journeys": out,
        "note": ("A journey passes only when every step works on a real image, through real "
                 "sessions and across a reboot. 'source-verified' steps are NOT runtime passes; "
                 "any pending step keeps the whole journey runtime-pending."),
    }


def main():
    ap = argparse.ArgumentParser(description="LuminaOS user-journey harness")
    ap.add_argument("--json", dest="json_out", default=None)
    args = ap.parse_args()
    r = report()
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(r, f, indent=1)
        print("Journey report written:", args.json_out)
    for j in r["journeys"]:
        v = sum(1 for s in j["steps"] if s["status"] == "source-verified")
        print("Journey %d — %s: %d/%d source-verified, status=%s" % (
            j["id"], j["title"], v, len(j["steps"]), j["status"]))
    print("Note:", r["note"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
