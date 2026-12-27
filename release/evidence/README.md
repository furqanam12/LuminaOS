# Release gate evidence

`tools/release-gate.py` has 71 checks. 41 are source-verifiable and pass from
the repository tree; **30 are runtime/installation/hardware checks that are
never inferred from source code**. Those 30 become `evidenced` only when a
valid entry exists in `release/evidence/gate-evidence.json` (or, optionally, a
valid record in `release/evidence/records/` — see `release/EVIDENCE_SCHEMA.md`).

> **Honesty rule:** record only checks that were actually exercised on the
> built ISO. The artifact must be a real log, screenshot or JSON report from
> that run, and `iso_sha256` must be the SHA-256 of the ISO that was validated.
> Do not write an entry for a check that was not run.

## `gate-evidence.json` schema

The file is a JSON object keyed by the **exact requirement string** from
`tools/release-gate.py` (`CHECKS`). Each value is an object:

| Field | Required | Type | Rules |
|---|---|---|---|
| `status` | yes | string | `"evidenced"` or `"pending"`. Only `"evidenced"` can count. |
| `evidence` | yes | string | Non-empty summary of what was observed. Shown in the gate output. |
| `artifact` | yes | string | Path to a log, screenshot or JSON report. Must exist on disk (absolute, relative to the repo root, or relative to `release/evidence/`). |
| `recorded` | yes | string | ISO-8601 timestamp of the run (timezone recommended, e.g. `2026-12-24T18:30:00Z`). |
| `iso_sha256` | yes | string | 64 hex characters (case-insensitive). Must match the SHA-256 of an ISO found in `E:\LuminaOS\Artifacts`, `E:\LuminaOS-Artifacts`, `release/`, or the repository root (or passed with `--iso PATH`). |

An entry counts only when **all** of these hold: `status == "evidenced"`,
`evidence` is non-empty, the `artifact` file exists, `recorded` is an ISO
timestamp, and `iso_sha256` matches a found ISO. Otherwise the check stays
`pending` and the reason is listed under `gateEvidence.problems` in the JSON
output and under "Rejected gate-evidence entries" in the Markdown output.
Entries for checks that are already source-evidenced are ignored (listed under
`gateEvidence.ignored`); unknown requirement names are reported as problems.

### Example

```json
{
  "Clean build succeeds": {
    "status": "evidenced",
    "evidence": "build.sh completed on Debian 13; ISO 2.0 GiB; sha256sum -c passed",
    "artifact": "release/evidence/iso-build.log",
    "recorded": "2026-12-24T18:30:00Z",
    "iso_sha256": "3b74fc2e00000000000000000000000000000000000000000000000000000000"
  },
  "BIOS boot verified": {
    "status": "evidenced",
    "evidence": "VirtualBox BIOS boot reached the live desktop; GRUB menu + LightDM auto-login",
    "artifact": "release/evidence/screenshots/bios-desktop.png",
    "recorded": "2026-12-24T18:45:00Z",
    "iso_sha256": "3b74fc2e00000000000000000000000000000000000000000000000000000000"
  }
}
```

### How to add an entry

1. Run the validation step and save its log/screenshot/JSON under
   `release/evidence/` (or anywhere on disk).
2. Compute the ISO hash: `sha256sum LuminaOS-1.1-amd64.iso` (or
   `Get-FileHash -Algorithm SHA256` on Windows).
3. Add the entry to `release/evidence/gate-evidence.json` keyed by the exact
   requirement string from the table below.
4. Run the gate and check for problems:

```bash
python3 tools/release-gate.py --evidence release/evidence/gate-evidence.json
python3 tools/release-gate.py --json release/evidence/release-gate.json \
  --markdown release/evidence/release-gate.md
```

Useful options: `--evidence PATH` (default `release/evidence/gate-evidence.json`),
`--iso PATH` (repeatable; overrides ISO discovery), `--evidence-dir PATH`
(records directory, default `release/evidence`), `--no-freshness` (skip git
freshness checks for records), `--strict` (exit 1 when not ready).

ISO discovery order when `--iso` is not given: `LUMINA_ISO` (path list),
`LUMINA_ARTIFACTS_DIR`, `release/*.iso`, repository root `*.iso`,
`E:\LuminaOS\Artifacts\*.iso` and `E:\LuminaOS-Artifacts\*.iso` on Windows
hosts.

## Provenance, history rewrites and the gate verdict

- **Build-time revision vs current history.** `source.gitRevision` in a record
  is the build-time hash from the ISO manifest and is never rewritten. The
  repository history was rewritten on 26 December 2026, so the 1.1 ISO's
  `226bf53…` is no longer reachable from any branch; the same tree is
  `591c482…`. `release/evidence/COMMIT-MAP.md` maps every build-time revision
  to its current-history equivalent (verified by identical tree hashes), and
  records carry both (`gitRevision` + `gitRevisionCurrent`). Run
  `python3 tools/evidence.py validate` to see warnings for any recorded
  revision that is not reachable in the current history.
- **The gate verdict is not evidence.** `release-gate.json` and
  `release-gate.md` are the gate's own output, derived from
  `gate-evidence.json` and `records/`. They live under `release/evidence/` for
  convenience, but `tools/evidence.py` rejects any entry or record whose
  artifact is the gate's own verdict. Cite the underlying artifact (log,
  screenshot, JSON report) and `gate-evidence.json`, not the verdict file.
- **Self-attestation limit.** An entry counts when the artifact exists and
  `iso_sha256` matches an ISO on disk; the reader does not parse the artifact
  to confirm the claim. The gate verdict is only as strong as the honesty of
  the entry author.

## The 30 runtime/installation/hardware checks and who records them

`gate-evidence.json` is for the 30 checks whose source condition is `None`
(28 are now evidenced; A-08 and C-11 remain pending hardware). Record each with
the artifact that proves it. Thread roles are the validation areas; the ISO
build thread (LUMI-52) records the build checks.

| ID | Exact requirement string (JSON key) | Record with | Recorded by |
|---|---|---|---|
| A-01 | `Clean build succeeds` | `build.sh` log, ISO checksum, build manifest | ISO build (LUMI-52) |
| A-04 | `BIOS boot verified` | BIOS boot log/screenshot of live desktop | Boot/install validation |
| A-05 | `UEFI boot verified` | UEFI boot log/screenshot of live desktop | Boot/install validation |
| A-06 | `Live desktop functional` | Live-session screenshot + `validate-guest.py` JSON | Boot/install validation |
| A-07 | `Installation to disposable disk verified` | Calamares install log + installed-boot screenshot | Boot/install validation |
| A-08 | `Physical installation verified` | Physical hardware install log/screenshot | Hardware validation |
| A-09 | `Offline installation verified` | Offline install log (no network) | Boot/install validation |
| A-10 | `Post-installation boot verified` | Reboot log/screenshot without ISO attached | Boot/install validation |
| A-13 | `Installation media removal verified` | Log/screenshot of boot after media removal | Boot/install validation |
| C-01 | `1.0 baseline recorded` | 1.0 benchmark JSON + comparison notes | Performance validation |
| C-02 | `1.1 Balanced benchmark recorded` | `luminabench.py --json` Balanced report | Performance validation |
| C-03 | `1.1 Low-power benchmark recorded` | `luminabench.py --json` Low-power report | Performance validation |
| C-05 | `Idle CPU documented` | Idle CPU measurement JSON/log | Performance validation |
| C-06 | `Memory documented` | Memory measurement JSON/log | Performance validation |
| C-07 | `Application launch times measured` | Launch timing JSON/log | Performance validation |
| C-08 | `Frame consistency measured` | Frame/FPS measurement JSON/log | Performance validation |
| C-10 | `Long-duration memory behavior evaluated` | Endurance JSON (2 h+ observed and reviewed) | Endurance validation |
| C-11 | `Battery behavior tested` | Battery test log/screenshot on laptop | Hardware validation |
| D-07 | `Low memory tested` | Low-memory test log/screenshot | Reliability validation |
| D-08 | `Sleep and resume tested` | Suspend/hibernate + resume log/screenshot | Reliability validation |
| D-09 | `Network disconnection tested` | Network-off test log/screenshot | Reliability validation |
| D-12 | `Extended endurance test passed` | Endurance JSON (2 h/8 h/24 h/72 h milestone) | Endurance validation |
| E-02 | `Upgrade workflow tested` | Package upgrade log + before/after versions | Updates validation |
| E-06 | `Previous release artifacts archived` | Archive listing/checksum log | Release validation |
| F-02 | `Desktop shortcuts function correctly` | `.desktop` launch log/screenshot | UX validation |
| F-05 | `Store installation and removal verified` | Store install/remove log/screenshot | UX validation |
| F-08 | `Keyboard navigation verified` | Keyboard traversal log/screenshot | UX/accessibility validation |
| F-09 | `Light and dark themes verified` | Light + dark theme screenshots | UX validation |
| F-10 | `Small-screen layouts verified` | 1366x768 screenshot | UX validation |
| F-11 | `High-resolution display behavior verified` | HiDPI screenshot/log | UX validation |

## Optional: source+runtime checks

29 checks have a passing source condition but also call for runtime
confirmation (for example `Live-session defaults absent from installed system`,
`Screen locking verified`, `Shell recovery tested`, `Accessibility basics
verified`). They are already `evidenced` at level `source` and flagged
`runtimePending: true`. To attach runtime evidence to any of them, write a
schema-valid record with `tools/evidence.py record` (see
`release/EVIDENCE_SCHEMA.md`); the gate then shows `evidenceLevel:
"source+runtime"` and clears `runtimePending`. A `fail` result overrides the
source condition.

## Current state

At the merged `1.1.1` tip (`85ebdab`) the gate reads **40 closed / 29
implemented but untested / 2 pending hardware** (71 checks; 69 of 71 evidenced,
97.18%; compatibility fields: 69 evidenced, 2 pending, 0 failed; 31
`runtimePending`). `gate-evidence.json` holds 30 entries, 28 valid, 0 problems
(A-11 and A-12 are ignored as source checks); `tools/evidence.py validate`
reports 0 valid evidence records and 1 problem — the ISO build record
`release/evidence/records/iso-build-2026-12-25.json` is stale because it was
built from `226bf53` (pre-rewrite hash of `591c482`) and the 1.1.1 post-ISO
fixes changed source after the ISO was built, so A-01 is evidenced from
`gate-evidence.json`. Validation threads add entries as runs complete;
`tools/evidence.py validate` checks the records and warns about any build-time
revision that is not reachable in the current history.
