# LuminaOS release evidence schema

The stable release gate (`tools/release-gate.py`) has 71 checks in six groups.
Source checks are evaluated from the repository tree. Runtime, installation,
hardware and measurement checks are **never** inferred from source code: they
are resolved only from evidence records that validate against the schema in
`release/evidence/schema/lumina-evidence.schema.json`.

**Current state at the merged `1.1.1` tip (`85ebdab`):** 40 closed / 29
implemented but untested / 2 pending hardware; 69 of 71 checks evidenced
(97.18%); compatibility fields 69 evidenced, 2 pending, 0 failed; 31
`runtimePending`; 28 valid gate-evidence entries, 0 problems; 0 valid evidence
records, 1 problem (the stale ISO build record); verdict `NOT READY FOR
STABLE`.

> **Honesty rule:** an evidence record is a claim about a real run. Do not
> write a `pass` result for a check that was not actually exercised. Use
> `inconclusive` when a run happened but cannot prove the requirement (for
> example a 3-second endurance smoke run), and `fail` when the requirement was
> exercised and did not hold. A `fail` always overrides a `pass`.

## Where records live

- `release/evidence/gate-evidence.json` — the simple keyed file for the 30
  runtime/installation/hardware checks: a dict keyed by exact requirement name with
  `status`, `evidence`, `artifact`, `recorded` and `iso_sha256`. An entry
  counts only when the artifact exists and `iso_sha256` matches a found ISO.
  See `release/evidence/README.md` for the schema, the 30 check keys and which
  validation thread records each one.
- `release/evidence/records/*.json` — canonical location for full evidence
  records; every JSON file there is treated as an evidence record and
  validated.
- `release/evidence/*.json` — top-level files are read only when they declare
  `"format": "lumina-evidence"`. Producer outputs such as `endurance.json`,
  `luminabench.json`, `journeys.json`, `installed-check.json` and the gate's
  own `release-gate.json` are ignored by the reader.

The reader is `tools/evidence.py`; the gate imports it. Both are pure Python
standard library (no third-party packages). The gate reads both channels: a
valid `gate-evidence.json` entry or a valid, fresh record can evidence a
runtime check; `fail` always wins over `pass`.

## Record format (version 1)

```json
{
  "format": "lumina-evidence",
  "version": 1,
  "id": "iso-build-2026-12-24",
  "generated": "2026-12-24T18:30:00Z",
  "source": {
    "gitRevision": "05e78d57300ea303f7f7927a144f04c45d133663",
    "treeDirty": false,
    "host": "build-host",
    "platform": "Linux-6.12.117+deb13-amd64-x86_64-with-glibc2.41",
    "kernel": "6.12.117+deb13-amd64"
  },
  "artifact": {
    "path": "LuminaOS-1.1-amd64.iso",
    "sha256": "3b74fc2e00000000000000000000000000000000000000000000000000000000",
    "bytes": 2147483648
  },
  "results": [
    {"check": "A-01", "status": "pass", "detail": "build.sh completed; ISO 2.0 GiB"},
    {"check": "A-02", "status": "pass", "detail": "release/build-manifest.json written"},
    {"check": "A-04", "status": "pass", "detail": "BIOS boot reached the live desktop"}
  ],
  "attachments": ["release/evidence/iso-build.log"],
  "notes": "Built on Debian 13; GPG signing not enabled for this run."
}
```

| Field | Required | Type | Rules |
|---|---|---|---|
| `format` | yes | string | Must be `lumina-evidence`. |
| `version` | yes | integer | Must be `1`. |
| `id` | yes | string | Slug `^[a-z0-9][a-z0-9._-]{0,79}$`; filename stem recommended. |
| `generated` | yes | string | ISO-8601 timestamp with timezone (`Z` or `±HH:MM`). |
| `source` | yes | object | `gitRevision` required (7–40 lowercase hex); optional `gitRevisionCurrent` (7–40 lowercase hex, same tree in the current history after a rewrite), `treeDirty` (bool), `host`, `platform`, `kernel`, `buildHost` (strings). No other fields. |
| `artifact` | no | object | Optional `path` (non-empty string), `sha256` (64 lowercase hex), `bytes` (non-negative integer). No other fields. |
| `results` | yes | array | Non-empty. Each item: `check` (gate ID), `status` (`pass` / `fail` / `inconclusive`), optional `detail` (string), `measurements` (object), `attachments` (array of strings). No other fields. |
| `attachments` | no | array | Supporting file paths (logs, screenshots, JSON reports). |
| `notes` | no | string | Free-form notes or limitations. |

Unknown fields are rejected so typos (for example `"stat": "pass"`) cannot
silently weaken a record. The JSON Schema file mirrors these rules for
external editors and CI.

## Check IDs

Every result names one of the 71 gate checks. `Evidence needed` shows whether
the source condition is sufficient (`source (sufficient)`) or whether runtime
evidence is also required (`source + runtime evidence`, `runtime evidence`).
`runtimePending` in the gate output counts checks that still lack passing
runtime evidence.

### A. Build and installation
| ID | Requirement | Evidence needed |
|---|---|---|
| A-01 | Clean build succeeds | runtime evidence |
| A-02 | Build manifest recorded | source + runtime evidence |
| A-03 | Release artifacts authenticated | source + runtime evidence |
| A-04 | BIOS boot verified | runtime evidence |
| A-05 | UEFI boot verified | runtime evidence |
| A-06 | Live desktop functional | runtime evidence |
| A-07 | Installation to disposable disk verified | runtime evidence |
| A-08 | Physical installation verified | runtime evidence |
| A-09 | Offline installation verified | runtime evidence |
| A-10 | Post-installation boot verified | runtime evidence |
| A-11 | Live-session defaults absent from installed system | source + runtime evidence |
| A-12 | Correct personal account created | source + runtime evidence |
| A-13 | Installation media removal verified | runtime evidence |
| A-14 | Unsupported installation scenarios documented | source (sufficient) |

### B. Security
| ID | Requirement | Evidence needed |
|---|---|---|
| B-01 | Authorization model documented | source (sufficient) |
| B-02 | Sensitive system operations appropriately authorized | source + runtime evidence |
| B-03 | Privileged Store operations reviewed | source (sufficient) |
| B-04 | Session isolation reviewed | source + runtime evidence |
| B-05 | WebKit security configuration verified | source + runtime evidence |
| B-06 | Login protection verified | source + runtime evidence |
| B-07 | Screen locking verified | source + runtime evidence |
| B-08 | Installed credentials protected | source + runtime evidence |
| B-09 | Software sources documented | source (sufficient) |
| B-10 | Security update delivery established | source + runtime evidence |
| B-11 | Security reporting process established | source (sufficient) |
| B-12 | Private information excluded from routine diagnostics | source (sufficient) |

### C. Performance
| ID | Requirement | Evidence needed |
|---|---|---|
| C-01 | 1.0 baseline recorded | runtime evidence |
| C-02 | 1.1 Balanced benchmark recorded | runtime evidence |
| C-03 | 1.1 Low-power benchmark recorded | runtime evidence |
| C-04 | Independent measurement corroborates results | source + runtime evidence |
| C-05 | Idle CPU documented | runtime evidence |
| C-06 | Memory documented | runtime evidence |
| C-07 | Application launch times measured | runtime evidence |
| C-08 | Frame consistency measured | runtime evidence |
| C-09 | Wallpaper memory evaluated | source + runtime evidence |
| C-10 | Long-duration memory behavior evaluated | runtime evidence |
| C-11 | Battery behavior tested | runtime evidence |
| C-12 | Performance claims supported by evidence | source (sufficient) |

### D. Reliability
| ID | Requirement | Evidence needed |
|---|---|---|
| D-01 | Application failure handling verified | source + runtime evidence |
| D-02 | Shell recovery tested | source + runtime evidence |
| D-03 | Settings recovery tested | source + runtime evidence |
| D-04 | Unsaved document recovery tested | source + runtime evidence |
| D-05 | Interrupted file operation behavior tested | source + runtime evidence |
| D-06 | Low storage tested | source + runtime evidence |
| D-07 | Low memory tested | runtime evidence |
| D-08 | Sleep and resume tested | runtime evidence |
| D-09 | Network disconnection tested | runtime evidence |
| D-10 | Safe graphics tested | source + runtime evidence |
| D-11 | Minimal desktop tested | source + runtime evidence |
| D-12 | Extended endurance test passed | runtime evidence |

### E. Updates and maintenance
| ID | Requirement | Evidence needed |
|---|---|---|
| E-01 | Desktop packages versioned | source + runtime evidence |
| E-02 | Upgrade workflow tested | runtime evidence |
| E-03 | Update history available | source (sufficient) |
| E-04 | Failed update recovery tested | source + runtime evidence |
| E-05 | Release channels documented | source (sufficient) |
| E-06 | Previous release artifacts archived | runtime evidence |
| E-07 | Support lifecycle documented | source (sufficient) |
| E-08 | Backup restoration verified | source + runtime evidence |
| E-09 | Software inventory recorded | source + runtime evidence |

### F. User experience
| ID | Requirement | Evidence needed |
|---|---|---|
| F-01 | No misleading placeholder features | source + runtime evidence |
| F-02 | Desktop shortcuts function correctly | runtime evidence |
| F-03 | Files operations reliable | source + runtime evidence |
| F-04 | Settings reflect actual system state | source (sufficient) |
| F-05 | Store installation and removal verified | runtime evidence |
| F-06 | Task Manager accurately reports supported statistics | source + runtime evidence |
| F-07 | Accessibility basics verified | source + runtime evidence |
| F-08 | Keyboard navigation verified | runtime evidence |
| F-09 | Light and dark themes verified | runtime evidence |
| F-10 | Small-screen layouts verified | runtime evidence |
| F-11 | High-resolution display behavior verified | runtime evidence |
| F-12 | Known limitations documented | source (sufficient) |

## Validation, freshness and artifacts

A record is accepted only when all of these hold:

1. **Schema validation** — all rules in the table above, including known check
   IDs and allowed status values.
2. **Freshness** — `source.gitRevision` must be the current `git HEAD`, or an
   ancestor of it whose only later commits touch non-build paths
   (`current` / `non-build-commits`). Non-build paths are `release/**`,
   `docs/**`, `.github/**`, the top-level documentation files (`README.md`,
   `KNOWN-ISSUES.md`, `FINAL_SYSTEM_REPORT.md`, `CHANGELOG.md`, `ROADMAP.md`,
   `CONTRIBUTING.md`, `TROUBLESHOOTING.md`, `CODEOWNERS`), and the evidence
   tooling (`tools/evidence.py`, `tools/release-gate.py`,
   `tools/test-pyramid.py`, `tools/test-release.py`, `tools/run-tests.sh`).
   Any change to `build.sh`,
   `src/`, `system/`, `packaging/`, `virtualbox/` or other build inputs makes
   older evidence `stale`, and it is rejected. When the gate runs outside a
   git checkout (source archive), freshness is reported as `unverified` and
   the record is still validated; pass `--no-freshness` to skip the check
   explicitly.
3. **Artifact integrity** — when `artifact.path` exists on disk, `bytes` and
   `sha256` must match; a mismatch rejects the record. When the artifact is
   not present (for example an ISO stored on another disk), the record is
   accepted with artifact state `not-present`; `unhashed` means the file
   exists but no hash was recorded.

`source.treeDirty: true` is accepted but flagged in the gate output and in
each check's evidence reference. It is set when uncommitted changes exist
outside the non-build paths above, so uncommitted evidence/tooling/docs edits
do not mark a build dirty. Build evidence from a clean source tree.

Rejected records are listed under `evidence.problems` in the JSON output and
under "Rejected evidence records" in the Markdown output. They never count
toward a check.

## How the gate resolves a check

For each check the gate combines the source condition (if any) with all valid
results for that check ID:

| Situation | Gate status | `evidenceLevel` |
|---|---|---|
| Source condition fails, or any valid result is `fail` | `failed` | `none` |
| Source condition passes and a valid result is `pass` | `evidenced` | `source+runtime` |
| Source condition passes, no runtime result (source-sufficient check) | `evidenced` | `source` |
| Source condition passes, no runtime result (runtime also required) | `evidenced` | `source`, `runtimePending: true` |
| No source condition and a valid result is `pass` | `evidenced` | `runtime` |
| No source condition and only `inconclusive` results | `pending` | `none` |
| No source condition and no valid results | `pending` | `none` |

`fail` wins over `pass` across records. `inconclusive` never counts as a pass.
The gate is `READY FOR STABLE` only when all 71 checks are `evidenced` and none
are `failed`; otherwise it prints `NOT READY FOR STABLE`.

Each check also carries a `readiness` bucket — `closed` (a recorded passing
result exists), `implemented_untested` (code/spec exists and the source
condition holds, but the runtime test is still pending) or `pending_hardware`
(requires physical hardware: A-08, C-11). The gate reports the three-number
headline (`closed`, `implementedUntested`, `pendingHardware`) at top level, per
group and in a `readiness` object. The compatibility fields (`evidenced`,
`pending`, `failed`) are kept: `evidenced` means some recorded evidence exists
(source-level or runtime), not that every check has a passing runtime result.

## Recording evidence

Use the recorder so revision, timestamp, host facts and artifact hashes are
filled in automatically:

```bash
# Build evidence (one record, several checks)
python3 tools/evidence.py record --id iso-build-2026-12-24 \
  --result "A-01=pass:build.sh completed; ISO 2.0 GiB" \
  --result "A-02=pass:release/build-manifest.json written" \
  --artifact LuminaOS-1.1-amd64.iso \
  --attachment release/evidence/iso-build.log

# Boot / live-session evidence
python3 tools/evidence.py record --id live-boot-bios \
  --result "A-04=pass:BIOS boot reached the live desktop" \
  --result "A-06=pass:desktop, dock, top bar and Control Centre rendered" \
  --attachment release/evidence/live-boot-bios.log

# Validate every record in release/evidence/
python3 tools/evidence.py validate

# Re-run the gate
python3 tools/release-gate.py --json release/evidence/release-gate.json \
  --markdown release/evidence/release-gate.md
```

`--result` takes `CHECK=STATUS[:DETAIL]` and may be repeated. `--out` defaults
to `release/evidence/records/<id>.json`. `--git-rev` overrides the recorded
revision when the evidence is written from a different checkout than the one
that built the artifact.

## History rewrites and the commit map

`source.gitRevision` is the build-time revision and is never rewritten: it is
the hash recorded in the ISO manifest (for the 1.1 ISO, `226bf53…`). The
repository history was rewritten on 26 December 2026 to remove a tooling
co-author trailer, so that hash is no longer reachable from any branch. The
same tree is `591c482…` in the current history.

- `release/evidence/COMMIT-MAP.md` maps every build-time revision to its
  current-history equivalent, verified by identical tree hashes.
- A record keeps `source.gitRevision` as the build-time hash and adds
  `source.gitRevisionCurrent` with the current-history equivalent. Freshness is
  evaluated against the current-history revision (and the tree hashes are
  compared when both commit objects exist). If `gitRevisionCurrent` is absent,
  the map entry is used as the fallback.
- `python3 tools/evidence.py validate` warns (`WARN …`) when a recorded
  `gitRevision` is not reachable in the current history and points at
  `release/evidence/COMMIT-MAP.md`. The warning is informational when a
  mapping resolves the revision; without a mapping the record is `stale` and
  rejected as before.
- `tools/ux-evidence.py` records the same pair in its report (`source` block)
  from `/usr/share/lumina/build-info.json` and its embedded `COMMIT_MAP`.

## The gate verdict is not evidence

`release/evidence/release-gate.json` and `release/evidence/release-gate.md` are
the gate's own output, derived from `gate-evidence.json` and the records. They
are not evidence: `tools/evidence.py` rejects a gate-evidence entry or record
whose artifact is the gate's own verdict (`release-gate.json` /
`release-gate.md`). Cite the underlying artifact (log, screenshot, JSON report)
and `gate-evidence.json`, not the verdict file.

## Producer mapping

| Evidence | Producer | Typical checks |
|---|---|---|
| ISO build, checksum, manifest | `tools/build-release.sh` / `sudo bash build.sh` | A-01, A-02, A-03, E-01, E-09 |
| BIOS / UEFI boot and live desktop | VirtualBox/QEMU boot + screenshots/logs | A-04, A-05, A-06, D-10, D-11 |
| Installer run and installed boot | Calamares install + reboot | A-07, A-09, A-10, A-11, A-12, A-13 |
| Guest validation | `python3 tools/validate-guest.py` inside the guest | A-06, A-11, F-02, F-05, F-07 |
| Installed-system check | `python3 tools/verify-installed-system.py --root /` | A-11 |
| Benchmarks | `python3 tools/luminabench.py --quick --json ...` | C-02, C-03, C-05, C-06, C-07, C-08, C-09 |
| Endurance | `python3 tools/endurance.py --duration 7200 --json ...` | C-10, D-12 |
| Hardware certification | `python3 tools/hw-cert.py` | C-11, A-08 |
| Security runtime checks | polkit prompt, two-session, lock, PAM tests | B-02, B-04, B-05, B-06, B-07, B-08, B-10 |
| Reliability runtime checks | crash injection, restore, low storage/memory, suspend, network | D-01..D-09 |
| UX runtime checks | keyboard traversal, themes, 1366x768, HiDPI, Store install/remove | F-01..F-11 |

## Limits

- Evidence records are local files, not cryptographically signed. They record
  what a run claims; the ISO signature (`tools/sign-iso.sh`) and the build
  manifest establish artifact authenticity separately.
- A record with `status: "pass"` for a check that was not actually exercised is
  a false claim. Review the `detail` and attachments before accepting a record.
- The gate never upgrades a check from a producer output alone (for example
  `endurance.json` with verdict `inconclusive`); a human or script must write
  an evidence record with the appropriate status.
- `gate-evidence.json` entries are self-attested: the reader checks that the
  artifact file exists and that `iso_sha256` matches an ISO on disk, but it
  does not parse the artifact to confirm the claim. The gate verdict is a
  derived summary of those claims, not independent proof.
