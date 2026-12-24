#!/usr/bin/env python3
"""LuminaOS release evidence reader, validator and recorder.

Evidence records are JSON files with ``format: "lumina-evidence"`` stored in
``release/evidence/records/`` (top-level ``release/evidence/*.json`` files with
the same format are also read).  The release gate uses :func:`read_evidence`
to resolve runtime checks; the CLI validates records and writes new ones.

Schema: ``release/evidence/schema/lumina-evidence.schema.json``
Guide:  ``release/EVIDENCE_SCHEMA.md``
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

FORMAT = "lumina-evidence"
VERSION = 1
STATUSES = ("pass", "fail", "inconclusive")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REV_RE = re.compile(r"^[0-9a-f]{7,40}$")
CHECK_RE = re.compile(r"^[A-F]-[0-9]{2}$")
EVIDENCE_PREFIX = "release/evidence/"
# Later commits that touch only these paths do not change the built image, so
# evidence recorded from an earlier revision stays fresh.
NON_BUILD_PREFIXES = ("release/", "docs/", ".github/")
NON_BUILD_FILES = {
    "README.md", "KNOWN-ISSUES.md", "FINAL_SYSTEM_REPORT.md", "CHANGELOG.md",
    "ROADMAP.md", "CONTRIBUTING.md", "TROUBLESHOOTING.md", "CODEOWNERS",
    "tools/evidence.py", "tools/release-gate.py", "tools/test-pyramid.py",
    "tools/test-release.py", "tools/run-tests.sh",
}

TOP_FIELDS = {"format", "version", "id", "generated", "source", "artifact",
              "results", "attachments", "notes"}
SOURCE_FIELDS = {"gitRevision", "treeDirty", "host", "platform", "kernel", "buildHost"}
ARTIFACT_FIELDS = {"path", "sha256", "bytes"}
RESULT_FIELDS = {"check", "status", "detail", "measurements", "attachments"}


def parse_time(value):
    """Parse an ISO-8601 timestamp that carries a timezone; return None if invalid."""
    if not isinstance(value, str) or not value.strip():
        return None
    s = value.strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    m = re.match(r"^(.*[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?)([+-]\d{2})(\d{2})$", s)
    if m:
        s = m.group(1) + m.group(2) + ":" + m.group(3)
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt


def validate_record(data, valid_checks=None):
    """Return a list of validation errors (empty when the record is valid)."""
    errors = []
    if not isinstance(data, dict):
        return ["record must be a JSON object"]
    if data.get("format") != FORMAT:
        errors.append("format must be %r" % FORMAT)
    ver = data.get("version")
    if not isinstance(ver, int) or isinstance(ver, bool) or ver != VERSION:
        errors.append("version must be %d" % VERSION)
    rid = data.get("id")
    if not isinstance(rid, str) or not ID_RE.match(rid):
        errors.append("id must match %s" % ID_RE.pattern)
    if parse_time(data.get("generated")) is None:
        errors.append("generated must be an ISO-8601 timestamp with timezone")
    src = data.get("source")
    if not isinstance(src, dict):
        errors.append("source must be an object")
    else:
        rev = src.get("gitRevision")
        if not isinstance(rev, str) or not REV_RE.match(rev):
            errors.append("source.gitRevision must be a 7-40 character lowercase hex revision")
        if "treeDirty" in src and not isinstance(src["treeDirty"], bool):
            errors.append("source.treeDirty must be a boolean")
        for key in ("host", "platform", "kernel", "buildHost"):
            if key in src and not isinstance(src[key], str):
                errors.append("source.%s must be a string" % key)
        unknown = set(src) - SOURCE_FIELDS
        if unknown:
            errors.append("source has unknown field(s): " + ", ".join(sorted(unknown)))
    if "artifact" in data:
        art = data["artifact"]
        if not isinstance(art, dict):
            errors.append("artifact must be an object")
        else:
            if "path" in art and (not isinstance(art["path"], str) or not art["path"].strip()):
                errors.append("artifact.path must be a non-empty string")
            if "sha256" in art and (not isinstance(art["sha256"], str)
                                    or not SHA256_RE.match(art["sha256"])):
                errors.append("artifact.sha256 must be 64 lowercase hex characters")
            if "bytes" in art and (not isinstance(art["bytes"], int)
                                   or isinstance(art["bytes"], bool) or art["bytes"] < 0):
                errors.append("artifact.bytes must be a non-negative integer")
            unknown = set(art) - ARTIFACT_FIELDS
            if unknown:
                errors.append("artifact has unknown field(s): " + ", ".join(sorted(unknown)))
    results = data.get("results")
    if not isinstance(results, list) or not results:
        errors.append("results must be a non-empty array")
    else:
        for i, res in enumerate(results):
            prefix = "results[%d]" % i
            if not isinstance(res, dict):
                errors.append(prefix + " must be an object")
                continue
            chk = res.get("check")
            if not isinstance(chk, str) or not CHECK_RE.match(chk):
                errors.append(prefix + ".check must look like A-01")
            elif valid_checks is not None and chk not in valid_checks:
                errors.append(prefix + ".check %r is not a release-gate check id" % chk)
            if res.get("status") not in STATUSES:
                errors.append(prefix + ".status must be one of " + ", ".join(STATUSES))
            if "detail" in res and not isinstance(res["detail"], str):
                errors.append(prefix + ".detail must be a string")
            if "measurements" in res and not isinstance(res["measurements"], dict):
                errors.append(prefix + ".measurements must be an object")
            if "attachments" in res:
                att = res["attachments"]
                if not isinstance(att, list) or not all(isinstance(a, str) for a in att):
                    errors.append(prefix + ".attachments must be an array of strings")
            unknown = set(res) - RESULT_FIELDS
            if unknown:
                errors.append(prefix + " has unknown field(s): " + ", ".join(sorted(unknown)))
    if "attachments" in data:
        att = data["attachments"]
        if not isinstance(att, list) or not all(isinstance(a, str) for a in att):
            errors.append("attachments must be an array of strings")
    if "notes" in data and not isinstance(data["notes"], str):
        errors.append("notes must be a string")
    unknown = set(data) - TOP_FIELDS
    if unknown:
        errors.append("unknown top-level field(s): " + ", ".join(sorted(unknown)))
    return errors


def discover_records(evidence_dir):
    """Return candidate record paths: records/*.json plus top-level evidence-format JSON."""
    evidence_dir = Path(evidence_dir)
    paths = []
    records_dir = evidence_dir / "records"
    if records_dir.is_dir():
        paths.extend(sorted(records_dir.glob("*.json")))
    if evidence_dir.is_dir():
        for path in sorted(evidence_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(data, dict) and data.get("format") == FORMAT:
                paths.append(path)
    return paths


def git_head(root):
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return r.stdout.strip()
    except Exception:
        pass
    return None


def git_tree_dirty(root):
    """True when tracked/untracked changes exist outside evidence/tooling/docs paths."""
    try:
        r = subprocess.run(["git", "-C", str(root), "status", "--porcelain"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return False
        for line in r.stdout.splitlines():
            if len(line) < 4:
                continue
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1]
            if path.startswith(EVIDENCE_PREFIX) or is_non_build_path(path):
                continue
            return True
    except Exception:
        pass
    return False


def git_is_ancestor(root, rev, head):
    try:
        r = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", rev, head],
                           capture_output=True, text=True, timeout=10)
        return r.returncode == 0
    except Exception:
        return False


def git_changed_paths(root, rev, head):
    try:
        r = subprocess.run(["git", "-C", str(root), "diff", "--name-only", rev + ".." + head],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return [line.strip() for line in r.stdout.splitlines() if line.strip()]
    except Exception:
        pass
    return None


def is_non_build_path(path):
    return path.startswith(NON_BUILD_PREFIXES) or path in NON_BUILD_FILES


def freshness(root, rev, head):
    """Return current | non-build-commits | stale | unverified."""
    if not head:
        return "unverified"
    if rev == head or head.startswith(rev):
        return "current"
    if git_is_ancestor(root, rev, head):
        changed = git_changed_paths(root, rev, head)
        if changed is not None and all(is_non_build_path(p) for p in changed):
            return "non-build-commits"
    return "stale"


def display_path(path, root):
    try:
        return os.path.relpath(str(path), str(root)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify_artifact(root, artifact):
    """Return (state, detail): none | verified | not-present | unhashed | mismatch."""
    if not artifact or not artifact.get("path"):
        return "none", ""
    path = Path(artifact["path"])
    if not path.is_absolute():
        path = Path(root) / path
    if not path.is_file():
        return "not-present", str(path)
    if "bytes" in artifact and path.stat().st_size != artifact["bytes"]:
        return "mismatch", "size %d != recorded %d" % (path.stat().st_size, artifact["bytes"])
    if "sha256" in artifact:
        actual = sha256_file(path)
        if actual != artifact["sha256"]:
            return "mismatch", "sha256 %s != recorded %s" % (actual, artifact["sha256"])
        return "verified", str(path)
    return "unhashed", str(path)


def read_evidence(root, evidence_dir=None, valid_checks=None, check_freshness=True):
    """Read, validate and index evidence records.

    Returns a dict with:
      records  - valid, fresh records (metadata only)
      problems - invalid or stale records with a reason
      results  - check id -> list of result entries (fail first, then pass, then inconclusive)
      head     - current git HEAD (or None)
      evidenceDir - evidence directory relative to root
    """
    root = Path(root)
    evidence_dir = Path(evidence_dir) if evidence_dir else root / "release" / "evidence"
    head = git_head(root) if check_freshness else None
    records = []
    problems = []
    results = {}
    for path in discover_records(evidence_dir):
        rel = display_path(path, root)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append({"file": rel, "reason": "invalid JSON: %s" % exc})
            continue
        errors = validate_record(data, valid_checks)
        if errors:
            problems.append({"file": rel, "reason": "; ".join(errors)})
            continue
        fresh = freshness(root, data["source"]["gitRevision"], head) if check_freshness else "unchecked"
        if fresh == "stale":
            problems.append({
                "file": rel,
                "reason": "stale: built from %s, current HEAD is %s" % (
                    data["source"]["gitRevision"][:12], (head or "?")[:12]),
            })
            continue
        art_state, art_detail = verify_artifact(root, data.get("artifact"))
        if art_state == "mismatch":
            problems.append({"file": rel, "reason": "artifact mismatch: %s" % art_detail})
            continue
        rec = {
            "file": rel,
            "id": data["id"],
            "generated": data["generated"],
            "gitRevision": data["source"]["gitRevision"],
            "freshness": fresh,
            "treeDirty": bool(data["source"].get("treeDirty")),
            "artifact": art_state,
            "artifactDetail": art_detail,
            "notes": data.get("notes", ""),
            "resultCount": len(data["results"]),
        }
        records.append(rec)
        for res in data["results"]:
            results.setdefault(res["check"], []).append({
                "file": rel,
                "id": data["id"],
                "status": res["status"],
                "detail": res.get("detail", ""),
                "generated": data["generated"],
                "freshness": fresh,
                "treeDirty": rec["treeDirty"],
                "artifact": art_state,
            })
    rank = {"fail": 0, "pass": 1, "inconclusive": 2}
    for chk in results:
        results[chk].sort(key=lambda r: (rank[r["status"]], -parse_time(r["generated"]).timestamp()))
    return {
        "records": records,
        "problems": problems,
        "results": results,
        "head": head,
        "evidenceDir": display_path(evidence_dir, root),
    }


def resolve_check(evidence_results, check_id):
    """Return (runtime_status, refs): pass | fail | inconclusive | missing."""
    refs = evidence_results.get(check_id, [])
    if not refs:
        return "missing", []
    if any(r["status"] == "fail" for r in refs):
        return "fail", refs
    if any(r["status"] == "pass" for r in refs):
        return "pass", refs
    return "inconclusive", refs


def build_record(root, rid, results, artifact=None, attachments=None, notes="",
                 git_rev=None, generated=None):
    """Build a schema-valid evidence record dict; raise ValueError on bad input."""
    root = Path(root)
    rev = git_rev or git_head(root)
    if not rev or not REV_RE.match(rev):
        raise ValueError("a 7-40 character git revision is required (pass --git-rev or run inside git)")
    if generated is None:
        generated = datetime.datetime.now(datetime.timezone.utc).replace(
            microsecond=0).isoformat().replace("+00:00", "Z")
    data = {
        "format": FORMAT,
        "version": VERSION,
        "id": rid,
        "generated": generated,
        "source": {
            "gitRevision": rev,
            "treeDirty": git_tree_dirty(root),
            "host": platform.node(),
            "platform": platform.platform(),
            "kernel": platform.release(),
        },
        "results": results,
    }
    if artifact:
        path = Path(artifact)
        resolved = path if path.is_absolute() else root / path
        if not resolved.is_file():
            raise ValueError("artifact not found: %s" % resolved)
        try:
            shown = resolved.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            shown = str(resolved)
        data["artifact"] = {
            "path": shown,
            "sha256": sha256_file(resolved),
            "bytes": resolved.stat().st_size,
        }
    if attachments:
        data["attachments"] = list(attachments)
    if notes:
        data["notes"] = notes
    return data


def parse_result_args(values):
    """Parse CHECK=STATUS[:DETAIL] arguments into result dicts."""
    results = []
    for value in values:
        if "=" not in value:
            raise ValueError("--result must be CHECK=STATUS[:DETAIL], got %r" % value)
        check, rest = value.split("=", 1)
        if ":" in rest:
            status, detail = rest.split(":", 1)
        else:
            status, detail = rest, ""
        item = {"check": check.strip(), "status": status.strip()}
        if detail.strip():
            item["detail"] = detail.strip()
        results.append(item)
    return results


def load_check_ids(root):
    """Load the release gate's check IDs without importing it at module load."""
    import importlib.util
    path = Path(root) / "tools" / "release-gate.py"
    spec = importlib.util.spec_from_file_location("lumina_release_gate_for_evidence", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.check_ids()


def cmd_validate(args):
    root = Path(args.root).resolve()
    valid = load_check_ids(root)
    evidence_dir = Path(args.evidence_dir) if args.evidence_dir else root / "release" / "evidence"
    paths = [Path(p) for p in args.paths] if args.paths else discover_records(evidence_dir)
    report = {"ok": True, "records": [], "problems": []}
    for path in paths:
        rel = display_path(path, root)
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:
            report["problems"].append({"file": rel, "reason": "invalid JSON: %s" % exc})
            continue
        errors = validate_record(data, valid)
        if errors:
            report["problems"].append({"file": rel, "reason": "; ".join(errors)})
            continue
        fresh = freshness(root, data["source"]["gitRevision"], git_head(root))
        art_state, art_detail = verify_artifact(root, data.get("artifact"))
        entry = {
            "file": rel, "id": data["id"], "generated": data["generated"],
            "gitRevision": data["source"]["gitRevision"], "freshness": fresh,
            "treeDirty": bool(data["source"].get("treeDirty")),
            "artifact": art_state, "artifactDetail": art_detail,
            "results": [{"check": r["check"], "status": r["status"]} for r in data["results"]],
        }
        report["records"].append(entry)
        if fresh == "stale":
            report["problems"].append({"file": rel, "reason": "stale: built from %s, current HEAD is %s" % (
                data["source"]["gitRevision"][:12], (git_head(root) or "?")[:12])})
        if art_state == "mismatch":
            report["problems"].append({"file": rel, "reason": "artifact mismatch: %s" % art_detail})
    report["ok"] = not report["problems"]
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for rec in report["records"]:
            print("OK   %s  id=%s  rev=%s  freshness=%s  artifact=%s  results=%d" % (
                rec["file"], rec["id"], rec["gitRevision"][:12], rec["freshness"],
                rec["artifact"], len(rec["results"])))
        for prob in report["problems"]:
            print("FAIL %s  %s" % (prob["file"], prob["reason"]))
        print("Evidence validation: %d record(s), %d problem(s)" % (
            len(report["records"]), len(report["problems"])))
    return 0 if report["ok"] else 1


def cmd_record(args):
    root = Path(args.root).resolve()
    valid = load_check_ids(root)
    try:
        results = parse_result_args(args.result)
        data = build_record(root, args.id, results, artifact=args.artifact,
                            attachments=args.attachment, notes=args.notes or "",
                            git_rev=args.git_rev)
    except ValueError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    errors = validate_record(data, valid)
    if errors:
        print("ERROR: record is invalid: " + "; ".join(errors), file=sys.stderr)
        return 2
    out = Path(args.out) if args.out else root / "release" / "evidence" / "records" / (args.id + ".json")
    if not out.is_absolute():
        out = root / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print("Evidence record written: %s (%d result(s))" % (out, len(results)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="LuminaOS release evidence reader/validator/recorder")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]),
                    help="Repository root (default: parent of tools/)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="Validate evidence records")
    v.add_argument("paths", nargs="*", help="Record paths (default: all discovered records)")
    v.add_argument("--evidence-dir", default=None, help="Evidence directory (default: release/evidence)")
    v.add_argument("--json", action="store_true", help="Print JSON")
    v.set_defaults(func=cmd_validate)
    r = sub.add_parser("record", help="Write a schema-valid evidence record")
    r.add_argument("--id", required=True, help="Record id (slug)")
    r.add_argument("--result", action="append", required=True,
                   help="CHECK=STATUS[:DETAIL], repeatable (e.g. A-01=pass:build.sh completed)")
    r.add_argument("--out", default=None, help="Output path (default: release/evidence/records/<id>.json)")
    r.add_argument("--artifact", default=None, help="Artifact path to hash and record")
    r.add_argument("--attachment", action="append", default=None, help="Supporting file path, repeatable")
    r.add_argument("--notes", default="", help="Free-form notes")
    r.add_argument("--git-rev", default=None, help="Source revision (default: current git HEAD)")
    r.set_defaults(func=cmd_record)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
