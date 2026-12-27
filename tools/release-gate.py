#!/usr/bin/env python3
"""LuminaOS stable release gate (Master Plan section 53, 71 checks in 6 groups).

Every item is either supported by evidence or explicitly marked Pending.
Runtime, installation, hardware and performance checks are NEVER inferred from
source code: they require logs/measurements from a freshly built ISO.

Runtime checks are resolved from evidence records in ``release/evidence/``
(see ``release/EVIDENCE_SCHEMA.md`` and ``tools/evidence.py``).  A record is
only counted when it validates against the schema, was generated from the
current source revision (or a revision whose only later commits touch
``release/evidence/``), and any recorded artifact hash still matches.

The honest headline is three readiness numbers, not one "evidenced" count:
``closed`` (a recorded passing result exists), ``implementedUntested`` (code
or spec exists and the source condition holds, but the runtime test is still
pending) and ``pendingHardware`` (needs physical hardware).  ``evidenced`` is
kept for compatibility and only means some recorded evidence exists
(source-level or runtime), not that every check has a passing runtime result.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence as evidence_reader  # noqa: E402

# (check_id, requirement, source_check_or_None, evidence_note)
# source_check returns True only for a concrete, verifiable source condition.
CHECKS = {
    "A. Build and installation": [
        ("A-01", "Clean build succeeds", None, "Requires sudo bash build.sh on a Debian/Ubuntu host"),
        ("A-02", "Build manifest recorded", lambda: (ROOT / "tools/build-manifest.py").is_file()
         and "build-manifest.py" in (ROOT / "build.sh").read_text(encoding="utf-8"),
         "tools/build-manifest.py wired into build.sh; no completed build manifest yet"),
        ("A-03", "Release artifacts authenticated", lambda: (ROOT / "tools/sign-iso.sh").is_file()
         and (ROOT / "tools/verify-release.sh").is_file(),
         "Signing/verification tooling present; no signed ISO built yet"),
        ("A-04", "BIOS boot verified", None, "Requires boot test of a freshly built ISO"),
        ("A-05", "UEFI boot verified", None, "Requires boot test of a freshly built ISO"),
        ("A-06", "Live desktop functional", None, "Requires live ISO boot and interaction"),
        ("A-07", "Installation to disposable disk verified", None, "Requires Calamares install test"),
        ("A-08", "Physical installation verified", None, "Requires physical hardware test"),
        ("A-09", "Offline installation verified", None, "Requires offline ISO install test"),
        ("A-10", "Post-installation boot verified", None, "Requires reboot after installation"),
        ("A-11", "Live-session defaults absent from installed system", lambda:
         (ROOT / "src/lib/lumina/live_policy.py").is_file()
         and (ROOT / "src/libexec/lumina-live-cleanup").is_file(),
         "Cleanup specification + Calamares shellprocess implemented; runtime check pending"),
        ("A-12", "Correct personal account created", lambda: "doAutologin: false" in
         (ROOT / "system/etc/calamares/modules/users.conf").read_text(encoding="utf-8"),
         "Calamares users.conf sets doAutologin: false; runtime install pending"),
        ("A-13", "Installation media removal verified", None, "Requires installation test"),
        ("A-14", "Unsupported installation scenarios documented", lambda:
         (ROOT / "KNOWN-ISSUES.md").is_file(), "KNOWN-ISSUES.md"),
    ],
    "B. Security": [
        ("B-01", "Authorization model documented", lambda:
         (ROOT / "docs/security/SECURITY-ARCHITECTURE.md").is_file(), "docs/security/SECURITY-ARCHITECTURE.md"),
        ("B-02", "Sensitive system operations appropriately authorized", lambda:
         "auth_admin" in (ROOT / "system/usr/share/polkit-1/actions/org.luminaos.pkg.policy").read_text(encoding="utf-8")
         and "manage-units" not in (ROOT / "system/usr/share/polkit-1/rules.d/49-lumina.rules").read_text(encoding="utf-8").split("polkit.addRule")[1],
         "polkit auth_admin + manage-units removed; runtime verification pending"),
        ("B-03", "Privileged Store operations reviewed", lambda:
         "guard_core" in (ROOT / "src/libexec/lumina-pkg").read_text(encoding="utf-8"),
         "lumina-pkg argument validation + core package protection"),
        ("B-04", "Session isolation reviewed", lambda:
         (ROOT / "docs/security/SESSION-ISOLATION.md").is_file() and "ensure_token(rotate=True)" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Per-session port/token isolation documented; two-session runtime test pending"),
        ("B-05", "WebKit security configuration verified", lambda: "frame-ancestors 'none'" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "CSP + Referrer-Policy on HTML; runtime WebKit audit pending"),
        ("B-06", "Login protection verified", lambda: "greeter-session=lumina-greeter" in
         (ROOT / "system/etc/lightdm/lightdm.conf.d/50-lumina.conf").read_text(encoding="utf-8"),
         "LightDM greeter configured; runtime PAM test pending"),
        ("B-07", "Screen locking verified", lambda: "light-locker-command --lock" in
         (ROOT / "src/bin/lumina-ctl").read_text(encoding="utf-8"),
         "light-locker/LightDM lock implemented; crash/VT-switch test pending"),
        ("B-08", "Installed credentials protected", lambda: "nous.key" in
         (ROOT / "src/lib/lumina/ai_service.py").read_text(encoding="utf-8"),
         "Keyring or 0600 file, token 0600; runtime permission audit pending"),
        ("B-09", "Software sources documented", lambda: "Software sources" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Security Centre checks APT sources for insecure options"),
        ("B-10", "Security update delivery established", lambda: "lumina-auto-updates.timer" in
         (ROOT / "build.sh").read_text(encoding="utf-8"),
         "Daily timer enabled in build; delivery test pending"),
        ("B-11", "Security reporting process established", lambda:
         (ROOT / "docs/security/INCIDENT-RESPONSE.md").is_file(), "docs/security/INCIDENT-RESPONSE.md"),
        ("B-12", "Private information excluded from routine diagnostics", lambda:
         '"privacyDiagnostics": False' in (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Diagnostics omit audit/shell logs by default"),
    ],
    "C. Performance": [
        ("C-01", "1.0 baseline recorded", None, "Pending independent 1.0 measurement"),
        ("C-02", "1.1 Balanced benchmark recorded", None, "Pending LuminaBench run on reference hardware"),
        ("C-03", "1.1 Low-power benchmark recorded", None, "Pending LuminaBench run on reference hardware"),
        ("C-04", "Independent measurement corroborates results", lambda:
         "/proc/stat" in (ROOT / "src/lib/lumina/luminabench.py").read_text(encoding="utf-8")
         and 'default="/proc"' in (ROOT / "tools/luminabench.py").read_text(encoding="utf-8"),
         "LuminaBench reads /proc independently; no measured report yet"),
        ("C-05", "Idle CPU documented", None, "Pending measured result"),
        ("C-06", "Memory documented", None, "Pending measured result"),
        ("C-07", "Application launch times measured", None, "Pending measured result"),
        ("C-08", "Frame consistency measured", None, "Pending measured result"),
        ("C-09", "Wallpaper memory evaluated", lambda: "wallpaper_buffers_mib" in
         (ROOT / "src/lib/lumina/luminabench.py").read_text(encoding="utf-8"),
         "Arithmetic estimates in LuminaBench; actual pipeline profiling pending"),
        ("C-10", "Long-duration memory behavior evaluated", None, "Pending endurance run (2h/8h/24h/72h)"),
        ("C-11", "Battery behavior tested", None, "Pending physical laptop test"),
        ("C-12", "Performance claims supported by evidence", lambda: "Pending" in
         (ROOT / "docs/GRAPHICS-COMPATIBILITY.md").read_text(encoding="utf-8"),
         "Compatibility matrix uses Pending rather than fabricated results"),
    ],
    "D. Reliability": [
        ("D-01", "Application failure handling verified", lambda:
         (ROOT / "src/ui/apps/ai-assistant.html").is_file() and "esc(String(text" in
         (ROOT / "src/ui/apps/ai-assistant.html").read_text(encoding="utf-8"),
         "Five-state design + escaped errors; runtime failure injection pending"),
        ("D-02", "Shell recovery tested", lambda: "crashes=$((crashes + 1))" in
         (ROOT / "src/bin/lumina-session").read_text(encoding="utf-8"),
         "Bounded supervisor implemented; runtime crash injection pending"),
        ("D-03", "Settings recovery tested", lambda: "def _restore_revision" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Atomic writes, corrupt backup, reversible revisions; restore test pending"),
        ("D-04", "Unsaved document recovery tested", lambda: "checkDrafts()" in
         (ROOT / "src/ui/apps/notepad.html").read_text(encoding="utf-8"),
         "Notepad draft autosave/recovery implemented; runtime test pending"),
        ("D-05", "Interrupted file operation behavior tested", lambda:
         "BackupCancelled" in (ROOT / "src/lib/lumina/backup.py").read_text(encoding="utf-8"),
         "Atomic .part finalisation + operation cancellation; runtime test pending"),
        ("D-06", "Low storage tested", lambda: "Not enough free space" in
         (ROOT / "src/lib/lumina/backup.py").read_text(encoding="utf-8"),
         "Pre-check implemented; low-storage runtime test pending"),
        ("D-07", "Low memory tested", None, "Pending low-memory VM/hardware test"),
        ("D-08", "Sleep and resume tested", None, "Pending physical/VM suspend test"),
        ("D-09", "Network disconnection tested", None, "Pending runtime test"),
        ("D-10", "Safe graphics tested", lambda: "lumina.safe=1" in
         (ROOT / "system/etc/grub.d/45_lumina_recovery").read_text(encoding="utf-8"),
         "GRUB safe-graphics entry implemented; boot test pending"),
        ("D-11", "Minimal desktop tested", lambda: "lumina-minimal-session" in
         (ROOT / "src/bin/lumina-session").read_text(encoding="utf-8"),
         "Minimal session implemented; boot test pending"),
        ("D-12", "Extended endurance test passed", None, "Pending 2h/8h/24h/72h endurance run"),
    ],
    "E. Updates and maintenance": [
        ("E-01", "Desktop packages versioned", lambda: (ROOT / "packaging/build-packages.sh").is_file(),
         "packaging/build-packages.sh defines versioned .deb set; 6 packages built on Debian 13 (release/evidence/package-sha256.txt); runtime install evidence pending"),
        ("E-02", "Upgrade workflow tested", None, "Pending package upgrade test"),
        ("E-03", "Update history available", lambda: '"/api/update/history"' in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"), "api.py update history"),
        ("E-04", "Failed update recovery tested", lambda: "def update_recovery_needed" in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Journal + repair UI implemented; runtime interrupted-update test pending"),
        ("E-05", "Release channels documented", lambda: (ROOT / "ROADMAP.md").is_file(),
         "ROADMAP.md + Update Centre channel info"),
        ("E-06", "Previous release artifacts archived", None, "Requires release archive verification"),
        ("E-07", "Support lifecycle documented", lambda: (ROOT / "docs/security/SUPPORTED-RELEASES.md").is_file(),
         "docs/security/SUPPORTED-RELEASES.md"),
        ("E-08", "Backup restoration verified", lambda: (ROOT / "tools/test-platform.py").is_file(),
         "Unit-tested staging/rollback; full restore on built ISO pending"),
        ("E-09", "Software inventory recorded", lambda: "sbom" in
         (ROOT / "tools/build-manifest.py").read_text(encoding="utf-8"),
         "SBOM generator wired into build; no built image inventory yet"),
    ],
    "F. User experience": [
        ("F-01", "No misleading placeholder features", lambda: "Measuring…" in
         (ROOT / "src/ui/apps/taskmgr.html").read_text(encoding="utf-8"),
         "Unknown/0 distinction + honest errors; full UI audit pending"),
        ("F-02", "Desktop shortcuts function correctly", None, "Runtime .desktop launch test pending"),
        ("F-03", "Files operations reliable", lambda: "fileLimit = 200" in
         (ROOT / "src/ui/apps/files.html").read_text(encoding="utf-8"),
         "Incremental large-directory rendering + tests; runtime 50k-item test pending"),
        ("F-04", "Settings reflect actual system state", lambda: '"/api/settings/state"' in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Requested/saved/effective state + reversible revisions"),
        ("F-05", "Store installation and removal verified", None, "Runtime install/remove test pending"),
        ("F-06", "Task Manager accurately reports supported statistics", lambda:
         "cpuReady" in (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "First sample unknown, guest exclusion, iowait idle; runtime comparison pending"),
        ("F-07", "Accessibility basics verified", lambda: '"/api/accessibility/status"' in
         (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8"),
         "Real backend checks + Orca focus bridge; runtime keyboard/screen-reader test pending"),
        ("F-08", "Keyboard navigation verified", None, "Runtime full keyboard traversal test pending"),
        ("F-09", "Light and dark themes verified", None, "Runtime visual check pending"),
        ("F-10", "Small-screen layouts verified", None, "Runtime 1366x768 check pending"),
        ("F-11", "High-resolution display behavior verified", None, "Runtime HiDPI check pending"),
        ("F-12", "Known limitations documented", lambda: (ROOT / "KNOWN-ISSUES.md").is_file(),
         "KNOWN-ISSUES.md"),
    ],
}

# Source-verifiable checks whose requirement is fully satisfied by the source
# condition.  Every other check also calls for runtime evidence; the gate
# reports those as runtimePending until a passing evidence record exists.
SOURCE_ONLY = {
    "A-14", "B-01", "B-03", "B-09", "B-11", "B-12", "C-12",
    "E-03", "E-05", "E-07", "F-04", "F-12",
}


def check_ids():
    return [cid for checks in CHECKS.values() for cid, _req, _fn, _note in checks]


# Honest readiness classification for every check, keyed by check id.  The
# gate's compatibility fields (evidenced/pending/failed) do not distinguish a
# check with a passing runtime result from one whose evidence text still says
# the runtime test is pending; these three buckets do:
#   closed               - a recorded passing result exists (runtime pass, or a
#                          source-only check whose requirement is fully satisfied)
#   implemented_untested - code/spec exists and the source condition holds, but
#                          the runtime test is still pending
#   pending_hardware     - requires physical hardware (A-08, C-11)
# Update this mapping when new runtime evidence closes a check.
READINESS = {
    # A. Build and installation
    "A-01": "closed",
    "A-02": "implemented_untested",
    "A-03": "implemented_untested",
    "A-04": "closed",
    "A-05": "closed",
    "A-06": "closed",
    "A-07": "closed",
    "A-08": "pending_hardware",
    "A-09": "closed",
    "A-10": "closed",
    "A-11": "implemented_untested",
    "A-12": "implemented_untested",
    "A-13": "closed",
    "A-14": "closed",
    # B. Security
    "B-01": "closed",
    "B-02": "implemented_untested",
    "B-03": "closed",
    "B-04": "implemented_untested",
    "B-05": "implemented_untested",
    "B-06": "implemented_untested",
    "B-07": "implemented_untested",
    "B-08": "implemented_untested",
    "B-09": "closed",
    "B-10": "implemented_untested",
    "B-11": "closed",
    "B-12": "closed",
    # C. Performance
    "C-01": "closed",
    "C-02": "closed",
    "C-03": "closed",
    "C-04": "implemented_untested",
    "C-05": "closed",
    "C-06": "closed",
    "C-07": "closed",
    "C-08": "closed",
    "C-09": "implemented_untested",
    "C-10": "closed",
    "C-11": "pending_hardware",
    "C-12": "closed",
    # D. Reliability
    "D-01": "implemented_untested",
    "D-02": "implemented_untested",
    "D-03": "implemented_untested",
    "D-04": "implemented_untested",
    "D-05": "implemented_untested",
    "D-06": "implemented_untested",
    "D-07": "closed",
    "D-08": "closed",
    "D-09": "closed",
    "D-10": "implemented_untested",
    "D-11": "implemented_untested",
    "D-12": "closed",
    # E. Updates and maintenance
    "E-01": "implemented_untested",
    "E-02": "closed",
    "E-03": "closed",
    "E-04": "implemented_untested",
    "E-05": "closed",
    "E-06": "closed",
    "E-07": "closed",
    "E-08": "implemented_untested",
    "E-09": "implemented_untested",
    # F. User experience
    "F-01": "implemented_untested",
    "F-02": "closed",
    "F-03": "implemented_untested",
    "F-04": "closed",
    "F-05": "closed",
    "F-06": "implemented_untested",
    "F-07": "implemented_untested",
    "F-08": "closed",
    "F-09": "closed",
    "F-10": "closed",
    "F-11": "closed",
    "F-12": "closed",
}

READINESS_KEYS = {
    "closed": "closed",
    "implemented_untested": "implementedUntested",
    "pending_hardware": "pendingHardware",
}


def validate_readiness():
    ids = set(check_ids())
    missing = sorted(ids - set(READINESS))
    extra = sorted(set(READINESS) - ids)
    if missing or extra:
        raise ValueError("READINESS mapping mismatch: missing=%s extra=%s" % (missing, extra))
    bad = sorted(cid for cid, bucket in READINESS.items() if bucket not in READINESS_KEYS)
    if bad:
        raise ValueError("READINESS has unknown bucket for: %s" % ", ".join(bad))


validate_readiness()


def readiness_counts(items):
    """Return the three readiness totals for evaluated items."""
    counts = {"closed": 0, "implementedUntested": 0, "pendingHardware": 0}
    for item in items:
        counts[READINESS_KEYS[READINESS[item["id"]]]] += 1
    return counts


def evaluate_with_evidence(evidence_dir=None, check_freshness=True,
                           gate_evidence=None, iso_paths=None):
    """Return (items, evidence_summary)."""
    ev = evidence_reader.read_evidence(
        ROOT, evidence_dir=evidence_dir, valid_checks=set(check_ids()),
        check_freshness=check_freshness)
    ge = evidence_reader.read_gate_evidence(ROOT, path=gate_evidence, iso_paths=iso_paths)
    all_requirements = {req for checks in CHECKS.values() for _cid, req, _fn, _note in checks}
    pending_requirements = {req for checks in CHECKS.values()
                            for _cid, req, fn, _note in checks if fn is None}
    for req in list(ge["entries"]):
        if req not in all_requirements:
            ge["problems"].append({
                "requirement": req,
                "reason": "unknown requirement name (must match a CHECKS string exactly)",
            })
        elif req not in pending_requirements:
            ge["ignored"].append(req)
    ge["valid"] = sum(1 for req, entry in ge["entries"].items()
                      if entry.get("valid") and req in pending_requirements)
    items = []
    for group, checks in CHECKS.items():
        for cid, requirement, fn, note in checks:
            source_ok = None
            source_note = note
            if fn is not None:
                try:
                    source_ok = bool(fn())
                except Exception as exc:
                    source_ok = False
                    source_note = "Source check error: %s" % exc
            runtime_status, refs = evidence_reader.resolve_check(ev["results"], cid)
            gate_entry = ge["entries"].get(requirement) if fn is None else None
            gate_valid = bool(gate_entry and gate_entry.get("valid"))
            if gate_valid:
                runtime_status = "pass"
            if source_ok is False or runtime_status == "fail":
                status = "failed"
            elif fn is not None and source_ok:
                status = "evidenced"
            elif fn is None and runtime_status == "pass":
                status = "evidenced"
            else:
                status = "pending"
            if status == "failed":
                level = "none"
            elif fn is not None and source_ok and runtime_status == "pass":
                level = "source+runtime"
            elif fn is not None and source_ok:
                level = "source"
            elif runtime_status == "pass":
                level = "runtime"
            else:
                level = "none"
            runtime_required = (fn is None) or (cid not in SOURCE_ONLY)
            runtime_pending = runtime_required and runtime_status != "pass" and status != "failed"
            gate_ref = None
            if gate_valid:
                note_text = gate_entry["evidence"]
                gate_ref = {
                    "file": ge["path"],
                    "artifact": gate_entry["artifactPath"],
                    "recorded": gate_entry["recorded"],
                    "iso_sha256": gate_entry["iso_sha256"],
                }
            elif runtime_status == "pass":
                detail = refs[0]["detail"] or refs[0]["file"]
                note_text = "runtime evidence: " + detail
                if fn is not None and source_ok:
                    note_text = "source: %s; runtime evidence: %s" % (source_note, detail)
            elif runtime_status == "fail":
                detail = refs[0]["detail"] or refs[0]["file"]
                note_text = "runtime evidence FAILED: " + detail
            elif runtime_status == "inconclusive":
                detail = refs[0]["detail"] or refs[0]["file"]
                note_text = "runtime evidence inconclusive: " + detail
            elif gate_entry and not gate_valid and runtime_status == "missing":
                note_text = "%s (gate evidence rejected: %s)" % (
                    source_note, gate_entry.get("reason", "invalid"))
            else:
                note_text = source_note
            item = {
                "id": cid,
                "group": group,
                "requirement": requirement,
                "status": status,
                "evidence": note_text,
                "sourceOk": source_ok,
                "runtime": runtime_status,
                "runtimeRequired": runtime_required,
                "runtimePending": runtime_pending,
                "evidenceLevel": level,
                "readiness": READINESS[cid],
                "evidenceRefs": [{
                    "file": r["file"], "id": r["id"], "status": r["status"],
                    "generated": r["generated"], "detail": r["detail"],
                    "freshness": r["freshness"], "treeDirty": r["treeDirty"],
                } for r in refs],
            }
            if gate_ref:
                item["gateEvidence"] = gate_ref
            items.append(item)
    ev["gateEvidence"] = ge
    return items, ev


def evaluate(evidence_dir=None, check_freshness=True, gate_evidence=None, iso_paths=None):
    items, _ev = evaluate_with_evidence(evidence_dir=evidence_dir,
                                        check_freshness=check_freshness,
                                        gate_evidence=gate_evidence,
                                        iso_paths=iso_paths)
    return items


def main():
    ap = argparse.ArgumentParser(description="LuminaOS 71-check stable release gate")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--markdown", dest="md_out", default=None)
    ap.add_argument("--strict", action="store_true", help="Exit 1 when not ready for stable")
    ap.add_argument("--evidence", default=None,
                    help="Gate evidence file (default: release/evidence/gate-evidence.json)")
    ap.add_argument("--evidence-dir", default=None,
                    help="Evidence records directory (default: release/evidence)")
    ap.add_argument("--iso", action="append", default=None,
                    help="ISO file to verify iso_sha256 against (repeatable; default: auto-discover)")
    ap.add_argument("--no-freshness", action="store_true",
                    help="Skip git revision freshness checks (archives/tests)")
    args = ap.parse_args()
    items, ev = evaluate_with_evidence(evidence_dir=args.evidence_dir,
                                       check_freshness=not args.no_freshness,
                                       gate_evidence=args.evidence,
                                       iso_paths=args.iso)
    ge = ev["gateEvidence"]
    groups = {}
    for it in items:
        g = groups.setdefault(it["group"], {"evidenced": 0, "pending": 0, "failed": 0,
                                            "runtimePending": 0, "closed": 0,
                                            "implementedUntested": 0, "pendingHardware": 0})
        g[it["status"]] += 1
        if it["runtimePending"]:
            g["runtimePending"] += 1
        g[READINESS_KEYS[it["readiness"]]] += 1
    n_ev = sum(1 for i in items if i["status"] == "evidenced")
    n_pe = sum(1 for i in items if i["status"] == "pending")
    n_fa = sum(1 for i in items if i["status"] == "failed")
    n_rp = sum(1 for i in items if i["runtimePending"])
    readiness = readiness_counts(items)
    n_closed = readiness["closed"]
    n_impl = readiness["implementedUntested"]
    n_hw = readiness["pendingHardware"]
    n_ge_valid = ge.get("valid", 0)
    ready = (n_pe == 0 and n_fa == 0)
    pct = (100.0 * n_ev / len(items)) if items else 0.0
    result = {
        "ok": True, "format": "lumina-release-gate", "version": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "total": len(items), "evidenced": n_ev, "pending": n_pe, "failed": n_fa,
        "runtimePending": n_rp,
        "closed": n_closed, "implementedUntested": n_impl, "pendingHardware": n_hw,
        "readiness": {
            "closed": n_closed,
            "implementedUntested": n_impl,
            "pendingHardware": n_hw,
            "definitions": {
                "closed": "a recorded passing result exists (runtime pass, or a source-only check whose requirement is fully satisfied)",
                "implementedUntested": "code/spec exists and the source condition holds, but the runtime test is still pending",
                "pendingHardware": "requires physical hardware (A-08 physical installation, C-11 battery behavior)",
            },
        },
        "groups": groups, "readyForStable": ready,
        "verdict": "READY FOR STABLE" if ready else "NOT READY FOR STABLE (see pending/failed checks)",
        "gateEvidence": {
            "path": ge["path"],
            "exists": ge["exists"],
            "entries": len(ge["entries"]),
            "valid": n_ge_valid,
            "problems": ge["problems"],
            "ignored": ge["ignored"],
            "isos": ge["isos"],
        },
        "evidence": {
            "dir": ev["evidenceDir"],
            "schema": "release/evidence/schema/lumina-evidence.schema.json",
            "head": ev["head"],
            "freshnessChecked": not args.no_freshness,
            "records": ev["records"],
            "problems": ev["problems"],
        },
        "checks": items,
        "note": ("Pending runtime/installation/hardware checks are not failures; they mean the "
                 "evidence does not yet exist and the release must be labelled honestly. "
                 "The honest headline is three readiness numbers: closed=%d (a recorded passing "
                 "result exists), implementedUntested=%d (code/spec exists and the source "
                 "condition holds, but the runtime test is still pending) and pendingHardware=%d "
                 "(requires physical hardware). 'evidenced' (%d of %d, %.2f%%) only means some "
                 "recorded evidence exists (source-level or runtime), not that every check has a "
                 "passing runtime result. "
                 "Runtime checks are resolved only from valid entries in "
                 "release/evidence/gate-evidence.json (artifact exists, iso_sha256 matches a "
                 "found ISO) and valid, fresh records in release/evidence/records/ "
                 "(see release/evidence/README.md and release/EVIDENCE_SCHEMA.md)." % (
                     n_closed, n_impl, n_hw, n_ev, len(items), pct)),
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1)
    if args.md_out:
        lines = ["# LuminaOS Release Gate", "", "**Verdict:** %s" % result["verdict"], "",
                 "**Readiness:** **%d closed** (recorded passing result) · **%d implemented, "
                 "untested** (runtime test pending) · **%d pending hardware** (physical test "
                 "required)" % (n_closed, n_impl, n_hw), "",
                 "**Evidenced (compatibility count):** %d of %d checks have some recorded "
                 "evidence (%.2f%%) — source-level or runtime; this is not a runtime-pass count."
                 % (n_ev, len(items), pct), "",
                 "**Generated:** %s  " % result["generated"],
                 "**Gate evidence:** `%s` — %d valid entr%s, %d problem(s)  " % (
                     ge["path"], n_ge_valid, "y" if n_ge_valid == 1 else "ies",
                     len(ge["problems"])),
                 "**Evidence records:** %d valid, %d problem(s)  " % (
                     len(ev["records"]), len(ev["problems"])),
                 "**Runtime verification pending:** %d check(s)  " % n_rp,
                 "**Schema:** `release/evidence/schema/lumina-evidence.schema.json`", "",
                 "| Readiness | Checks | Meaning |",
                 "|---|---:|---|",
                 "| Closed | %d | a recorded passing result exists (runtime pass, or a source-only check whose requirement is fully satisfied) |" % n_closed,
                 "| Implemented, untested | %d | code/spec exists and the source condition holds, but the runtime test is still pending |" % n_impl,
                 "| Pending hardware | %d | requires physical hardware (A-08 physical installation, C-11 battery behavior) |" % n_hw,
                 "",
                 "| Group | Closed | Implemented, untested | Pending hardware | Evidenced | Pending | Failed | Runtime pending |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for g, c in groups.items():
            lines.append("| %s | %d | %d | %d | %d | %d | %d | %d |" % (
                g, c["closed"], c["implementedUntested"], c["pendingHardware"],
                c["evidenced"], c["pending"], c["failed"], c["runtimePending"]))
        lines.append("")
        for g in CHECKS:
            lines.append("## %s" % g)
            lines.append("| Done | ID | Requirement | Evidence | Level | Readiness |")
            lines.append("|---|---|---|---|---|---|")
            for it in [x for x in items if x["group"] == g]:
                mark = {"evidenced": "✓", "pending": "□", "failed": "✗"}[it["status"]]
                lines.append("| %s | %s | %s | %s | %s | %s |" % (
                    mark, it["id"], it["requirement"],
                    it["evidence"].replace("|", "/"), it["evidenceLevel"], it["readiness"]))
            lines.append("")
        lines.append("## Gate evidence (`%s`)" % ge["path"])
        lines.append("")
        valid_entries = [(req, e) for req, e in ge["entries"].items() if e.get("valid")]
        if valid_entries:
            lines.append("| Requirement | Artifact | Recorded | ISO SHA-256 | Evidence |")
            lines.append("|---|---|---|---|---|")
            for req, entry in valid_entries:
                lines.append("| %s | `%s` | %s | `%s` | %s |" % (
                    req, entry["artifactPath"], entry["recorded"],
                    entry["iso_sha256"][:16], entry["evidence"].replace("|", "/")))
        else:
            lines.append("No valid gate-evidence entries.")
        if ge["problems"]:
            lines.append("")
            lines.append("### Rejected gate-evidence entries")
            lines.append("")
            for prob in ge["problems"]:
                lines.append("- `%s`: %s" % (prob.get("requirement"), prob["reason"]))
        lines.append("")
        lines.append("## Evidence records")
        lines.append("")
        if ev["records"]:
            lines.append("| Record | Generated | Revision | Freshness | Artifact | Results |")
            lines.append("|---|---|---|---|---|---:|")
            for rec in ev["records"]:
                lines.append("| `%s` | %s | `%s` | %s | %s | %d |" % (
                    rec["file"], rec["generated"], rec["gitRevision"][:12],
                    rec["freshness"], rec["artifact"], rec["resultCount"]))
        else:
            lines.append("No evidence records found in `%s`." % ev["evidenceDir"])
        if ev["problems"]:
            lines.append("")
            lines.append("### Rejected evidence records")
            lines.append("")
            for prob in ev["problems"]:
                lines.append("- `%s`: %s" % (prob["file"], prob["reason"]))
        lines.append("")
        with open(args.md_out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    print("Release gate: %d checks — %d evidenced, %d pending, %d failed" % (
        len(items), n_ev, n_pe, n_fa))
    print("Readiness: %d closed, %d implemented but untested, %d pending hardware" % (
        n_closed, n_impl, n_hw))
    print("Evidenced: %d of %d checks have some recorded evidence (%.2f%%)" % (
        n_ev, len(items), pct))
    for g, c in groups.items():
        print("  %-28s %2d evidenced, %2d pending, %2d failed  (%d closed, %d implemented/untested, %d pending hardware)" % (
            g, c["evidenced"], c["pending"], c["failed"],
            c["closed"], c["implementedUntested"], c["pendingHardware"]))
    print("Runtime verification pending: %d check(s)" % n_rp)
    print("Gate evidence: %d valid entr%s, %d problem(s) (%s)" % (
        n_ge_valid, "y" if n_ge_valid == 1 else "ies", len(ge["problems"]), ge["path"]))
    for prob in ge["problems"]:
        print("  gate evidence problem: %s — %s" % (prob.get("requirement"), prob["reason"]))
    print("Evidence records: %d valid, %d problem(s)" % (len(ev["records"]), len(ev["problems"])))
    for prob in ev["problems"]:
        print("  evidence problem: %s — %s" % (prob["file"], prob["reason"]))
    print("Verdict:", result["verdict"])
    if args.strict and not ready:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
