# LuminaOS 1.1 release kit

This directory contains the release-readiness material for LuminaOS 1.1 “Aurora”.

| File | Purpose |
|---|---|
| `RELEASE_NOTES.md` | User-facing summary of changes and known limitations |
| `RELEASE_CHECKLIST.md` | Go/no-go checklist, including guest-only acceptance items |
| `QA_MATRIX.md` | Test-case matrix with current source/guest status |
| `BUILD_AND_ACCEPTANCE.md` | Linux build, checksum, VM and in-guest validation commands |
| `RELEASE_STATUS.md` | Current release status, final ISO facts and pending gates |
| `ARTIFACT_MANIFEST.md` | Built and archived artifacts with checksums |
| `SIGNOFF_TEMPLATE.md` | Final release approval record |
| `EVIDENCE_SCHEMA.md` | Evidence record format, check IDs and how the release gate reads evidence |
| `evidence/schema/lumina-evidence.schema.json` | JSON Schema for evidence records |
| `evidence/gate-evidence.json` | Gate evidence keyed by requirement (ISO SHA-256 + artifact) |
| `evidence/records/` | Validated evidence records consumed by `tools/release-gate.py` |

## Current status

The final 1.1 ISO is built and validated in VirtualBox:
`E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` — 2,653,388,800 bytes, SHA-256
`795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`, manifest
gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`, 2069 packages, built
2026-12-25T21:33:18+0500; `.sha256` and `.manifest.json` sit alongside it, and
older builds are archived in `E:\LuminaOS\Artifacts\archive\`.

Validated on this ISO: BIOS and UEFI live desktop (`tools/validate-guest.py`
38/38, Calculator opens, 65 apps); offline Calamares installation (37/37 jobs
in 14 min 29 s at 2048 MB guest RAM); post-install boot from disk to the
greeter at 1024x768 and the desktop; installation media removal;
`tools/verify-installed-system.py` reports `ok: true`; UX checks F-02, F-08,
F-09, F-10, F-11 and E-02, F-05 pass on the installed system.

Source implementation and automated validation are complete (653 checks across
23 suites at `226bf53`, the 1.1 release state; branch `1.1.1` adds more suites
and tests — see `FINAL_SYSTEM_REPORT.md`; 6 versioned `.deb` packages built on
Debian 13). The
release gate's honest headline is three numbers: **40 closed** (a recorded
passing result exists), **29 implemented but untested** (code/spec exists,
runtime test pending) and **2 pending hardware** (A-08 physical installation,
C-11 battery behavior). 69 of 71 checks have some recorded evidence (97.18%);
of those, 40 are closed with a passing result and 29 are implemented but still
waiting on a runtime test; 2 need physical hardware. The compatibility fields
read 69 evidenced, 2 pending, 0 failed (`NOT READY FOR STABLE`); `evidenced`
means some recorded evidence exists — source-level or runtime — not a runtime
pass. The 12 runtime performance/reliability/endurance checks (C-01, C-02,
C-03, C-05, C-06, C-07, C-08, C-10, D-07, D-08, D-09, D-12) are closed with
passing results from runs on the installed system from the final ISO
(`release/evidence/perf/`, `release/evidence/reliability/`); 31 checks remain
`runtimePending`. Branch `1.1.1` carries the post-ISO fixes for the next
build, which are **not** in the 1.1 ISO: `e52045d` (surface swallowed backend
error-handling failures), `ca6169d` (release test assertions for the final ISO
docs), `713300d` (localize UI strings, fix accessibility gaps, surface UI
errors), `3109216`
(Task Manager Processes page blank fix), `1ab5885` (Kali Terminal first-run
sudo journal noise; misplaced greeter `lightdm_greeter_set_resettable()` call
that logged a CRITICAL on every greeter start), `de889e3` (separate desktop
widget cards: tighter card shadow, wider gap), `9da96df` (redesigned This PC
and Trash desktop icons), `1327c82` (match widget glass to the taskbar:
translucent blurred glass), `acf8c6d` (document the offline build pool, log
its status, record its checksum in the manifest), `90fdf8b` (release gate
reports closed / implemented-untested / pending-hardware), `ccdbbef` (harden
Operation Manager: save retry, bounded pool, watchdog, archive rotation,
word-boundary scrubber, schema version), and `400186e` (rewrite security docs
with real threat model and enforcement status). `1.1.1` also includes master's
release-state docs and evidence (merge `20d447e`); `master` is the release
state. See
`RELEASE_STATUS.md`
for the current status and required next steps.

The release gate (`tools/release-gate.py`) reads evidence from
`release/evidence/gate-evidence.json` and evidence records from
`release/evidence/records/` (format documented in `EVIDENCE_SCHEMA.md`). Record
evidence with `python3 tools/evidence.py record ...`, validate with
`python3 tools/evidence.py validate`, then re-run the gate. Do not mark the
release complete until `RELEASE_CHECKLIST.md` is finished and
`SIGNOFF_TEMPLATE.md` is approved.
