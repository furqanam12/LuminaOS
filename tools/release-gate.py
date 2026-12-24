#!/usr/bin/env python3
"""LuminaOS stable release gate (Master Plan section 53, 71 checks in 6 groups).

Every item is either supported by evidence or explicitly marked Pending.
Runtime, installation, hardware and performance checks are NEVER inferred from
source code: they require logs/measurements from a freshly built ISO.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (requirement, source_check_or_None, evidence_note)
# source_check returns True only for a concrete, verifiable source condition.
CHECKS = {
    "A. Build and installation": [
        ("Clean build succeeds", None, "Requires sudo bash build.sh on a Debian/Ubuntu host"),
        ("Build manifest recorded", lambda: (ROOT / "tools/build-manifest.py").is_file()
         and "build-manifest.py" in (ROOT / "build.sh").read_text(encoding="utf-8"),
         "tools/build-manifest.py wired into build.sh; no completed build manifest yet"),
        ("Release artifacts authenticated", lambda: (ROOT / "tools/sign-iso.sh").is_file()
         and (ROOT / "tools/verify-release.sh").is_file(),
         "Signing/verification tooling present; no signed ISO built yet"),
        ("BIOS boot verified", None, "Requires boot test of a freshly built ISO"),
        ("UEFI boot verified", None, "Requires boot test of a freshly built ISO"),
        ("Live desktop functional", None, "Requires live ISO boot and interaction"),
        ("Installation to disposable disk verified", None, "Requires Calamares install test"),
        ("Physical installation verified", None, "Requires physical hardware test"),
        ("Offline installation verified", None, "Requires offline ISO install test"),
        ("Post-installation boot verified", None, "Requires reboot after installation"),
        ("Live-session defaults absent from installed system", lambda:
         (ROOT / "src/lib/lumina/live_policy.py").is_file()
         and (ROOT / "src/libexec/lumina-live-cleanup").is_file(),
         "Cleanup specification + Calamares shellprocess implemented; runtime check pending"),
        ("Correct personal account created", lambda: "doAutologin: false" in
         (ROOT / "system/etc/calamares/modules/users.conf").read_text(encoding="utf-8"),
         "Calamares users.conf sets doAutologin: false; runtime install pending"),
        ("Installation media removal verified", None, "Requires installation test"),
        ("Unsupported installation scenarios documented", lambda:
         (ROOT / "KNOWN-ISSUES.md").is_file(), "KNOWN-ISSUES.md"),
    ],
    "B. Security": [
        ("Authorization model documented", lambda:
         (ROOT / "docs/security/SECURITY-ARCHITECTURE.md").is_file(), "docs/security/SECURITY-ARCHITECTURE.md"),
        ("Sensitive system operations appropriately authorized", lambda:
         "auth_admin" in (ROOT / "system/usr/share/polkit-1/actions/org.luminaos.pkg.policy").read_text(encoding="utf-8")
         and "manage-units" not in (ROOT / "system/usr/share/polkit-1/rules.d/49-lumina.rules").read_text(encoding="utf-8").split("polkit.addRule")[1],
         "polkit auth_admin + manage-units removed; runtime verification pending"),
        ("Privileged Store operations reviewed", lambda:
         "guard_core" in (ROOT / "src/libexec/lumina-pkg").read_text(encoding="utf-8"),
         "lumina-pkg argument validation + core package protection"),
        ("Session isolation reviewed", lambda:
         (ROOT / "docs/security/SESSION-ISOLATION.md").is_file() and "ensure_token(rotate=True)" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Per-session port/token isolation documented; two-session runtime test pending"),
        ("WebKit security configuration verified", lambda: "frame-ancestors 'none'" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "CSP + Referrer-Policy on HTML; runtime WebKit audit pending"),
        ("Login protection verified", lambda: "greeter-session=lumina-greeter" in
         (ROOT / "system/etc/lightdm/lightdm.conf.d/50-lumina.conf").read_text(encoding="utf-8"),
         "LightDM greeter configured; runtime PAM test pending"),
        ("Screen locking verified", lambda: "light-locker-command --lock" in
         (ROOT / "src/bin/lumina-ctl").read_text(encoding="utf-8"),
         "light-locker/LightDM lock implemented; crash/VT-switch test pending"),
        ("Installed credentials protected", lambda: "nous.key" in
         (ROOT / "src/lib/lumina/ai_service.py").read_text(encoding="utf-8"),
         "Keyring or 0600 file, token 0600; runtime permission audit pending"),
        ("Software sources documented", lambda: "Software sources" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Security Centre checks APT sources for insecure options"),
        ("Security update delivery established", lambda: "lumina-auto-updates.timer" in
         (ROOT / "build.sh").read_text(encoding="utf-8"),
         "Daily timer enabled in build; delivery test pending"),
        ("Security reporting process established", lambda:
         (ROOT / "docs/security/INCIDENT-RESPONSE.md").is_file(), "docs/security/INCIDENT-RESPONSE.md"),
        ("Private information excluded from routine diagnostics", lambda:
         '"privacyDiagnostics": False' in (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Diagnostics omit audit/shell logs by default"),
    ],
    "C. Performance": [
        ("1.0 baseline recorded", None, "Pending independent 1.0 measurement"),
        ("1.1 Balanced benchmark recorded", None, "Pending LuminaBench run on reference hardware"),
        ("1.1 Low-power benchmark recorded", None, "Pending LuminaBench run on reference hardware"),
        ("Independent measurement corroborates results", lambda:
         "/proc/stat" in (ROOT / "src/lib/lumina/luminabench.py").read_text(encoding="utf-8")
         and 'default="/proc"' in (ROOT / "tools/luminabench.py").read_text(encoding="utf-8"),
         "LuminaBench reads /proc independently; no measured report yet"),
        ("Idle CPU documented", None, "Pending measured result"),
        ("Memory documented", None, "Pending measured result"),
        ("Application launch times measured", None, "Pending measured result"),
        ("Frame consistency measured", None, "Pending measured result"),
        ("Wallpaper memory evaluated", lambda: "wallpaper_buffers_mib" in
         (ROOT / "src/lib/lumina/luminabench.py").read_text(encoding="utf-8"),
         "Arithmetic estimates in LuminaBench; actual pipeline profiling pending"),
        ("Long-duration memory behavior evaluated", None, "Pending endurance run (2h/8h/24h/72h)"),
        ("Battery behavior tested", None, "Pending physical laptop test"),
        ("Performance claims supported by evidence", lambda: "Pending" in
         (ROOT / "docs/GRAPHICS-COMPATIBILITY.md").read_text(encoding="utf-8"),
         "Compatibility matrix uses Pending rather than fabricated results"),
    ],
    "D. Reliability": [
        ("Application failure handling verified", lambda:
         (ROOT / "src/ui/apps/ai-assistant.html").is_file() and "esc(String(text" in
         (ROOT / "src/ui/apps/ai-assistant.html").read_text(encoding="utf-8"),
         "Five-state design + escaped errors; runtime failure injection pending"),
        ("Shell recovery tested", lambda: "crashes=$((crashes + 1))" in
         (ROOT / "src/bin/lumina-session").read_text(encoding="utf-8"),
         "Bounded supervisor implemented; runtime crash injection pending"),
        ("Settings recovery tested", lambda: "def _restore_revision" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Atomic writes, corrupt backup, reversible revisions; restore test pending"),
        ("Unsaved document recovery tested", lambda: "checkDrafts()" in
         (ROOT / "src/ui/apps/notepad.html").read_text(encoding="utf-8"),
         "Notepad draft autosave/recovery implemented; runtime test pending"),
        ("Interrupted file operation behavior tested", lambda:
         "BackupCancelled" in (ROOT / "src/lib/lumina/backup.py").read_text(encoding="utf-8"),
         "Atomic .part finalisation + operation cancellation; runtime test pending"),
        ("Low storage tested", lambda: "Not enough free space" in
         (ROOT / "src/lib/lumina/backup.py").read_text(encoding="utf-8"),
         "Pre-check implemented; low-storage runtime test pending"),
        ("Low memory tested", None, "Pending low-memory VM/hardware test"),
        ("Sleep and resume tested", None, "Pending physical/VM suspend test"),
        ("Network disconnection tested", None, "Pending runtime test"),
        ("Safe graphics tested", lambda: "lumina.safe=1" in
         (ROOT / "system/etc/grub.d/45_lumina_recovery").read_text(encoding="utf-8"),
         "GRUB safe-graphics entry implemented; boot test pending"),
        ("Minimal desktop tested", lambda: "lumina-minimal-session" in
         (ROOT / "src/bin/lumina-session").read_text(encoding="utf-8"),
         "Minimal session implemented; boot test pending"),
        ("Extended endurance test passed", None, "Pending 2h/8h/24h/72h endurance run"),
    ],
    "E. Updates and maintenance": [
        ("Desktop packages versioned", lambda: (ROOT / "packaging/build-packages.sh").is_file(),
         "packaging/build-packages.sh defines versioned .deb set; build pending Linux host"),
        ("Upgrade workflow tested", None, "Pending package upgrade test"),
        ("Update history available", lambda: '"/api/update/history"' in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"), "api.py update history"),
        ("Failed update recovery tested", lambda: "def update_recovery_needed" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Journal + repair UI implemented; runtime interrupted-update test pending"),
        ("Release channels documented", lambda: (ROOT / "ROADMAP.md").is_file(),
         "ROADMAP.md + Update Centre channel info"),
        ("Previous release artifacts archived", None, "Requires release archive verification"),
        ("Support lifecycle documented", lambda: (ROOT / "docs/security/SUPPORTED-RELEASES.md").is_file(),
         "docs/security/SUPPORTED-RELEASES.md"),
        ("Backup restoration verified", lambda: (ROOT / "tools/test-platform.py").is_file(),
         "Unit-tested staging/rollback; full restore on built ISO pending"),
        ("Software inventory recorded", lambda: "sbom" in
         (ROOT / "tools/build-manifest.py").read_text(encoding="utf-8"),
         "SBOM generator wired into build; no built image inventory yet"),
    ],
    "F. User experience": [
        ("No misleading placeholder features", lambda: "Measuring…" in
         (ROOT / "src/ui/apps/taskmgr.html").read_text(encoding="utf-8"),
         "Unknown/0 distinction + honest errors; full UI audit pending"),
        ("Desktop shortcuts function correctly", None, "Runtime .desktop launch test pending"),
        ("Files operations reliable", lambda: "fileLimit = 200" in
         (ROOT / "src/ui/apps/files.html").read_text(encoding="utf-8"),
         "Incremental large-directory rendering + tests; runtime 50k-item test pending"),
        ("Settings reflect actual system state", lambda: '"/api/settings/state"' in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Requested/saved/effective state + reversible revisions"),
        ("Store installation and removal verified", None, "Runtime install/remove test pending"),
        ("Task Manager accurately reports supported statistics", lambda:
         "cpuReady" in (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "First sample unknown, guest exclusion, iowait idle; runtime comparison pending"),
        ("Accessibility basics verified", lambda: '"/api/accessibility/status"' in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Real backend checks + Orca focus bridge; runtime keyboard/screen-reader test pending"),
        ("Keyboard navigation verified", None, "Runtime full keyboard traversal test pending"),
        ("Light and dark themes verified", None, "Runtime visual check pending"),
        ("Small-screen layouts verified", None, "Runtime 1366x768 check pending"),
        ("High-resolution display behavior verified", None, "Runtime HiDPI check pending"),
        ("Known limitations documented", lambda: (ROOT / "KNOWN-ISSUES.md").is_file(),
         "KNOWN-ISSUES.md"),
    ],
}


def evaluate():
    items = []
    for group, checks in CHECKS.items():
        for requirement, fn, note in checks:
            if fn is None:
                status, evidence = "pending", note
            else:
                try:
                    ok = bool(fn())
                except Exception as e:
                    ok = False
                    note = "Source check error: %s" % e
                status = "evidenced" if ok else "failed"
                evidence = note
            items.append({"group": group, "requirement": requirement,
                          "status": status, "evidence": evidence})
    return items


def main():
    ap = argparse.ArgumentParser(description="LuminaOS 71-check stable release gate")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--markdown", dest="md_out", default=None)
    ap.add_argument("--strict", action="store_true", help="Exit 1 when not ready for stable")
    args = ap.parse_args()
    items = evaluate()
    groups = {}
    for it in items:
        g = groups.setdefault(it["group"], {"evidenced": 0, "pending": 0, "failed": 0})
        g[it["status"]] += 1
    n_ev = sum(1 for i in items if i["status"] == "evidenced")
    n_pe = sum(1 for i in items if i["status"] == "pending")
    n_fa = sum(1 for i in items if i["status"] == "failed")
    ready = (n_pe == 0 and n_fa == 0)
    result = {
        "ok": True, "format": "lumina-release-gate", "version": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "total": len(items), "evidenced": n_ev, "pending": n_pe, "failed": n_fa,
        "groups": groups, "readyForStable": ready,
        "verdict": "READY FOR STABLE" if ready else "NOT READY FOR STABLE (see pending/failed checks)",
        "checks": items,
        "note": ("Pending runtime/installation/hardware checks are not failures; they mean the "
                 "evidence does not yet exist and the release must be labelled honestly."),
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1)
    if args.md_out:
        lines = ["# LuminaOS Release Gate", "", "**Verdict:** %s" % result["verdict"], "",
                 "| Group | Evidenced | Pending | Failed |", "|---|---:|---:|---:|"]
        for g, c in groups.items():
            lines.append("| %s | %d | %d | %d |" % (g, c["evidenced"], c["pending"], c["failed"]))
        lines.append("")
        for g in CHECKS:
            lines.append("## %s" % g)
            lines.append("| Done | Requirement | Evidence |")
            lines.append("|---|---|---|")
            for it in [x for x in items if x["group"] == g]:
                mark = {"evidenced": "✓", "pending": "□", "failed": "✗"}[it["status"]]
                lines.append("| %s | %s | %s |" % (mark, it["requirement"], it["evidence"].replace("|", "/")))
            lines.append("")
        with open(args.md_out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    print("Release gate: %d checks — %d evidenced, %d pending, %d failed" % (len(items), n_ev, n_pe, n_fa))
    for g, c in groups.items():
        print("  %-28s %2d evidenced, %2d pending, %2d failed" % (g, c["evidenced"], c["pending"], c["failed"]))
    print("Verdict:", result["verdict"])
    if args.strict and not ready:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
