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

Source implementation and automated validation are complete (1002 checks across
31 suites on branch `1.1.1` at `85ebdab`; 653 checks across 23 suites at
`226bf53`, the 1.1 release state — see `FINAL_SYSTEM_REPORT.md`; 6 versioned
`.deb` packages built on Debian 13). The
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
build, which are **not** in the 1.1 ISO: `e52045d` (LUMI-61: surface swallowed backend error-handling failures),
`ca6169d` (release test assertions for the final ISO docs), `713300d`
(LUMI-60: localize UI strings, fix accessibility gaps, surface UI errors),
`3109216` (LUMI-66: Task Manager Processes page blank fix), `1ab5885`
(LUMI-67: Kali Terminal first-run sudo journal noise; misplaced greeter
`lightdm_greeter_set_resettable()` call that logged a CRITICAL on every
greeter start), `de889e3` (LUMI-71: separate desktop widget cards: tighter
card shadow, wider gap), `9da96df` (LUMI-72: redesigned This PC and Trash
desktop icons), `1327c82` (LUMI-71: match widget glass to the taskbar:
translucent blurred glass), plus the merged `fix/*` branches: `fix/build-pool`
`acf8c6d` (LUMI-88: document the offline build pool, log its status, record
its checksum in the manifest), `fix/gate-honesty` `90fdf8b` (LUMI-80: release
gate reports closed / implemented-untested / pending-hardware),
`fix/ops-hardening` `ccdbbef` (LUMI-82: harden Operation Manager: save retry,
bounded pool, watchdog, archive rotation, word-boundary scrubber, schema
version), `fix/security-docs` `400186e` (LUMI-93: rewrite security docs with
real threat model and enforcement status), `fix/lib-modules` `35eced7`
(LUMI-89: harden remaining src/lib/lumina modules), `fix/a11y` `fe4a06f`
(LUMI-95: accessibility audit and fixes: AT-SPI, labels, focus, contrast),
`fix/ui-audit` `d140f04` (LUMI-99: fix UI blank states, swallowed errors and
empty states), `fix/error-shape` `9754069` (LUMI-123: consistent API error
shape (ok:false + error) and proper statuses), `fix/evidence-tooling`
`61d7df2` (LUMI-91: map rewritten build revision, warn on unreachable
gitRevision, reject gate verdict as evidence), `fix/claims-crashes` `a0e77d7`
(LUMI-84: honest memory numbers and deep-test crash investigation),
`fix/release-runbook` `313f4e4` (1.1.1 release runbook: merge, tag, build,
sign, validate, publish), `fix/final-verify` `bd53e86`/`0931ea4` (1.1.1
verification report and post-snapshot note), `fix/repo-polish` `18ef483`
(LUMI-116: issue and PR templates, SECURITY.md link), `fix/reports-accuracy`
`e25edfb` (LUMI-119: correct FINAL_SYSTEM_REPORT and REPORT against release
evidence), `fix/arch-docs` `67ff10b` (LUMI-121: sync architecture docs and
ADRs with current code), `fix/memory` `68ec1fb` (LUMI-97: memory analysis:
idle RAM 57.2% -> 72.8% and quiet-period +37 MiB/h, not a leak),
`fix/test-audit` `36b8dc6` (LUMI-90: audit test suite and add behavioural
checks), `fix/packaging-review` `5256fe1` (LUMI-108: fix .deb packaging
versioning, contents, maintainer scripts and reproducibility),
`fix/shell-perf` `e0b35b8` (LUMI-105: shell startup/idle performance: splash
first, lazy API import, relaxed polling), `fix/installer-review` `5861d1e`
(LUMI-102: Calamares installer config review: password policy, LVM, welcome,
branding, patchers), `fix/urdu-guide` `23e0379` (LUMI-114: align Urdu user
guide with English guide and real UI), `fix/release-notes` `4446510` (1.1.1
release notes draft), `fix/api-docs` `3da9c63`/`37aaf64` (LUMI-111: API.md
audit and /api/app/open clarification), `fix/merge-dryrun` `13c6bb5`/`6b63eca`
(LUMI-124: merge status table for fix/* branches), `fix/js-errors` `51fa401`
(LUMI-120: handle promise rejections and remove console.error in shell UI JS),
`fix/rtl-i18n` `53dfbe5` (LUMI-96: i18n fallback chain, plural forms and RTL
bidi isolation), `fix/updates-review` `2fea8b8` (LUMI-103: harden update path:
lumina-pkg, updates.py, APT, Update Centre), `fix/backup-review` `d896596`
(LUMI-104: harden backup/restore and snapshot CLI), `fix/asset-audit`
`f775f2b` (LUMI-122: losslessly recompress UI wallpapers and noise texture),
`fix/code-quality` `eb39873` (LUMI-113: static code-quality scan; log silent
excepts and drop unused imports in tools), `fix/real-tests` `4ee4c3a`
(LUMI-86: add pytest API integration tests and mechanical security policy
checks), `fix/runtime-hardening` `a15b9f5` (LUMI-87: harden AI request
timeouts, supervise API server, log greeter errors), `fix/system-overlay`
`483b4b8` (LUMI-101: harden system/ overlay: polkit, udev, autologin, display
setup), `fix/boot-review` `4e22f43` (boot chain review: installed GRUB
recovery entries, live hook mode, btrfs swap setup), `fix/infra-tail`
`5c5abe9` (LUMI-92: harden build/infra helper scripts: atomic writes,
timeouts, traversal, bounded threads), `fix/cli-audit` `a02f826` (LUMI-118:
harden CLI tool error handling), `fix/api-hardening` `d17726d` (LUMI-83:
harden api.py request pool, SSE reaper, rate buckets, imports, locks),
`fix/api-auth` `fbbe16b` (LUMI-81: remove forgeable /api/auth/token bootstrap;
inject token into shell pages), `fix/cross-review`
`3510ec2`/`13183df`/`669c509` (LUMI-107: docs consistency pass and regenerated
gate), `fix/secrets-scan` `2a579b4` (LUMI-112: secrets scan of tracked files
and git history, report), `fix/docs-accuracy` `ff4f976` (LUMI-117: update
ROADMAP, CONTRIBUTING and CODEOWNERS for the 1.1.1 state). `1.1.1` also includes master's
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
