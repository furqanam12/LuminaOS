# LuminaOS 1.1 release status

**Status:** final ISO built and validated in VirtualBox; release gate **NOT READY FOR STABLE** — **40 closed** (a recorded passing result exists), **29 implemented but untested** (code/spec exists, runtime test pending), **2 pending hardware** (A-08 physical installation, C-11 battery behavior). 69 of 71 checks have some recorded evidence (97.18%); of those, 40 are closed with a passing result and 29 are implemented but still waiting on a runtime test; 2 need physical hardware. Compatibility fields: 69 evidenced, 2 pending, 0 failed (`evidenced` means some recorded evidence exists — source-level or runtime — not a runtime pass).

**Updated:** 27 December 2026

## Final ISO

| Field | Value |
|---|---|
| Path | `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| Size | 2,653,388,800 bytes |
| SHA-256 | `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993` |
| Manifest gitRevision | `226bf531f3c5fbeed9d32e916b1178b696ef0e1c` |
| Packages | 2069 |
| Built | 2026-12-25T21:33:18+0500 |

`LuminaOS-1.1-amd64.iso.sha256` and `LuminaOS-1.1-amd64.iso.manifest.json` sit alongside the ISO. Older builds are archived in `E:\LuminaOS\Artifacts\archive\`: the 2025-11-20 release and the earlier 1.1 builds `1fe92a0`, `42ed9f86` and `ea06af85`.

**Release state:** `master` is the release state — the final ISO `795b7ae8`
(gitRevision `226bf53`) plus evidence, documentation and test updates only.
Branch `1.1.1` carries the post-ISO fixes for the next build, which are
**not** in the 1.1 ISO: `e52045d` (LUMI-61: surface swallowed backend error-handling failures),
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
ROADMAP, CONTRIBUTING and CODEOWNERS for the 1.1.1 state). `1.1.1` also includes master's release-state docs and
evidence (merge `20d447e`).

Fixes in this ISO compared with the earlier `42ed9f86` build:

- `GRUB_GFXMODE` includes 1024x768 and `GRUB_GFXPAYLOAD_LINUX=keep` is set, so the installed system boots from disk to the greeter at 1024x768.
- `lumina-live-cleanup` removes `/home/*/Desktop/Install LuminaOS.desktop`, so the installer shortcut does not leak into the installed desktop.
- polkit `allow_gui` annotation for `lumina-pkg`, so Store install/remove and Update Centre work on installed systems.

## Validated on the final ISO (`795b7ae8`)

- BIOS and UEFI live desktop: `tools/validate-guest.py` 38/38, Calculator opens, 65 apps.
- Offline Calamares installation: 37/37 jobs in 14 min 29 s at 2048 MB guest RAM.
- Post-install boot from disk to the greeter at 1024x768 and the desktop.
- Installation media removal; `tools/verify-installed-system.py` reports `ok: true`.
- UX checks F-02, F-08, F-09, F-10, F-11 and E-02, F-05 pass on the installed system.
- Installed-system performance and reliability: C-01, C-02, C-03, C-05, C-06,
  C-07, C-08, C-10, D-07, D-08, D-09 and D-12 closed with passing results from
  runs on the installed system (`release/evidence/perf/`,
  `release/evidence/reliability/`).

**Runtime deep test** (report `LUMI-63`,
`~/.capy/artifacts/captain-captain/reports/LUMI-63.md`): on the installed
system 58/65 apps pass, 28/28 Settings pages pass, and notifications, search,
Start, Control Centre and the command palette pass; on the live session 53/65
apps pass (the 12 live fails are slow-start / harness-limit cases on the 2 GB
live VM, no crashes). One real shipped defect was found — Task Manager ->
Processes page blank (`3109216` on branch `1.1.1`) — plus minor Kali Terminal
first-run sudo journal noise and a greeter CRITICAL log line (`1ab5885` on
branch `1.1.1`); none of these fixes are in the 1.1 ISO.

## Memory and endurance (honest numbers)

- **2 h endurance run (C-10, D-12) — `observed`, not a pass.** Quiet window
  18:00–19:14Z (149 samples, 74 min) on the installed 1.1 system: memory
  914.2 → 983.2 MiB, OLS **+36.8 MiB/h (95% CI ±6.2, R² 0.48)**, Theil–Sen
  +32.2 MiB/h, endpoint +69.0 MiB (+56.0 MiB/h). The whole-run linear trend
  (−316.95 MiB/h) is dominated by test apps closing in the first ~45 min and
  is not evidence of memory being freed. The quiet rise is not monotonic
  (+68 MiB step at 18:12–18:13Z with 18–30% CPU, then decay to ~942 MiB and a
  slow climb; last 15 min flat at −3.2 MiB/h); processes (140–144) and FDs
  (4480–4640) stayed flat; the run ended 430 MiB below its start. **Not proven
  to be a leak** — no per-process attribution and only 74 min of quiet data;
  an 8 h+ run with per-process sampling is needed. The run must not be
  described as showing flat memory.
- **Idle RAM is up from 1.0:** 72.8% used (1436 MiB) balanced / 74.0%
  (1460 MiB) low-power vs 57.2% (1128 MiB) on 1.0 — about 310–315 MiB more at
  idle (23 lumina/WebKit processes, PSS 1136.7 MiB, vs 6 processes on 1.0);
  1.1 swaps (315 MiB swapped at the environment snapshot).
- **Deep-test cases that are not crashes:** Thunderbird's "window disappeared"
  on the installed system was a harness timing race (first-run window replaced
  during settle; process alive, main window on screen, closed cleanly via the
  API); on live it was a slow start on 2 GB. Android apps' "process not alive"
  is expected: Waydroid is not installed on a default install and
  `lumina-android` exits 1 with a notification to run Android setup in the
  Compatibility Wizard. Details in `KNOWN-ISSUES.md`.

## Completed

- Security overhaul: per-session token auth, in-process `/api/ai/*` with fixed
  allowlist, live/installed separation and cleanup, trusted light-locker/LightDM
  lock, Privacy Centre and Security Centre.
- Reliability: Operation Manager / Activity Centre, atomic settings with
  reversible revisions, verified backup/restore, 5-level Lumina Rescue and GRUB
  recovery entries, Notepad draft recovery, supervised xfwm4 and WebKit crash
  recovery.
- Packaging and updates: 6 versioned `.deb` packages built on Debian 13
  (`packaging/build-packages.sh`), repository prototype built (unsigned in the
  recorded run; signing supported via `LUMINA_REPO_GPG_KEY`), Update Centre with
  interrupted-update repair, SBOM/manifest tooling.
- Desktop and apps: Prism design system, Spaces, Lens, 2487-key English/Urdu
  catalogue wired across all 26 pages with RTL/Nastaliq and `Name[ur]` desktop
  entries, backend-generated strings localized (Store, Security Centre,
  notifications, Privacy Centre, settings search), Data Saver, Store
  verification records, Compatibility Centre, 18-field hardware certification
  DB, accessibility (Orca/AT-SPI, AccessX, high contrast, 125% scale, keyboard
  navigation), touchpad/pointer settings, Urdu xkb layout.
- Documentation: 11 ADRs, 10 security policies, ownership/CODEOWNERS, roadmap,
  known issues, Prism design system, motion system, graphics compatibility
  matrix, English and Urdu user guides, technical deliverables traceability,
  and the release evidence schema (`release/EVIDENCE_SCHEMA.md`).
- Automated source validation: `bash tools/run-tests.sh` passes **1002 checks**
  across 31 suites on Windows at `85ebdab` (branch `1.1.1`, post-ISO fixes);
  653 checks across 23 suites at `226bf53` (the 1.1 release state) — see
  `FINAL_SYSTEM_REPORT.md`. The last
  full Debian 13 guest run
  (`Linux luminaos-pc 6.12.117+deb13-amd64`) passed 389 checks and predates the
  final fix rounds; a re-run on the installed 1.1 system is still pending.
- Release gate (`tools/release-gate.py`): 71 checks — **40 closed**, **29
  implemented but untested**, **2 pending hardware**; 69 of 71 checks have some
  recorded evidence (97.18%). Compatibility fields: **69 evidenced, 2 pending,
  0 failed** (`NOT READY FOR STABLE`); 31 checks are flagged `runtimePending`.
  `evidenced` means some recorded evidence exists (source-level or runtime),
  not that every check has a passing runtime result. Runtime checks are
  resolved from validated evidence in `release/evidence/gate-evidence.json`
  (28 valid entries); the ISO build record in `release/evidence/records/` is
  reported stale on this branch (recorded revision `226bf53` is the pre-rewrite
  hash of `591c482`, and the 1.1.1 post-ISO fixes changed source after the ISO
  was built), so A-01 is evidenced from `gate-evidence.json`; schema and guide
  in `release/EVIDENCE_SCHEMA.md` and `release/evidence/README.md`.
- Evidence logs, screenshots and JSON are in `release/evidence/`.

## Pending (not completed)

- **Physical hardware** — A-08 (physical installation) and C-11 (battery
  behavior) are the 2 pending-hardware gate checks; they require real hardware
  and remain pending. Physical hardware validation is pending; the hardware
  certification database has no verified records yet. No physical hardware or
  battery testing has been performed.
- **Runtime security validation** — polkit prompts, light-locker crash/VT-switch
  and two concurrent sessions (the B checks are implemented but untested;
  runtime verification is pending).
- **GPG-signed release artifact** — signing/verification tooling exists, but no
  signed ISO has been published.
- **Debian guest test re-run** — the last full `tools/run-tests.sh` run on
  Debian 13 was 389 checks before the final fix rounds.

## Required next action

Close the 29 implemented-but-untested runtime checks; validate A-08 (physical
installation) and C-11 (battery behavior) on physical hardware; GPG-sign the
ISO before publication; complete runtime security validation, re-run
`tools/run-tests.sh` on the installed 1.1 system, and complete
`release/RELEASE_CHECKLIST.md` and `release/SIGNOFF_TEMPLATE.md`.
After any new evidence, validate with `python3 tools/evidence.py validate` and
re-run
`python3 tools/release-gate.py --json release/evidence/release-gate.json --markdown release/evidence/release-gate.md`.

A non-destructive WSL2-on-E: workflow is available under `release/wsl2/` if a
Linux build host is needed.
