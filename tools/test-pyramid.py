#!/usr/bin/env python3
"""Tests for the QA pyramid tooling (journeys, endurance, release gate, evidence reader)."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_tool(name):
    spec = importlib.util.spec_from_file_location("lumina_tool_" + name, ROOT / "tools" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class JourneyTests(unittest.TestCase):
    def test_six_journeys_and_honest_pending(self):
        tool = load_tool("test-journeys")
        r = tool.report()
        self.assertEqual(len(r["journeys"]), 6)
        self.assertEqual([j["id"] for j in r["journeys"]], [1, 2, 3, 4, 5, 6])
        self.assertIn("runtime-pending", r["note"].lower())
        for j in r["journeys"]:
            self.assertTrue(j["pendingStepNumbers"], "Every journey has runtime/boot steps")
            self.assertEqual(j["status"], "runtime-pending")
        j4 = [j for j in r["journeys"] if j["id"] == 4][0]
        self.assertIn("Confirm accessibility preferences remain respected",
                      [s["description"] for s in j4["steps"] if s["status"] == "source-verified"])


class EnduranceTests(unittest.TestCase):
    def test_milestones_and_signals(self):
        tool = load_tool("endurance")
        self.assertEqual([m[0] for m in tool.MILESTONES], ["2h", "8h", "24h", "72h"])
        self.assertEqual(len(tool.SIGNALS), 11)
        self.assertIn("timer_duplication", tool.SIGNALS)
        self.assertIn("service_restart_frequency", tool.SIGNALS)

    def test_short_run_is_inconclusive_and_non_linux_pending(self):
        tool = load_tool("endurance")
        r = tool.analyze([], 3.0, proc_root="/nonexistent-proc")
        self.assertEqual(r["verdict"], "pending-linux-runtime")
        self.assertEqual(r["milestones"][0]["reached"], False)
        with tempfile.TemporaryDirectory() as tmp:
            fake = [{"t": i, "cpu_percent": 5.0, "memory_bytes": 100 + i,
                     "process_count": 10, "fd_count": 100, "tmp_storage_bytes": 1,
                     "log_volume_bytes": 1, "background_network_bps": 0,
                     "rendering_responsiveness": None, "application_recovery": None,
                     "timer_duplication": None, "service_restart_frequency": None}
                    for i in range(3)]
            r2 = tool.analyze(fake, 5.0, proc_root=tmp)
            self.assertEqual(r2["verdict"], "inconclusive")
            self.assertEqual(r2["summary"]["memoryGrowthBytes"], 2)
            self.assertEqual(r2["sampleCount"], 3)
            r3 = tool.analyze(fake, 8 * 3600, proc_root=tmp)
            self.assertEqual(r3["verdict"], "observed")
            self.assertEqual(r3["milestones"][1]["reached"], True)


class ReleaseGateTests(unittest.TestCase):
    def test_71_checks_in_six_groups_and_honest_pending(self):
        tool = load_tool("release-gate")
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "gate-evidence.json"
            empty.write_text("{}", encoding="utf-8")
            items = tool.evaluate(evidence_dir=Path(tmp) / "records", check_freshness=False,
                                  gate_evidence=empty)
        self.assertEqual(len(items), 71)
        self.assertEqual(len(set(i["group"] for i in items)), 6)
        counts = {}
        for i in items:
            counts[i["group"]] = counts.get(i["group"], 0) + 1
        self.assertEqual(counts["A. Build and installation"], 14)
        self.assertEqual(counts["B. Security"], 12)
        self.assertEqual(counts["C. Performance"], 12)
        self.assertEqual(counts["D. Reliability"], 12)
        self.assertEqual(counts["E. Updates and maintenance"], 9)
        self.assertEqual(counts["F. User experience"], 12)
        # Boot / hardware / endurance checks must never be auto-evidenced
        pending = [i["requirement"] for i in items if i["status"] == "pending"]
        for required in ("Clean build succeeds", "BIOS boot verified", "UEFI boot verified",
                         "Physical installation verified",
                         "Extended endurance test passed", "Battery behavior tested"):
            self.assertIn(required, pending)
        failed = [i["requirement"] for i in items if i["status"] == "failed"]
        self.assertEqual(failed, [], "All source-verifiable checks should pass")
        self.assertGreater(sum(1 for i in items if i["status"] == "evidenced"), 25)

    def test_check_ids_are_stable_unique_and_documented(self):
        tool = load_tool("release-gate")
        ids = tool.check_ids()
        self.assertEqual(len(ids), 71)
        self.assertEqual(len(set(ids)), 71)
        self.assertEqual(ids[0], "A-01")
        self.assertEqual(ids[-1], "F-12")
        for cid in ids:
            self.assertRegex(cid, r"^[A-F]-[0-9]{2}$")
        self.assertTrue(tool.SOURCE_ONLY.issubset(set(ids)))
        doc = (ROOT / "release/EVIDENCE_SCHEMA.md").read_text(encoding="utf-8")
        for cid in ids:
            self.assertIn("| %s |" % cid, doc, cid)
        self.assertIn("tools/evidence.py", doc)
        schema = json.loads((ROOT / "release/evidence/schema/lumina-evidence.schema.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["format"]["const"], "lumina-evidence")
        self.assertEqual(schema["properties"]["version"]["const"], 1)
        self.assertEqual(schema["properties"]["results"]["items"]["properties"]["status"]["enum"],
                         ["pass", "fail", "inconclusive"])
        self.assertFalse(schema["additionalProperties"])

    def test_baseline_without_evidence_is_unchanged(self):
        tool = load_tool("release-gate")
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "gate-evidence.json"
            empty.write_text("{}", encoding="utf-8")
            items, ev = tool.evaluate_with_evidence(
                evidence_dir=Path(tmp) / "records", check_freshness=False, gate_evidence=empty)
        self.assertEqual(len(items), 71)
        self.assertEqual(sum(1 for i in items if i["status"] == "evidenced"), 41)
        self.assertEqual(sum(1 for i in items if i["status"] == "pending"), 30)
        self.assertEqual(sum(1 for i in items if i["status"] == "failed"), 0)
        self.assertEqual(sum(1 for i in items if i["runtimePending"]), 59)
        self.assertEqual(ev["records"], [])
        for item in items:
            self.assertIn("id", item)
            self.assertIn(item["evidenceLevel"], ("source", "runtime", "source+runtime", "none"))


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.gate = load_tool("release-gate")
        self.evidence = self.gate.evidence_reader
        self.valid = set(self.gate.check_ids())
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "evidence"
        (self.dir / "records").mkdir(parents=True)
        self.empty_gate = Path(self.tmp.name) / "empty-gate-evidence.json"
        self.empty_gate.write_text("{}", encoding="utf-8")
        self.head = self.evidence.git_head(ROOT)

    def write_gate_evidence(self, data, name="gate-evidence.json"):
        path = Path(self.tmp.name) / name
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def make_iso(self, content=b"fake-iso"):
        iso = Path(self.tmp.name) / "LuminaOS-1.1-amd64.iso"
        iso.write_bytes(content)
        return iso, self.evidence.sha256_file(iso)

    def gate_entry(self, artifact, iso_sha, **over):
        entry = {
            "status": "evidenced",
            "evidence": "build.sh completed; ISO 2.0 GiB",
            "artifact": str(artifact),
            "recorded": "2026-12-24T18:30:00Z",
            "iso_sha256": iso_sha,
        }
        entry.update(over)
        return entry

    def base_record(self, **over):
        data = {
            "format": "lumina-evidence",
            "version": 1,
            "id": "test-record",
            "generated": "2026-12-24T18:30:00Z",
            "source": {"gitRevision": self.head or "05e78d5", "treeDirty": False},
            "results": [{"check": "A-01", "status": "pass", "detail": "built"}],
        }
        data.update(over)
        return data

    def write_record(self, name, data):
        path = self.dir / "records" / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_valid_record_and_invalid_variants(self):
        self.assertEqual(self.evidence.validate_record(self.base_record(), self.valid), [])
        bad_cases = [
            self.base_record(format="other"),
            self.base_record(version=2),
            self.base_record(version=True),
            self.base_record(id="Bad ID"),
            self.base_record(generated="2026-12-24 18:30:00"),
            self.base_record(source={"gitRevision": "xyz"}),
            self.base_record(source={"gitRevision": "05e78d5", "extra": 1}),
            self.base_record(artifact={"path": "x", "sha256": "abc"}),
            self.base_record(artifact={"path": "x", "bytes": -1}),
            self.base_record(results=[]),
            self.base_record(results=[{"check": "Z-99", "status": "pass"}]),
            self.base_record(results=[{"check": "A-01", "status": "ok"}]),
            self.base_record(results=[{"check": "A-01", "status": "pass", "stat": "x"}]),
            self.base_record(extra="x"),
        ]
        for data in bad_cases:
            self.assertTrue(self.evidence.validate_record(data, self.valid),
                            "expected invalid: %r" % (data,))
        unknown_check = self.base_record(results=[{"check": "A-99", "status": "pass"}])
        self.assertTrue(self.evidence.validate_record(unknown_check, self.valid))

    def test_reader_ignores_producer_outputs_and_reads_top_level_evidence(self):
        (self.dir / "endurance.json").write_text(json.dumps({
            "format": "lumina-endurance-report", "verdict": "inconclusive"}), encoding="utf-8")
        (self.dir / "top.json").write_text(json.dumps(self.base_record(
            id="top-record", results=[{"check": "A-04", "status": "pass"}])), encoding="utf-8")
        self.write_record("rec.json", self.base_record())
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=False)
        files = sorted(r["file"] for r in ev["records"])
        self.assertEqual(len(files), 2)
        self.assertTrue(any(f.endswith("records/rec.json") for f in files))
        self.assertTrue(any(f.endswith("top.json") for f in files))
        self.assertIn("A-01", ev["results"])
        self.assertIn("A-04", ev["results"])
        self.assertEqual(ev["problems"], [])

    def test_reader_reports_invalid_json_and_schema_problems(self):
        (self.dir / "records" / "broken.json").write_text("{not json", encoding="utf-8")
        self.write_record("bad.json", self.base_record(results=[{"check": "A-99", "status": "pass"}]))
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=False)
        self.assertEqual(ev["records"], [])
        self.assertEqual(len(ev["problems"]), 2)
        reasons = " ".join(p["reason"] for p in ev["problems"])
        self.assertIn("invalid JSON", reasons)
        self.assertIn("not a release-gate check id", reasons)

    def test_freshness_current_stale_and_non_build_commits(self):
        if not self.head:
            self.skipTest("git checkout required")
        self.write_record("current.json", self.base_record())
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=True)
        self.assertEqual(len(ev["records"]), 1)
        self.assertEqual(ev["records"][0]["freshness"], "current")
        self.write_record("stale.json", self.base_record(
            id="stale-record", source={"gitRevision": "0000000"}))
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=True)
        self.assertEqual(len(ev["records"]), 1)
        self.assertEqual(len(ev["problems"]), 1)
        self.assertIn("stale", ev["problems"][0]["reason"])
        with unittest.mock.patch.object(self.evidence, "git_is_ancestor", return_value=True), \
                unittest.mock.patch.object(self.evidence, "git_changed_paths",
                                           return_value=["release/evidence/records/x.json"]):
            self.assertEqual(self.evidence.freshness(ROOT, "abcdef1", self.head),
                             "non-build-commits")
        with unittest.mock.patch.object(self.evidence, "git_is_ancestor", return_value=True), \
                unittest.mock.patch.object(self.evidence, "git_changed_paths",
                                           return_value=["src/lib/lumina/api.py"]):
            self.assertEqual(self.evidence.freshness(ROOT, "abcdef1", self.head), "stale")

    def test_ghost_revision_warns_and_maps_to_current_history(self):
        cmap = self.evidence.load_commit_map(ROOT)
        self.assertEqual(cmap.get("226bf531f3c5fbeed9d32e916b1178b696ef0e1c"),
                         "591c4827998649dda626beec258122cd086b6b31")
        record = json.loads((ROOT / "release/evidence/records/iso-build-2026-12-25.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(record["source"]["gitRevision"],
                         "226bf531f3c5fbeed9d32e916b1178b696ef0e1c")
        self.assertEqual(record["source"]["gitRevisionCurrent"],
                         "591c4827998649dda626beec258122cd086b6b31")
        self.assertEqual(self.evidence.validate_record(record, self.valid), [])
        effective, mapped_from, warnings = self.evidence.resolve_revision(
            ROOT, record["source"], cmap)
        self.assertEqual(effective, "591c4827998649dda626beec258122cd086b6b31")
        self.assertEqual(mapped_from, "226bf531f3c5fbeed9d32e916b1178b696ef0e1c")
        self.assertTrue(any("COMMIT-MAP.md" in w and "226bf53" in w for w in warnings))
        ghost = {"gitRevision": "deadbeef" * 5}
        effective, mapped_from, warnings = self.evidence.resolve_revision(ROOT, ghost, cmap)
        self.assertEqual(effective, "deadbeef" * 5)
        self.assertIsNone(mapped_from)
        self.assertTrue(any("not present in the current history" in w and "COMMIT-MAP.md" in w
                            for w in warnings))
        if not self.head:
            self.skipTest("git checkout required")
        self.write_record("ghost.json", self.base_record(
            id="ghost-record",
            source={"gitRevision": "deadbeef" * 5, "gitRevisionCurrent": self.head}))
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=True)
        self.assertEqual(len(ev["records"]), 1)
        self.assertEqual(ev["records"][0]["freshness"], "current")
        self.assertEqual(ev["records"][0]["gitRevision"], "deadbeef" * 5)
        self.assertEqual(ev["records"][0]["gitRevisionCurrent"], self.head)
        self.assertTrue(any("COMMIT-MAP.md" in w for w in ev["records"][0]["warnings"]))
        self.assertEqual(len(ev["warnings"]), 1)
        self.assertEqual(ev["problems"], [])

    def test_git_revision_current_field_validates(self):
        ok = self.base_record(source={
            "gitRevision": "226bf531f3c5fbeed9d32e916b1178b696ef0e1c",
            "gitRevisionCurrent": "591c4827998649dda626beec258122cd086b6b31"})
        self.assertEqual(self.evidence.validate_record(ok, self.valid), [])
        bad = self.base_record(source={
            "gitRevision": "226bf531f3c5fbeed9d32e916b1178b696ef0e1c",
            "gitRevisionCurrent": "not-a-rev"})
        self.assertTrue(self.evidence.validate_record(bad, self.valid))

    def test_validate_cli_warns_on_unreachable_revision(self):
        if not self.head:
            self.skipTest("git checkout required")
        path = Path(self.tmp.name) / "ghost-cli.json"
        path.write_text(json.dumps(self.base_record(
            id="ghost-cli",
            source={"gitRevision": "deadbeef" * 5, "gitRevisionCurrent": self.head})),
            encoding="utf-8")
        result = subprocess.run([sys.executable, str(ROOT / "tools/evidence.py"), "validate",
                                 str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN", result.stdout)
        self.assertIn("COMMIT-MAP.md", result.stdout)

    def test_gate_verdict_cannot_be_used_as_evidence(self):
        iso, sha = self.make_iso()
        gate_out = Path(self.tmp.name) / "release-gate.json"
        gate_out.write_text(json.dumps({"format": "lumina-release-gate", "version": 1,
                                        "verdict": "READY FOR STABLE"}), encoding="utf-8")
        ge = self.write_gate_evidence({
            "Clean build succeeds": self.gate_entry(gate_out, sha),
        })
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=Path(self.tmp.name) / "records", check_freshness=False,
            gate_evidence=ge, iso_paths=[str(iso)])
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "pending")
        self.assertEqual(ev["gateEvidence"]["valid"], 0)
        self.assertIn("release gate's own verdict", ev["gateEvidence"]["problems"][0]["reason"])
        self.write_record("gate-art.json", self.base_record(
            id="gate-art", artifact={"path": str(gate_out)}))
        ev2 = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                          check_freshness=False)
        self.assertEqual(ev2["records"], [])
        self.assertIn("release gate's own verdict", ev2["problems"][0]["reason"])

    def test_ux_evidence_commit_map_matches_commit_map(self):
        ux = load_tool("ux-evidence")
        self.assertEqual(ux.COMMIT_MAP, self.evidence.load_commit_map(ROOT))

    def test_artifact_verification(self):
        art = Path(self.tmp.name) / "artifact.bin"
        art.write_bytes(b"lumina-artifact")
        digest = self.evidence.sha256_file(art)
        good = self.base_record(artifact={"path": str(art), "sha256": digest, "bytes": 15})
        self.write_record("good.json", good)
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=False)
        self.assertEqual(ev["records"][0]["artifact"], "verified")
        art.write_bytes(b"tampered-artifact")
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=False)
        self.assertEqual(ev["records"], [])
        self.assertIn("artifact mismatch", ev["problems"][0]["reason"])
        self.write_record("good.json", self.base_record(
            artifact={"path": str(Path(self.tmp.name) / "missing.iso"), "sha256": digest}))
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=False)
        self.assertEqual(ev["records"][0]["artifact"], "not-present")
        self.write_record("good.json", self.base_record(artifact={"path": str(art)}))
        ev = self.evidence.read_evidence(ROOT, evidence_dir=self.dir, valid_checks=self.valid,
                                         check_freshness=False)
        self.assertEqual(ev["records"][0]["artifact"], "unhashed")

    def test_resolve_check_fail_wins_and_inconclusive(self):
        results = {
            "A-01": [{"status": "pass", "generated": "2026-12-24T18:00:00Z"},
                     {"status": "fail", "generated": "2026-12-24T18:05:00Z"}],
            "A-04": [{"status": "pass", "generated": "2026-12-24T18:00:00Z"}],
            "A-05": [{"status": "inconclusive", "generated": "2026-12-24T18:00:00Z"}],
        }
        self.assertEqual(self.evidence.resolve_check(results, "A-01")[0], "fail")
        self.assertEqual(self.evidence.resolve_check(results, "A-04")[0], "pass")
        self.assertEqual(self.evidence.resolve_check(results, "A-05")[0], "inconclusive")
        self.assertEqual(self.evidence.resolve_check(results, "A-06")[0], "missing")

    def test_gate_resolves_runtime_checks_from_evidence(self):
        self.write_record("run.json", self.base_record(results=[
            {"check": "A-01", "status": "pass", "detail": "build.sh completed"},
            {"check": "A-02", "status": "pass", "detail": "manifest written"},
            {"check": "A-04", "status": "pass", "detail": "BIOS boot reached desktop"},
            {"check": "A-05", "status": "fail", "detail": "UEFI boot hung at GRUB"},
            {"check": "A-06", "status": "inconclusive", "detail": "desktop painted late"},
            {"check": "B-02", "status": "pass", "detail": "polkit prompt shown"},
        ]))
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=self.dir, check_freshness=False, gate_evidence=self.empty_gate)
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "evidenced")
        self.assertEqual(by_id["A-01"]["evidenceLevel"], "runtime")
        self.assertFalse(by_id["A-01"]["runtimePending"])
        self.assertIn("build.sh completed", by_id["A-01"]["evidence"])
        self.assertEqual(by_id["A-02"]["status"], "evidenced")
        self.assertEqual(by_id["A-02"]["evidenceLevel"], "source+runtime")
        self.assertFalse(by_id["A-02"]["runtimePending"])
        self.assertEqual(by_id["A-04"]["status"], "evidenced")
        self.assertEqual(by_id["A-05"]["status"], "failed")
        self.assertIn("FAILED", by_id["A-05"]["evidence"])
        self.assertEqual(by_id["A-06"]["status"], "pending")
        self.assertIn("inconclusive", by_id["A-06"]["evidence"])
        self.assertTrue(by_id["A-06"]["runtimePending"])
        self.assertEqual(by_id["B-02"]["status"], "evidenced")
        self.assertEqual(by_id["B-02"]["evidenceLevel"], "source+runtime")
        self.assertEqual(sum(1 for i in items if i["status"] == "evidenced"), 43)
        self.assertEqual(sum(1 for i in items if i["status"] == "pending"), 27)
        self.assertEqual(sum(1 for i in items if i["status"] == "failed"), 1)
        self.assertEqual(len(ev["records"]), 1)

    def test_gate_fail_overrides_source_check_and_stale_is_ignored(self):
        self.write_record("fail.json", self.base_record(results=[
            {"check": "B-01", "status": "fail", "detail": "policy missing"}]))
        items, _ev = self.gate.evaluate_with_evidence(
            evidence_dir=self.dir, check_freshness=False, gate_evidence=self.empty_gate)
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["B-01"]["status"], "failed")
        self.assertEqual(by_id["B-01"]["evidenceLevel"], "none")
        if not self.head:
            self.skipTest("git checkout required")
        self.write_record("stale.json", self.base_record(
            id="stale-record", source={"gitRevision": "0000000"},
            results=[{"check": "A-01", "status": "pass"}]))
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=self.dir, check_freshness=True, gate_evidence=self.empty_gate)
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "pending")
        self.assertEqual(len(ev["problems"]), 1)

    def test_record_cli_and_result_parsing(self):
        parsed = self.evidence.parse_result_args(["A-01=pass:built in 12:30", "A-04=fail"])
        self.assertEqual(parsed[0], {"check": "A-01", "status": "pass", "detail": "built in 12:30"})
        self.assertEqual(parsed[1], {"check": "A-04", "status": "fail"})
        out = Path(self.tmp.name) / "cli-record.json"
        art = Path(self.tmp.name) / "artifact.bin"
        art.write_bytes(b"abc")
        rc = self.evidence.main(["--root", str(ROOT), "record", "--id", "cli-test",
                                 "--result", "A-01=pass:built", "--artifact", str(art),
                                 "--out", str(out)])
        self.assertEqual(rc, 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["format"], "lumina-evidence")
        self.assertEqual(data["artifact"]["bytes"], 3)
        self.assertEqual(self.evidence.validate_record(data, self.valid), [])
        bad = self.evidence.main(["--root", str(ROOT), "record", "--id", "bad",
                                  "--result", "A-99=pass", "--out", str(out)])
        self.assertEqual(bad, 2)

    def test_gate_cli_json_markdown_and_strict(self):
        json_out = Path(self.tmp.name) / "gate.json"
        md_out = Path(self.tmp.name) / "gate.md"
        self.write_record("run.json", self.base_record(results=[
            {"check": "A-01", "status": "pass", "detail": "built"}]))
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools/release-gate.py"), "--json", str(json_out),
             "--markdown", str(md_out), "--evidence-dir", str(self.dir),
             "--evidence", str(self.empty_gate), "--no-freshness"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(json_out.read_text(encoding="utf-8"))
        self.assertEqual(data["total"], 71)
        self.assertEqual(data["evidenced"], 42)
        self.assertEqual(data["evidence"]["records"][0]["id"], "test-record")
        self.assertEqual(data["evidence"]["schema"],
                         "release/evidence/schema/lumina-evidence.schema.json")
        self.assertTrue(all("id" in c and "evidenceLevel" in c for c in data["checks"]))
        md = md_out.read_text(encoding="utf-8")
        self.assertIn("| Done | ID | Requirement | Evidence | Level |", md)
        self.assertIn("## Evidence records", md)
        self.assertIn("run.json", md)
        strict = subprocess.run(
            [sys.executable, str(ROOT / "tools/release-gate.py"), "--strict",
             "--evidence-dir", str(self.dir), "--evidence", str(self.empty_gate),
             "--no-freshness"],
            capture_output=True, text=True)
        self.assertEqual(strict.returncode, 1)

    def test_gate_evidence_valid_entry_evidences_pending_check(self):
        iso, sha = self.make_iso()
        log = Path(self.tmp.name) / "build.log"
        log.write_text("build ok", encoding="utf-8")
        ge = self.write_gate_evidence({
            "Clean build succeeds": self.gate_entry(log, sha.upper()),
        })
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=Path(self.tmp.name) / "records", check_freshness=False,
            gate_evidence=ge, iso_paths=[str(iso)])
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "evidenced")
        self.assertEqual(by_id["A-01"]["evidence"], "build.sh completed; ISO 2.0 GiB")
        self.assertEqual(by_id["A-01"]["evidenceLevel"], "runtime")
        self.assertFalse(by_id["A-01"]["runtimePending"])
        self.assertEqual(by_id["A-01"]["gateEvidence"]["artifact"],
                         str(log).replace("\\", "/"))
        self.assertEqual(by_id["A-01"]["gateEvidence"]["iso_sha256"], sha)
        self.assertEqual(sum(1 for i in items if i["status"] == "evidenced"), 42)
        self.assertEqual(sum(1 for i in items if i["status"] == "pending"), 29)
        self.assertEqual(ev["gateEvidence"]["valid"], 1)
        self.assertEqual(ev["gateEvidence"]["problems"], [])

    def test_gate_evidence_missing_artifact_stays_pending(self):
        iso, sha = self.make_iso()
        ge = self.write_gate_evidence({
            "Clean build succeeds": self.gate_entry(
                Path(self.tmp.name) / "missing.log", sha),
        })
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=Path(self.tmp.name) / "records", check_freshness=False,
            gate_evidence=ge, iso_paths=[str(iso)])
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "pending")
        self.assertEqual(sum(1 for i in items if i["status"] == "evidenced"), 41)
        self.assertEqual(len(ev["gateEvidence"]["problems"]), 1)
        self.assertIn("artifact file does not exist",
                      ev["gateEvidence"]["problems"][0]["reason"])
        self.assertIn("gate evidence rejected", by_id["A-01"]["evidence"])

    def test_gate_evidence_wrong_iso_sha_stays_pending(self):
        iso, _sha = self.make_iso()
        log = Path(self.tmp.name) / "build.log"
        log.write_text("build ok", encoding="utf-8")
        ge = self.write_gate_evidence({
            "Clean build succeeds": self.gate_entry(log, "0" * 64),
        })
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=Path(self.tmp.name) / "records", check_freshness=False,
            gate_evidence=ge, iso_paths=[str(iso)])
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "pending")
        self.assertEqual(sum(1 for i in items if i["status"] == "evidenced"), 41)
        self.assertEqual(len(ev["gateEvidence"]["problems"]), 1)
        self.assertIn("iso_sha256 does not match",
                      ev["gateEvidence"]["problems"][0]["reason"])

    def test_gate_evidence_no_iso_found_stays_pending(self):
        log = Path(self.tmp.name) / "build.log"
        log.write_text("build ok", encoding="utf-8")
        ge = self.write_gate_evidence({
            "Clean build succeeds": self.gate_entry(log, "a" * 64),
        })
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=Path(self.tmp.name) / "records", check_freshness=False,
            gate_evidence=ge, iso_paths=[])
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "pending")
        self.assertIn("no ISO found", ev["gateEvidence"]["problems"][0]["reason"])

    def test_gate_evidence_pending_status_invalid_json_and_unknown_requirement(self):
        iso, sha = self.make_iso()
        log = Path(self.tmp.name) / "build.log"
        log.write_text("build ok", encoding="utf-8")
        ge = self.write_gate_evidence({
            "Clean build succeeds": self.gate_entry(log, sha, status="pending"),
            "Known limitations documented": self.gate_entry(log, sha),
            "Not a real requirement": self.gate_entry(log, sha),
        })
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=Path(self.tmp.name) / "records", check_freshness=False,
            gate_evidence=ge, iso_paths=[str(iso)])
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "pending")
        self.assertEqual(by_id["F-12"]["status"], "evidenced")
        self.assertEqual(by_id["F-12"]["evidenceLevel"], "source")
        self.assertEqual(ev["gateEvidence"]["valid"], 0)
        self.assertEqual(ev["gateEvidence"]["ignored"], ["Known limitations documented"])
        self.assertEqual(len(ev["gateEvidence"]["problems"]), 1)
        self.assertIn("unknown requirement name",
                      ev["gateEvidence"]["problems"][0]["reason"])
        bad = self.write_gate_evidence("{not json", name="bad-gate-evidence.json")
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=Path(self.tmp.name) / "records", check_freshness=False,
            gate_evidence=bad, iso_paths=[str(iso)])
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "pending")
        self.assertIn("invalid JSON", ev["gateEvidence"]["problems"][0]["reason"])

    def test_gate_evidence_artifact_relative_to_evidence_dir(self):
        iso, sha = self.make_iso()
        evdir = Path(self.tmp.name) / "evidence-rel"
        evdir.mkdir()
        (evdir / "build.log").write_text("ok", encoding="utf-8")
        ge = evdir / "gate-evidence.json"
        ge.write_text(json.dumps({
            "Clean build succeeds": self.gate_entry("build.log", sha),
        }), encoding="utf-8")
        items, ev = self.gate.evaluate_with_evidence(
            evidence_dir=evdir, check_freshness=False, gate_evidence=ge,
            iso_paths=[str(iso)])
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id["A-01"]["status"], "evidenced")
        self.assertEqual(ev["gateEvidence"]["problems"], [])

    def test_gate_evidence_cli_option(self):
        iso, sha = self.make_iso()
        log = Path(self.tmp.name) / "build.log"
        log.write_text("build ok", encoding="utf-8")
        ge = self.write_gate_evidence({
            "Clean build succeeds": self.gate_entry(log, sha),
        })
        json_out = Path(self.tmp.name) / "gate-ge.json"
        md_out = Path(self.tmp.name) / "gate-ge.md"
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools/release-gate.py"), "--json", str(json_out),
             "--markdown", str(md_out), "--evidence", str(ge), "--iso", str(iso),
             "--evidence-dir", str(Path(self.tmp.name) / "records"), "--no-freshness"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(json_out.read_text(encoding="utf-8"))
        self.assertEqual(data["evidenced"], 42)
        self.assertEqual(data["gateEvidence"]["valid"], 1)
        self.assertTrue(data["gateEvidence"]["exists"])
        md = md_out.read_text(encoding="utf-8")
        self.assertIn("## Gate evidence", md)
        self.assertIn("Clean build succeeds", md)

    def test_evidence_cli_validate_exit_codes(self):
        good = Path(self.tmp.name) / "good.json"
        good.write_text(json.dumps(self.base_record()), encoding="utf-8")
        ok = subprocess.run([sys.executable, str(ROOT / "tools/evidence.py"), "validate",
                             str(good)], capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = Path(self.tmp.name) / "bad.json"
        bad.write_text(json.dumps(self.base_record(results=[{"check": "A-01", "status": "ok"}])),
                       encoding="utf-8")
        fail = subprocess.run([sys.executable, str(ROOT / "tools/evidence.py"), "validate",
                               str(bad)], capture_output=True, text=True)
        self.assertEqual(fail.returncode, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
