# LuminaOS 1.1.1 verification report

**Verified commit:** `85ebdab8418c5c81430bf7e6d5a20a3de8696146` — branch `1.1.1`, final
merged tip (all 41 `fix/*` branches merged; base `master` at `3caa2ff`, the 1.1 release
state).
**Verification branch / worktree:** `fix/final-docs` in `E:/LuminaOS/Source/wt-final-docs`
(created from `1.1.1`; canonical tree untouched, nothing pushed).
**Date:** 27 December 2026 (PKT).
**Host:** Windows x86_64 device `DESKTOP-J2OFNCU`, git-bash, Python 3.12.10, Node.js.
**Scope:** the merged `1.1.1` state only. No ISO build, no VM boot, no hardware tests.

## What was run

1. `bash tools/run-tests.sh` — the full local suite (syntax checks + every Python/JS suite).
2. `python tools/release-gate.py --json release/evidence/release-gate.json --markdown release/evidence/release-gate.md` — the 71-check release gate.
3. `python tools/evidence.py validate` — evidence record validation.
4. Docs consistency check across `README.md`, `KNOWN-ISSUES.md`, `FINAL_SYSTEM_REPORT.md`,
   `REPORT.md`, `CONTRIBUTING.md`, `docs/TECHNICAL-DELIVERABLES.md`, `release/README.md`,
   `release/RELEASE_STATUS.md`, `release/RELEASE_NOTES.md`, `release/RELEASE_NOTES_1.1.1.md`,
   `release/RELEASE_CHECKLIST.md`, `release/QA_MATRIX.md`, `release/BUILD_AND_ACCEPTANCE.md`,
   `release/ARTIFACT_MANIFEST.md`, `release/EVIDENCE_SCHEMA.md`, `release/VERIFICATION-1.1.1.md`,
   `release/MERGE-STATUS.md`, `release/RELEASE_RUNBOOK_1.1.1.md`, `CHANGELOG.md` and
   `release/evidence/README.md`, compared against the fresh gate output, the committed gate
   evidence, the ISO `.sha256` / manifest, and the git history.

## Full suite — PASS

`bash tools/run-tests.sh` exited 0: **1002 checks passed across 31 suites** (about 6 min wall
clock on this host). No failures. Two tests were skipped for host reasons (expected on
Windows):

- `tools/test-platform.py` — `test_client_hands_request_to_zygote_socket`: skipped
  "AF_UNIX sockets unavailable".
- `tools/test-systemd-units.py` — `test_systemd_analyze_verify`: skipped
  "systemd-analyze / installed LuminaOS units not available on this host".

| Suite | Checks | Result |
|---|---:|---|
| Security regression (`test-security.py`) | 91 | OK |
| Update path security (`test-updates-security.py`) | 25 | OK |
| Security policy (`test-security-policy.py`) | 27 | OK |
| Security policy enforcement (`check-policies.py`) | 3 | OK |
| Module import smoke (`test-import-smoke.py`) | — | OK |
| Feature tests (`test-features.py`) | 49 | OK |
| Platform module tests (`test-platform.py`) | 85 | OK (1 skipped) |
| Systemd unit and drop-in tests (`test-systemd-units.py`) | 10 | OK (1 skipped) |
| First-boot swapfile / hibernation (`test-swap-setup.py`) | 11 | OK |
| Stage 2 (`test-stage2.py`) | 17 | OK |
| Stage 3 (`test-stage3.py`) | 12 | OK |
| Stage 4 (`test-stage4.py`) | 10 | OK |
| Stage 5 (`test-stage5.py`) | 12 | OK |
| Stage 6 (`test-stage6.py`) | 42 | OK |
| QA pyramid tools (`test-pyramid.py`) | 29 | OK |
| AI Assistant (`test-ai.py`) | 27 | OK |
| Installer (`test-installer.py`) | 17 | OK |
| Release tests (`test-release.py`) | 10 | OK |
| Motion contract (`test-motion.py`) | 32 | OK |
| API error-shape consistency (`test-error-shape.py`) | 15 | OK |
| Performance, Python (`test-performance.py`) | 154 | OK |
| Performance, JavaScript (`test-performance.js`) | 30 | OK |
| Built-in app pages (`test-apps.py`) | 16 | OK |
| Hardware / i18n completeness (`test-hardware.py`) | 25 | OK |
| Accessibility audit (`a11y-audit.py`) | 22 | OK |
| Stability and error handling (`test-stability.py`) | 43 | OK |
| Lib module hardening (`test-lib-modules.py`) | 44 | OK |
| Backend i18n (`test-i18n.py`) | 30 | OK |
| Static code-quality scan (`test-code-quality.py`) | 21 | OK |
| API integration (`test-api-integration.py`) | 9 | OK |
| CLI tool error handling (`test-cli-tools.py`) | 55 | OK |
| Build/infra helper tools (`test-infra-tools.py`) | 29 | OK |
| **Total** | **1002** | **31 suites, exit 0** |

The count is 1002 rather than the 653 recorded for `226bf53` because the merged `fix/*`
branches added new suites and tests (see `release/RELEASE_NOTES_1.1.1.md`).

## Release gate — matches the committed evidence

Fresh run at `85ebdab`:

```
Release gate: 71 checks — 69 evidenced, 2 pending, 0 failed
Readiness: 40 closed, 29 implemented but untested, 2 pending hardware
Evidenced: 69 of 71 checks have some recorded evidence (97.18%)
Runtime verification pending: 31 check(s)
Gate evidence: 28 valid entries, 0 problem(s) (release/evidence/gate-evidence.json)
Evidence records: 0 valid, 1 problem(s)
  evidence problem: release/evidence/records/iso-build-2026-12-25.json — stale:
  built from 226bf531f3c5 (current-history 591c48279986), current HEAD is 85ebdab8418c
Verdict: NOT READY FOR STABLE (see pending/failed checks)
```

| Group | Closed | Implemented, untested | Pending hardware | Evidenced | Pending | Failed | Runtime pending |
|---|---:|---:|---:|---:|---:|---:|---:|
| A. Build and installation | 9 | 4 | 1 | 13 | 1 | 0 | 5 |
| B. Security | 5 | 7 | 0 | 12 | 0 | 0 | 7 |
| C. Performance | 9 | 2 | 1 | 11 | 1 | 0 | 3 |
| D. Reliability | 4 | 8 | 0 | 12 | 0 | 0 | 8 |
| E. Updates and maintenance | 5 | 4 | 0 | 9 | 0 | 0 | 4 |
| F. User experience | 8 | 4 | 0 | 12 | 0 | 0 | 4 |
| **Total** | **40** | **29** | **2** | **69** | **2** | **0** | **31** |

Readiness buckets:

- **closed (40):** A-01 A-04 A-05 A-06 A-07 A-09 A-10 A-13 A-14 B-01 B-03 B-09 B-11 B-12
  C-01 C-02 C-03 C-05 C-06 C-07 C-08 C-10 C-12 D-07 D-08 D-09 D-12 E-02 E-03 E-05 E-06 E-07
  F-02 F-04 F-05 F-08 F-09 F-10 F-11 F-12 (28 with a recorded runtime pass and 12
  source-only checks whose requirement is fully satisfied)
- **implemented, untested (29):** A-02 A-03 A-11 A-12 B-02 B-04 B-05 B-06 B-07 B-08 B-10
  C-04 C-09 D-01 D-02 D-03 D-04 D-05 D-06 D-10 D-11 E-01 E-04 E-08 E-09 F-01 F-03 F-06 F-07
- **pending hardware (2):** A-08 (physical installation), C-11 (battery behavior)

Evidence details: `release/evidence/gate-evidence.json` holds 30 entries, 28 valid and 0
problems; the two ignored entries are A-11 ("Live-session defaults absent from installed
system") and A-12 ("Correct personal account created"), which the gate resolves from source
checks. The ISO hash in the gate evidence matches
`E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso` (`795b7ae8…0993`). `tools/evidence.py
validate` reports 1 record, 1 problem — the ISO build record is stale because it was built
from `226bf53` (pre-rewrite hash of `591c482`) and `1.1.1` changed source after the ISO was
built; A-01 stays evidenced from `gate-evidence.json` keyed to the ISO SHA-256.

## Docs consistency check

| Document | 40 / 29 / 2 | 69 of 71 (97.18%) | 69 evidenced / 2 pending / 0 failed | 31 runtimePending | 28 valid entries | Stale record disclosed | 1.1.1 not shipped | 1002 / 31 | 2487 keys | 41-branch fix list |
|---|---|---|---|---|---|---|---|---|---|---|
| `README.md` | yes | yes | yes | yes | — | — | yes | yes | — | yes |
| `KNOWN-ISSUES.md` | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| `FINAL_SYSTEM_REPORT.md` | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| `REPORT.md` | yes | — | — | — | — | — | yes | — | — | — |
| `CONTRIBUTING.md` | — | — | — | — | — | — | — | yes | yes | — |
| `docs/TECHNICAL-DELIVERABLES.md` | yes | yes | yes | yes | yes | yes | yes | yes | yes | — |
| `release/README.md` | yes | yes | yes | — | — | — | yes | yes | — | yes |
| `release/RELEASE_STATUS.md` | yes | yes | yes | — | yes | yes | yes | yes | yes | yes |
| `release/RELEASE_NOTES.md` | yes | yes | yes | — | — | — | yes | — | — | yes |
| `release/RELEASE_NOTES_1.1.1.md` | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| `release/RELEASE_CHECKLIST.md` | yes | yes | yes | — | — | yes | yes | yes | — | yes |
| `release/QA_MATRIX.md` | yes | yes | yes | — | — | — | yes | yes | — | — |
| `release/BUILD_AND_ACCEPTANCE.md` | yes | yes | yes | — | yes | yes | yes | — | — | — |
| `release/ARTIFACT_MANIFEST.md` | yes | yes | yes | — | — | — | yes | — | — | — |
| `release/EVIDENCE_SCHEMA.md` | yes | yes | yes | yes | yes | yes | yes | — | — | — |
| `release/VERIFICATION-1.1.1.md` | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| `release/MERGE-STATUS.md` | yes | yes | yes | — | yes | yes | yes | yes | yes | yes |
| `release/RELEASE_RUNBOOK_1.1.1.md` | yes | yes | yes | — | — | — | yes | yes | yes | — |
| `CHANGELOG.md` | yes | yes | yes | — | yes | — | yes | yes | — | yes |
| `release/evidence/README.md` | yes | yes | yes | yes | yes | yes | yes | — | — | — |

What agrees:

- All documents state the same gate numbers: **40 closed**, **29 implemented but
  untested**, **2 pending hardware**; 69 of 71 checks have some recorded evidence (97.18%);
  compatibility fields 69 evidenced, 2 pending, 0 failed; 31 `runtimePending`; verdict
  `NOT READY FOR STABLE`. These match the fresh gate run and the committed gate JSON.
- All documents state the same test numbers: **1002 checks across 31 suites** at `1.1.1`
  (`85ebdab`); **653 checks across 23 suites** at `226bf53` (the 1.1 release state).
- All documents state the same i18n catalogue count: **2487 keys** each (`en.json` /
  `ur.json`; expanded from the 1.1 ISO catalogue by LUMI-60 and LUMI-96).
- The 1.1.1 fix list in `README.md`, `KNOWN-ISSUES.md`, `FINAL_SYSTEM_REPORT.md`,
  `release/README.md`, `release/RELEASE_STATUS.md`, `release/RELEASE_NOTES.md`,
  `release/RELEASE_CHECKLIST.md` and `CHANGELOG.md` includes all 41 merged `fix/*` branches
  (`build-pool`, `gate-honesty`, `ops-hardening`, `security-docs`, `lib-modules`, `a11y`,
  `ui-audit`, `error-shape`, `evidence-tooling`, `claims-crashes`, `release-runbook`,
  `final-verify`, `repo-polish`, `reports-accuracy`, `arch-docs`, `memory`, `test-audit`,
  `packaging-review`, `shell-perf`, `installer-review`, `urdu-guide`, `release-notes`,
  `api-docs`, `merge-dryrun`, `js-errors`, `rtl-i18n`, `updates-review`, `backup-review`,
  `asset-audit`, `code-quality`, `real-tests`, `runtime-hardening`, `system-overlay`,
  `boot-review`, `infra-tail`, `cli-audit`, `api-hardening`, `api-auth`, `cross-review`,
  `secrets-scan`, `docs-accuracy`).
- The `README.md` status block contains the literal `NOT READY FOR STABLE`.
- All documents state that branch `1.1.1` carries post-ISO fixes that are **not** in the 1.1
  ISO. This is true: the final ISO manifest records gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`
  (tree identical to `591c482`), its SHA-256 matches
  `E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso.sha256`, and `1.1.1` is ahead of `591c482`.
- The ISO facts are identical everywhere they appear: 2,653,388,800 bytes, SHA-256
  `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`, gitRevision `226bf53`,
  2069 packages, built 2026-12-25T21:33:18+0500, `validate-guest.py` 38/38, install 37/37 in
  14 min 29 s at 2048 MB, 1024x768, 65 apps.
- The stale ISO build record is disclosed in `KNOWN-ISSUES.md`, `FINAL_SYSTEM_REPORT.md`,
  `release/RELEASE_STATUS.md`, `release/VERIFICATION-1.1.1.md` and `release/evidence/README.md`,
  matching the fresh gate output (0 valid records, 1 problem).
- The two yescrypt password hashes of the test-VM account in
  `release/evidence/install/calamares-session.log` and
  `release/evidence/install-diagnostic/calamares-session.log` are redacted to
  `[redacted-hash]` (working tree only; git history is not rewritten).

## Known gaps (not verified or not done in this pass)

- **ISO not rebuilt.** The final ISO remains `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso`
  (2,653,388,800 bytes, SHA-256 `795b7ae8…0993`, manifest gitRevision `226bf53`). None of the
  `1.1.1` fixes are in it. No Linux/WSL build host exists on this device, so no rebuild was
  attempted.
- **No hardware tests.** A-08 (physical installation) and C-11 (battery behavior) remain
  pending hardware; no physical hardware or battery testing was performed.
- **29 implemented-but-untested checks** remain (list above), including the runtime security
  validation (B-02, B-04..B-08, B-10).
- **No GPG-signed release artifact** has been published.
- **Debian 13 guest re-run** of `tools/run-tests.sh` is still pending (last guest run: 389
  checks, pre-fix-round).
- **Stale ISO build evidence record** (0 valid records, 1 problem) until the record revision
  or a rewrite alias is updated; A-01 is evidenced from `gate-evidence.json`.
- **Guest validation of remaining features** on the final ISO (LUKS, btrfs snapshots, Orca,
  Waydroid, CUPS printing, Bluetooth pairing, audio output switching, user creation, Wine,
  daily-driver application launch flows) is still pending.
- Verification ran on the Windows host only; no VM was started in this pass.

## Merged fix branches (into `1.1.1` at `85ebdab`)

| Branch | Merge commit | Fix commit | Summary |
|---|---|---|---|
| `fix/build-pool` | `95e578b` | `acf8c6d` | LUMI-88: document the offline build pool, log its status, record its checksum in the manifest |
| `fix/gate-honesty` | `aa399f1` | `90fdf8b` (includes master merge `20d447e` of `3caa2ff`) | LUMI-80: release gate reports closed / implemented-untested / pending-hardware |
| `fix/ops-hardening` | `1e08d3a` | `ccdbbef` | LUMI-82: harden Operation Manager (save retry, bounded pool, watchdog, archive rotation, word-boundary scrubber, schema version) |
| `fix/security-docs` | `ca19a10` | `400186e` | LUMI-93: rewrite security docs with real threat model and enforcement status |
| `fix/lib-modules` | `1a84ac0` | `35eced7` | LUMI-89: harden remaining src/lib/lumina modules |
| `fix/a11y` | `a2b9745` | `fe4a06f` | LUMI-95: accessibility audit and fixes (AT-SPI, labels, focus, contrast) |
| `fix/ui-audit` | `ce01c6a` | `d140f04` | LUMI-99: fix UI blank states, swallowed errors and empty states |
| `fix/error-shape` | `014bf20` | `9754069` | LUMI-123: consistent API error shape (ok:false + error) and proper statuses |
| `fix/evidence-tooling` | `c5576a4` | `61d7df2` | LUMI-91: map rewritten build revision, warn on unreachable gitRevision, reject gate verdict as evidence |
| `fix/claims-crashes` | `7c1df17` | `a0e77d7` | LUMI-84: honest memory numbers and deep-test crash investigation |
| `fix/release-runbook` | `97e846d` | `313f4e4` | Docs: add 1.1.1 release runbook (merge, tag, build, sign, validate, publish) |
| `fix/final-verify` | `a726e32` | `bd53e86`, `0931ea4` | Docs: add 1.1.1 verification report and post-snapshot note |
| `fix/repo-polish` | `ab08ebd` | `18ef483` | LUMI-116: add issue and PR templates, link SECURITY.md from README |
| `fix/reports-accuracy` | `43d3025` | `e25edfb` | LUMI-119: correct FINAL_SYSTEM_REPORT and REPORT against release evidence |
| `fix/arch-docs` | `caf1e99` | `67ff10b` | LUMI-121: sync architecture docs and ADRs with current code |
| `fix/memory` | `d7bd2f6` | `68ec1fb` | LUMI-97: memory analysis (idle RAM 57.2% -> 72.8%, quiet-period +37 MiB/h, not a leak) |
| `fix/test-audit` | `f892208` | `36b8dc6` | LUMI-90: audit test suite and add behavioural checks |
| `fix/packaging-review` | `7675b80` | `5256fe1` | LUMI-108: fix .deb packaging versioning, contents, maintainer scripts and reproducibility |
| `fix/shell-perf` | `f123e0a` | `e0b35b8` | LUMI-105: shell startup/idle performance: splash first, lazy API import, relaxed polling |
| `fix/installer-review` | `2f8370e` | `5861d1e` | LUMI-102: Calamares installer config review (password policy, LVM, welcome, branding, patchers) |
| `fix/urdu-guide` | `923099e` | `23e0379` | LUMI-114: align Urdu user guide with English guide and real UI |
| `fix/release-notes` | `2375239` | `4446510` | Docs: add 1.1.1 release notes draft covering post-ISO fixes and fix-wave branches |
| `fix/api-docs` | `dc0b4c9` | `3da9c63`, `37aaf64` | LUMI-111: audit API.md against api.py routes and clarify /api/app/open launch mechanism |
| `fix/merge-dryrun` | `dbcf09c` | `13c6bb5`, `6b63eca` | LUMI-124: merge dry-run status for fix/* branches into 1.1.1 |
| `fix/js-errors` | `53a1b6a` | `51fa401` | LUMI-120: handle promise rejections and remove console.error in shell UI JS |
| `fix/rtl-i18n` | `d6daf75` | `53dfbe5` | LUMI-96: i18n fallback chain, plural forms and RTL bidi isolation |
| `fix/updates-review` | `4fa3378` | `2fea8b8` | LUMI-103: harden update path (lumina-pkg, updates.py, APT, Update Centre) |
| `fix/backup-review` | `b0f73e8` | `d896596` | LUMI-104: harden backup/restore and snapshot CLI |
| `fix/asset-audit` | `71663f0` | `f775f2b` | LUMI-122: losslessly recompress UI wallpapers and noise texture |
| `fix/code-quality` | `48b2fa3` | `eb39873` | LUMI-113: static code-quality scan; log silent excepts and drop unused imports in tools |
| `fix/real-tests` | `d7c10e5` | `4ee4c3a` | LUMI-86: add pytest API integration tests and mechanical security policy checks |
| `fix/runtime-hardening` | `5dfc323` | `a15b9f5` | LUMI-87: harden AI request timeouts, supervise API server, log greeter errors |
| `fix/system-overlay` | `92b87f5` | `483b4b8` | LUMI-101: harden system/ overlay (polkit, udev, autologin, display setup) |
| `fix/boot-review` | `00a8811` | `4e22f43` | Boot chain review: fix installed GRUB recovery entries, live hook mode, btrfs swap setup |
| `fix/infra-tail` | `2c4b7dd` | `5c5abe9` | LUMI-92: harden build/infra helper scripts (atomic writes, timeouts, traversal, bounded threads) |
| `fix/cli-audit` | `5b9a33e` | `a02f826` | LUMI-118: harden CLI tool error handling |
| `fix/api-hardening` | `6b99439` | `d17726d` | LUMI-83: harden api.py request pool, SSE reaper, rate buckets, imports, locks |
| `fix/api-auth` | `7e07a63` | `fbbe16b` | LUMI-81: remove forgeable /api/auth/token bootstrap; inject token into shell pages |
| `fix/cross-review` | `127f7fb` | `3510ec2`, `13183df`, `669c509` | LUMI-107: docs consistency pass and regenerated gate |
| `fix/secrets-scan` | `c749358` | `2a579b4` | LUMI-112: secrets scan of tracked files and git history (report) |
| `fix/docs-accuracy` | `50d12db` | `ff4f976` | LUMI-117: update ROADMAP, CONTRIBUTING and CODEOWNERS for the 1.1.1 state |

Earlier post-ISO fixes already on `1.1.1` before this fix wave (commits directly on the
branch, not via `fix/*` merges): `e52045d` (LUMI-61), `ca6169d` (release test assertions),
`713300d` (LUMI-60), `3109216` (LUMI-66), `1ab5885` (LUMI-67), `de889e3` (LUMI-71),
`9da96df` (LUMI-72), `1327c82` (LUMI-71).

## Verdict

The merged `1.1.1` state at `85ebdab` passes the full local suite (1002 checks across 31
suites, exit 0) and the release gate reproduces the committed three-number readiness: **40
closed / 29 implemented but untested / 2 pending hardware** (69 evidenced, 2 pending, 0
failed; 97.18%; `NOT READY FOR STABLE`). All docs agree on the final numbers, the 41-branch
fix list, the 2487-key catalogue and README's literal verdict. Not release-ready: the ISO is
not rebuilt, there are no hardware tests, and 29 runtime checks remain untested.
