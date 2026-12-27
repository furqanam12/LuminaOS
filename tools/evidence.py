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
import logging
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger("lumina.evidence")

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
SOURCE_FIELDS = {"gitRevision", "gitRevisionCurrent", "treeDirty", "host", "platform",
                 "kernel", "buildHost"}
COMMIT_MAP_RELPATH = "release/evidence/COMMIT-MAP.md"
HEX40_RE = re.compile(r"\b[0-9a-f]{40}\b")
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
        if "gitRevisionCurrent" in src:
            cur = src.get("gitRevisionCurrent")
            if not isinstance(cur, str) or not REV_RE.match(cur):
                errors.append("source.gitRevisionCurrent must be a 7-40 character lowercase hex revision")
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
    except Exception as exc:
        logger.debug("git rev-parse HEAD failed in %s: %s", root, exc)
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
    except Exception as exc:
        logger.debug("git status failed in %s: %s", root, exc)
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
    except Exception as exc:
        logger.debug("git diff %s..%s failed in %s: %s", rev, head, root, exc)
    return None


def git_commit_exists(root, rev):
    try:
        r = subprocess.run(["git", "-C", str(root), "cat-file", "-e", rev + "^{commit}"],
                           capture_output=True, text=True, timeout=10)
        return r.returncode == 0
    except Exception:
        return False


def git_rev_reachable(root, rev):
    """True when rev is reachable from a branch/tag ref or from HEAD."""
    try:
        r = subprocess.run(["git", "-C", str(root), "for-each-ref", "--contains", rev,
                            "--format=%(refname)"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return True
    except Exception as exc:
        logger.debug("git for-each-ref --contains %s failed in %s: %s", rev, root, exc)
    head = git_head(root)
    return bool(head and git_is_ancestor(root, rev, head))


def git_tree_id(root, rev):
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", rev + "^{tree}"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return r.stdout.strip()
    except Exception as exc:
        logger.debug("git rev-parse %s^{tree} failed in %s: %s", rev, root, exc)
    return None


def commit_map_path(root, evidence_dir=None):
    if evidence_dir is not None:
        candidate = Path(evidence_dir) / "COMMIT-MAP.md"
        if candidate.is_file():
            return candidate
    return Path(root) / COMMIT_MAP_RELPATH


def load_commit_map(root, evidence_dir=None):
    """Parse release/evidence/COMMIT-MAP.md into {build-time revision: current-history revision}.

    Table rows are expected to carry the build-time revision and the
    current-history revision (full 40-hex hashes) as their first two hashes.
    """
    mapping = {}
    try:
        text = commit_map_path(root, evidence_dir).read_text(encoding="utf-8")
    except OSError:
        return mapping
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        hashes = HEX40_RE.findall(line)
        if len(hashes) >= 2:
            mapping[hashes[0]] = hashes[1]
    return mapping


def map_revision(cmap, rev):
    if not rev or not cmap:
        return None
    if rev in cmap:
        return cmap[rev]
    for old, new in cmap.items():
        if old.startswith(rev) or rev.startswith(old):
            return new
    return None


def resolve_revision(root, source, cmap=None):
    """Resolve a record's source block to a revision usable for freshness checks.

    Returns (effective_revision, mapped_from, warnings).  ``gitRevision`` is the
    build-time revision and is never rewritten; when it is not reachable in the
    current history (for example after a history rewrite) the equivalent
    ``gitRevisionCurrent`` or the COMMIT-MAP.md entry is used instead, and a
    warning pointing at the map is returned.
    """
    rev = source.get("gitRevision")
    current = source.get("gitRevisionCurrent")
    if cmap is None:
        cmap = load_commit_map(root)
    warnings = []
    effective = rev
    mapped_from = None
    exists = git_commit_exists(root, rev)
    reachable = exists and git_rev_reachable(root, rev)
    if reachable:
        if current:
            if not git_commit_exists(root, current) or not git_rev_reachable(root, current):
                warnings.append("source.gitRevisionCurrent %s is not reachable in the current history" % current)
            else:
                old_tree = git_tree_id(root, rev)
                new_tree = git_tree_id(root, current)
                if old_tree and new_tree and old_tree != new_tree:
                    warnings.append("source.gitRevisionCurrent %s has tree %s, not the tree of source.gitRevision %s (%s)" % (
                        current, new_tree[:12], rev[:12], old_tree[:12]))
        return effective, mapped_from, warnings
    mapped = current or map_revision(cmap, rev)
    if current:
        if not git_commit_exists(root, current) or not git_rev_reachable(root, current):
            warnings.append("source.gitRevisionCurrent %s is not reachable in the current history" % current)
            mapped = None
        else:
            old_tree = git_tree_id(root, rev) if exists else None
            new_tree = git_tree_id(root, current)
            if old_tree and new_tree and old_tree != new_tree:
                warnings.append("source.gitRevisionCurrent %s has tree %s, not the tree of source.gitRevision %s (%s)" % (
                    current, new_tree[:12], rev[:12], old_tree[:12]))
                mapped = None
    elif mapped:
        if not git_commit_exists(root, mapped) or not git_rev_reachable(root, mapped):
            warnings.append("mapped revision %s for source.gitRevision %s is not reachable in the current history" % (mapped, rev))
            mapped = None
    if mapped:
        effective = mapped
        mapped_from = rev
    hint = "maps to %s in %s" % (mapped, COMMIT_MAP_RELPATH) if mapped else "see %s" % COMMIT_MAP_RELPATH
    if not exists:
        warnings.append("source.gitRevision %s is not present in the current history (history rewrite?); %s" % (rev, hint))
    elif not reachable:
        warnings.append("source.gitRevision %s is not reachable from any branch in the current history (dangling commit after a history rewrite?); %s" % (rev, hint))
    return effective, mapped_from, warnings


def gate_output_reason(root, artifact_path, evidence_dir=None):
    """Return a reason when artifact_path is the release gate's own verdict output."""
    if artifact_path is None:
        return None
    path = Path(artifact_path)
    try:
        resolved = path.resolve()
    except Exception:
        resolved = path
    name = resolved.name.lower()
    if name == "release-gate.json":
        try:
            data = json.loads(resolved.read_text(encoding="utf-8"))
        except Exception:
            data = None
        if isinstance(data, dict) and data.get("format") == "lumina-release-gate":
            return "artifact is the release gate's own verdict (%s); the gate output cannot evidence a check" % resolved.name
    dirs = [Path(root) / "release" / "evidence"]
    if evidence_dir is not None:
        dirs.append(Path(evidence_dir))
    for directory in dirs:
        for out_name in ("release-gate.json", "release-gate.md"):
            try:
                if resolved == (Path(directory) / out_name).resolve():
                    return "artifact is the release gate's own verdict (%s); the gate output cannot evidence a check" % resolved.name
            except Exception as exc:
                logger.debug("could not resolve %s in %s: %s", out_name, directory, exc)
    if name == "release-gate.md":
        try:
            head = resolved.read_text(encoding="utf-8")[:400]
        except Exception:
            head = ""
        if "LuminaOS Release Gate" in head:
            return "artifact is the release gate's own verdict (%s); the gate output cannot evidence a check" % resolved.name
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
      warnings - records whose gitRevision is not reachable in the current history
      results  - check id -> list of result entries (fail first, then pass, then inconclusive)
      head     - current git HEAD (or None)
      evidenceDir - evidence directory relative to root
    """
    root = Path(root)
    evidence_dir = Path(evidence_dir) if evidence_dir else root / "release" / "evidence"
    head = git_head(root) if check_freshness else None
    cmap = load_commit_map(root, evidence_dir)
    records = []
    problems = []
    warnings = []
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
        source = data["source"]
        rev = source["gitRevision"]
        effective, mapped_from, rev_warnings = resolve_revision(root, source, cmap)
        if rev_warnings:
            warnings.append({"file": rel, "warnings": rev_warnings})
        fresh = freshness(root, effective, head) if check_freshness else "unchecked"
        if fresh == "stale":
            reason = "stale: built from %s" % rev[:12]
            if mapped_from:
                reason += " (current-history %s)" % effective[:12]
            reason += ", current HEAD is %s" % ((head or "?")[:12])
            problem = {"file": rel, "reason": reason}
            if rev_warnings:
                problem["warnings"] = rev_warnings
            problems.append(problem)
            continue
        art_state, art_detail = verify_artifact(root, data.get("artifact"))
        if art_state == "mismatch":
            problems.append({"file": rel, "reason": "artifact mismatch: %s" % art_detail})
            continue
        art = data.get("artifact") or {}
        art_path = resolve_artifact(root, art["path"], evidence_dir) if art.get("path") else None
        gate_reason = gate_output_reason(root, art_path, evidence_dir)
        if gate_reason:
            problems.append({"file": rel, "reason": gate_reason})
            continue
        rec = {
            "file": rel,
            "id": data["id"],
            "generated": data["generated"],
            "gitRevision": rev,
            "freshness": fresh,
            "treeDirty": bool(source.get("treeDirty")),
            "artifact": art_state,
            "artifactDetail": art_detail,
            "notes": data.get("notes", ""),
            "resultCount": len(data["results"]),
        }
        if source.get("gitRevisionCurrent"):
            rec["gitRevisionCurrent"] = source["gitRevisionCurrent"]
        if mapped_from:
            rec["gitRevisionMappedFrom"] = mapped_from
        if rev_warnings:
            rec["warnings"] = rev_warnings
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
        "warnings": warnings,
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


GATE_EVIDENCE_DEFAULT = "release/evidence/gate-evidence.json"


def valid_recorded(value):
    """Accept an ISO-8601 timestamp (timezone recommended, naive accepted)."""
    if not isinstance(value, str) or not value.strip():
        return False
    if parse_time(value) is not None:
        return True
    try:
        datetime.datetime.fromisoformat(value.strip())
        return True
    except ValueError:
        return False


def resolve_artifact(root, artifact, evidence_dir=None):
    """Resolve an artifact path against the repo root, then the evidence dir."""
    path = Path(artifact)
    candidates = []
    if path.is_absolute():
        candidates.append(path)
    else:
        candidates.append(Path(root) / path)
        if evidence_dir is not None:
            candidates.append(Path(evidence_dir) / path)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def discover_isos(root, extra=None):
    """Find candidate ISO files: explicit paths, env, release/, repo root, E:\\LuminaOS\\Artifacts."""
    if extra is not None:
        candidates = [Path(p) for p in extra]
    else:
        candidates = []
        env_iso = os.environ.get("LUMINA_ISO")
        if env_iso:
            candidates.extend(Path(p) for p in env_iso.split(os.pathsep) if p)
        dirs = []
        env_dir = os.environ.get("LUMINA_ARTIFACTS_DIR")
        if env_dir:
            dirs.append(Path(env_dir))
        dirs.extend([Path(root) / "release", Path(root)])
        if os.name == "nt" or Path("E:/").exists():
            dirs.append(Path("E:/LuminaOS/Artifacts"))
            dirs.append(Path("E:/LuminaOS-Artifacts"))
        for directory in dirs:
            if directory.is_dir():
                candidates.extend(sorted(directory.glob("*.iso"),
                                         key=lambda p: p.stat().st_mtime, reverse=True))
    seen = set()
    found = []
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except Exception:
            resolved = candidate
        key = str(resolved)
        if resolved.is_file() and key not in seen:
            seen.add(key)
            found.append(candidate)
    return found


def read_gate_evidence(root, path=None, iso_paths=None):
    """Read release/evidence/gate-evidence.json (dict keyed by requirement name).

    An entry counts only when status == "evidenced", evidence is non-empty,
    artifact exists (and is not the release gate's own verdict output),
    recorded is an ISO timestamp, and iso_sha256 matches an ISO found in
    E:\\LuminaOS\\Artifacts, E:\\LuminaOS-Artifacts, release/ or the repository
    root (or the explicit iso_paths list).
    """
    root = Path(root)
    path = Path(path) if path else root / GATE_EVIDENCE_DEFAULT
    if not path.is_absolute():
        path = root / path
    result = {
        "path": display_path(path, root),
        "exists": path.is_file(),
        "entries": {},
        "problems": [],
        "ignored": [],
        "isos": [],
        "valid": 0,
    }
    if not path.is_file():
        return result
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        result["problems"].append({"requirement": None, "reason": "invalid JSON: %s" % exc})
        return result
    if not isinstance(data, dict):
        result["problems"].append({
            "requirement": None,
            "reason": "top-level value must be an object keyed by requirement name",
        })
        return result
    evidenced_entries = [entry for entry in data.values()
                         if isinstance(entry, dict) and entry.get("status") == "evidenced"]
    needed_hashes = set()
    for entry in evidenced_entries:
        value = entry.get("iso_sha256")
        if isinstance(value, str) and SHA256_RE.match(value.lower()):
            needed_hashes.add(value.lower())
    isos = discover_isos(root, iso_paths) if evidenced_entries else []
    iso_hashes = {}
    remaining = set(needed_hashes)
    for iso in isos:
        if not remaining:
            break
        try:
            digest = sha256_file(iso)
        except Exception as exc:
            result["problems"].append({
                "requirement": None,
                "reason": "cannot hash ISO %s: %s" % (display_path(iso, root), exc),
            })
            continue
        iso_hashes[str(iso)] = digest
        remaining.discard(digest)
    result["isos"] = [{"path": display_path(iso, root), "sha256": iso_hashes.get(str(iso))}
                      for iso in isos]
    for requirement, entry in data.items():
        if not isinstance(requirement, str) or not requirement.strip():
            result["problems"].append({
                "requirement": str(requirement),
                "reason": "requirement key must be a non-empty string",
            })
            continue
        if not isinstance(entry, dict):
            result["problems"].append({
                "requirement": requirement,
                "reason": "entry must be an object",
            })
            continue
        status = entry.get("status")
        if status != "evidenced":
            result["entries"][requirement] = {
                "status": status,
                "valid": False,
                "reason": "status is %r (only 'evidenced' counts)" % status,
            }
            continue
        evidence_text = entry.get("evidence")
        artifact = entry.get("artifact")
        recorded = entry.get("recorded")
        iso_sha = entry.get("iso_sha256")
        errors = []
        artifact_path = None
        if not isinstance(evidence_text, str) or not evidence_text.strip():
            errors.append("evidence must be a non-empty string")
        if not isinstance(artifact, str) or not artifact.strip():
            errors.append("artifact must be a non-empty string")
        else:
            artifact_path = resolve_artifact(root, artifact, path.parent)
            if artifact_path is None:
                errors.append("artifact file does not exist: %s" % artifact)
            else:
                gate_reason = gate_output_reason(root, artifact_path, path.parent)
                if gate_reason:
                    errors.append(gate_reason)
        if not valid_recorded(recorded):
            errors.append("recorded must be an ISO-8601 timestamp")
        if not isinstance(iso_sha, str) or not SHA256_RE.match(iso_sha.lower()):
            errors.append("iso_sha256 must be 64 hex characters")
        else:
            iso_sha = iso_sha.lower()
            if not isos:
                errors.append("no ISO found in E:\\LuminaOS\\Artifacts, E:\\LuminaOS-Artifacts, release/ or the repository root to verify iso_sha256")
            elif iso_sha not in iso_hashes.values():
                errors.append("iso_sha256 does not match any ISO found (%s)" % ", ".join(
                    display_path(iso, root) for iso in isos))
        if errors:
            reason = "; ".join(errors)
            result["problems"].append({"requirement": requirement, "reason": reason})
            result["entries"][requirement] = {
                "status": status,
                "valid": False,
                "reason": reason,
            }
        else:
            result["entries"][requirement] = {
                "status": status,
                "valid": True,
                "evidence": evidence_text.strip(),
                "artifact": artifact,
                "artifactPath": display_path(artifact_path, root),
                "recorded": recorded,
                "iso_sha256": iso_sha,
            }
    return result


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
    if not (git_commit_exists(root, rev) and git_rev_reachable(root, rev)):
        mapped = map_revision(load_commit_map(root), rev)
        if mapped:
            data["source"]["gitRevisionCurrent"] = mapped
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
    head = git_head(root)
    cmap = load_commit_map(root, evidence_dir)
    report = {"ok": True, "records": [], "problems": [], "warnings": []}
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
        source = data["source"]
        rev = source["gitRevision"]
        effective, mapped_from, rev_warnings = resolve_revision(root, source, cmap)
        if rev_warnings:
            report["warnings"].append({"file": rel, "warnings": rev_warnings})
        fresh = freshness(root, effective, head)
        art_state, art_detail = verify_artifact(root, data.get("artifact"))
        art = data.get("artifact") or {}
        art_path = resolve_artifact(root, art["path"], evidence_dir) if art.get("path") else None
        gate_reason = gate_output_reason(root, art_path, evidence_dir)
        entry = {
            "file": rel, "id": data["id"], "generated": data["generated"],
            "gitRevision": rev, "freshness": fresh,
            "treeDirty": bool(source.get("treeDirty")),
            "artifact": art_state, "artifactDetail": art_detail,
            "results": [{"check": r["check"], "status": r["status"]} for r in data["results"]],
        }
        if source.get("gitRevisionCurrent"):
            entry["gitRevisionCurrent"] = source["gitRevisionCurrent"]
        if mapped_from:
            entry["gitRevisionMappedFrom"] = mapped_from
        if rev_warnings:
            entry["warnings"] = rev_warnings
        report["records"].append(entry)
        if fresh == "stale":
            reason = "stale: built from %s" % rev[:12]
            if mapped_from:
                reason += " (current-history %s)" % effective[:12]
            reason += ", current HEAD is %s" % ((head or "?")[:12])
            report["problems"].append({"file": rel, "reason": reason})
        if art_state == "mismatch":
            report["problems"].append({"file": rel, "reason": "artifact mismatch: %s" % art_detail})
        if gate_reason:
            report["problems"].append({"file": rel, "reason": gate_reason})
    report["ok"] = not report["problems"]
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for rec in report["records"]:
            print("OK   %s  id=%s  rev=%s  freshness=%s  artifact=%s  results=%d" % (
                rec["file"], rec["id"], rec["gitRevision"][:12], rec["freshness"],
                rec["artifact"], len(rec["results"])))
        for warn in report["warnings"]:
            for text in warn["warnings"]:
                print("WARN %s  %s" % (warn["file"], text))
        for prob in report["problems"]:
            print("FAIL %s  %s" % (prob["file"], prob["reason"]))
        print("Evidence validation: %d record(s), %d problem(s), %d warning(s)" % (
            len(report["records"]), len(report["problems"]), len(report["warnings"])))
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
