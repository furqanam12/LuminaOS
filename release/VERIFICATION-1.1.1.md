# LuminaOS 1.1.1 verification report

**Verified commit:** `aa399f1857f6922f566a6eb287227ac308128422` — branch `1.1.1`, merge of
`fix/gate-honesty` (includes `fix/build-pool` and master `3caa2ff`).
**Verification branch / worktree:** `fix/final-verify` in `E:/LuminaOS/Source/wt-final-verify`
(created from `1.1.1`; canonical tree untouched, nothing pushed).
**Date:** 27 December 2026 (PKT).
**Host:** Windows x86_64 device `DESKTOP-J2OFNCU`, git-bash, Python 3.12.10, Node.js.
**Scope:** the merged `1.1.1` state only. No ISO build, no VM boot, no hardware tests.

## What was run

1. `bash tools/run-tests.sh` — the full local suite (syntax checks + every Python/JS suite).
2. `python tools/release-gate.py --json <tmp>/rg.json --markdown <tmp>/rg.md` — the 71-check
   release gate, compared field by field with the committed `release/evidence/release-gate.json`
   and `release/evidence/release-gate.md`.
3. `python tools/evidence.py validate` — evidence record validation.
4. Docs consistency check across `README.md`, `KNOWN-ISSUES.md`, `FINAL_SYSTEM_REPORT.md`,
   `release/RELEASE_STATUS.md`, `release/RELEASE_NOTES.md`, `CHANGELOG.md` (plus
   `release/README.md` and `docs/TECHNICAL-DELIVERABLES.md` where they repeat the same
   claims), compared against the fresh gate output, the committed gate evidence, the ISO
   `.sha256` / manifest, and the git history.

## Full suite — PASS

`bash tools/run-tests.sh` exited 0: **655 checks passed across 23 suites** (about 349 s wall
clock on this host). No failures. Two tests were skipped for host reasons (expected on
Windows):

- `tools/test-platform.py` — `test_client_hands_request_to_zygote_socket`: skipped
  "AF_UNIX sockets unavailable".
- `tools/test-systemd-units.py` — `test_systemd_analyze_verify`: skipped
  "systemd-analyze / installed LuminaOS units not available on this host".

| Suite | Checks | Result |
|---|---:|---|
| Security regression (`test-security.py`) | 68 | OK |
| Security policy (`test-security-policy.py`) | 27 | OK |
| Module import smoke (`test-import-smoke.py`) | — | OK |
| Feature tests (`test-features.py`) | 48 | OK |
| Platform module tests (`test-platform.py`) | 52 | OK (1 skipped) |
| Systemd unit and drop-in tests (`test-systemd-units.py`) | 7 | OK (1 skipped) |
| First-boot swapfile / hibernation (`test-swap-setup.py`) | 10 | OK |
| Stage 2 (`test-stage2.py`) | 17 | OK |
| Stage 3 (`test-stage3.py`) | 12 | OK |
| Stage 4 (`test-stage4.py`) | 10 | OK |
| Stage 5 (`test-stage5.py`) | 12 | OK |
| Stage 6 (`test-stage6.py`) | 39 | OK |
| QA pyramid tools (`test-pyramid.py`) | 24 | OK |
| AI Assistant (`test-ai.py`) | 23 | OK |
| Installer (`test-installer.py`) | 9 | OK |
| Release tests (`test-release.py`) | 10 | OK |
| Motion contract (`test-motion.py`) | 23 | OK |
| Performance, Python (`test-performance.py`) | 138 | OK |
| Performance, JavaScript (`test-performance.js`) | 30 | OK |
| Built-in app pages (`test-apps.py`) | 10 | OK |
| Hardware / i18n completeness (`test-hardware.py`) | 21 | OK |
| Accessibility audit (`a11y-audit.py`) | 15 | OK |
| Stability and error handling (`test-stability.py`) | 31 | OK |
| Backend i18n (`test-i18n.py`) | 19 | OK |
| **Total** | **655** | **23 suites, exit 0** |

The count is 655 rather than the 653 recorded for `226bf53` because `fix/build-pool`
(`acf8c6d`) added two tests to `tools/test-release.py`
(`test_build_pool_documented_and_staged`, `test_build_manifest_records_pool_checksum`), which
now runs 10 tests instead of 8.

## Release gate — matches the committed evidence

Fresh run at `aa399f1`:

```
Release gate: 71 checks — 69 evidenced, 2 pending, 0 failed
Readiness: 40 closed, 29 implemented but untested, 2 pending hardware
Evidenced: 69 of 71 checks have some recorded evidence (97.18%)
Runtime verification pending: 31 check(s)
Gate evidence: 28 valid entries, 0 problem(s) (release/evidence/gate-evidence.json)
Evidence records: 0 valid, 1 problem(s)
  evidence problem: release/evidence/records/iso-build-2026-12-25.json — stale:
  built from 226bf531f3c5, current HEAD is aa399f1857f6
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
  F-02 F-04 F-05 F-08 F-09 F-10 F-11 F-12
- **implemented, untested (29):** A-02 A-03 A-11 A-12 B-02 B-04 B-05 B-06 B-07 B-08 B-10
  C-04 C-09 D-01 D-02 D-03 D-04 D-05 D-06 D-10 D-11 E-01 E-04 E-08 E-09 F-01 F-03 F-06 F-07
- **pending hardware (2):** A-08 (physical installation), C-11 (battery behavior)

Comparison with the committed `release/evidence/release-gate.json` (generated
2026-12-27T12:59:01+0500 at `20d447e`): every count, group row, readiness bucket and
per-check item is identical. The only differences are the `generated` timestamp and
`evidence.head` (`20d447e` in the committed file, `aa399f1` in the fresh run). The fresh
markdown matches `release/evidence/release-gate.md` except for the Generated/head lines.

Evidence details: `release/evidence/gate-evidence.json` holds 30 entries, 28 valid and 0
problems; the two ignored entries are A-11 ("Live-session defaults absent from installed
system") and A-12 ("Correct personal account created"), which the gate resolves from source
checks. The ISO hash in the gate evidence matches
`E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso` (`795b7ae8…0993`). `tools/evidence.py
validate` reports 1 record, 1 problem — the ISO build record is stale because it was built
from `226bf53` (pre-rewrite hash of `591c482`) and `1.1.1` changed source after the ISO was
built; A-01 stays evidenced from `gate-evidence.json` keyed to the ISO SHA-256.

## Docs consistency check

| Document | 40 / 29 / 2 | 69 of 71 (97.18%) | 69 evidenced / 2 pending / 0 failed | 31 runtimePending | 28 valid entries | Stale record disclosed | 1.1.1 not shipped |
|---|---|---|---|---|---|---|---|
| `README.md` | yes | yes | yes | yes | — | — | yes |
| `KNOWN-ISSUES.md` | yes | yes | yes | yes | yes | yes | yes |
| `FINAL_SYSTEM_REPORT.md` | yes | yes | yes | yes | yes | yes | yes |
| `release/RELEASE_STATUS.md` | yes | yes | yes | — | yes | yes | yes |
| `release/RELEASE_NOTES.md` | yes | yes | yes | — | — | — | yes |
| `CHANGELOG.md` | yes | yes | yes | — | yes | — | yes |
| `release/README.md` | yes | yes | yes | — | — | — | yes |

What agrees:

- All six documents state the same gate numbers: **40 closed**, **29 implemented but
  untested**, **2 pending hardware**; 69 of 71 checks have some recorded evidence (97.18%);
  compatibility fields 69 evidenced, 2 pending, 0 failed; 31 `runtimePending`; verdict
  `NOT READY FOR STABLE`. These match the fresh gate run and the committed gate JSON.
- All six state that branch `1.1.1` carries post-ISO fixes that are **not** in the 1.1 ISO.
  This is true: the final ISO manifest records gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`
  (tree identical to `591c482`), its SHA-256 matches
  `E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso.sha256`, and `1.1.1` is 30 commits ahead of
  `591c482`.
- The ISO facts are identical everywhere they appear: 2,653,388,800 bytes, SHA-256
  `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`, gitRevision `226bf53`,
  2069 packages, built 2026-12-25T21:33:18+0500, `validate-guest.py` 38/38, install 37/37 in
  14 min 29 s at 2048 MB, 1024x768, 65 apps.
- The stale ISO build record is disclosed in `KNOWN-ISSUES.md`, `FINAL_SYSTEM_REPORT.md` and
  `release/RELEASE_STATUS.md`, matching the fresh gate output (0 valid records, 1 problem).
- The `README.md` status block and the `FINAL_SYSTEM_REPORT.md` status block are identical.

What is stale or missing (reported, not edited here — the docs are shared with the parallel
fix threads):

1. **Test count.** The docs say "653 checks across 23 suites on Windows (at `226bf53`)",
   which is accurate for `226bf53`, but the merged `1.1.1` runs **655 checks across 23
   suites** (`test-release.py` 8 → 10). `FINAL_SYSTEM_REPORT.md`'s per-suite table still
   lists `tools/test-release.py 8 OK`. Affected: `README.md`, `FINAL_SYSTEM_REPORT.md`,
   `release/RELEASE_STATUS.md`, `release/README.md`, `CHANGELOG.md`,
   `docs/TECHNICAL-DELIVERABLES.md`.
2. **1.1.1 fix list.** The "Branch `1.1.1` carries the post-ISO fixes" list in `README.md`,
   `KNOWN-ISSUES.md`, `FINAL_SYSTEM_REPORT.md`, `release/RELEASE_STATUS.md`,
   `release/RELEASE_NOTES.md`, `CHANGELOG.md` and `release/README.md` ends at `1327c82`; the
   merged `1.1.1` also contains `acf8c6d` (LUMI-88 build pool) and `90fdf8b` (LUMI-80 gate
   honesty), merged in `95e578b` and `aa399f1`.
3. **i18n key count.** `FINAL_SYSTEM_REPORT.md`, `release/RELEASE_STATUS.md`,
   `docs/TECHNICAL-DELIVERABLES.md` and `CONTRIBUTING.md` say "2374-key" (and
   `KNOWN-ISSUES.md` says "2,300+ key"); `src/data/i18n/en.json` and `ur.json` hold **2436**
   keys at `1.1.1` (2374 at `591c482`; `713300d` LUMI-60 added 62). Accurate for the 1.1 ISO,
   stale for `1.1.1`.
4. **Memory disclosure.** None of the six docs makes a false "no memory growth" claim, but
   none discloses the quiet-period memory growth found in the deep tests (about +37 MiB/h
   per LUMI-84 / LUMI-97; the recorded 2 h endurance quiet window rises 914.2 → 983.2 MiB
   over 74 min, about +56 MiB/h, in `release/evidence/reliability/endurance-summary.md`).
   The docs say C-10 is "closed with passing results" and the 2 h endurance run was
   "measured" — honest but incomplete until the memory threads merge.
5. **README verdict wording.** `README.md`'s status block says "Release approval: Pending
   (71-check gate: 40 closed, 29 implemented but untested, 2 pending hardware; 69 of 71 have
   some recorded evidence, 97.18%)" but does not include the literal `NOT READY FOR STABLE`
   verdict the other documents state.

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
- **Docs staleness** listed above (test count, 1.1.1 fix list, i18n key count, memory
  disclosure, README verdict wording).
- Verification ran on the Windows host only; no VM was started in this pass.

## Merged fix branches (into `1.1.1` at `aa399f1`)

| Branch | Merge commit | Fix commit | Summary |
|---|---|---|---|
| `fix/build-pool` | `95e578b` | `acf8c6d` | LUMI-88: document the offline build pool, log its status, record its checksum in the manifest |
| `fix/gate-honesty` | `aa399f1` | `90fdf8b` (includes master merge `20d447e` of `3caa2ff`) | LUMI-80: release gate reports closed / implemented-untested / pending-hardware |

Earlier post-ISO fixes already on `1.1.1` before this fix wave (commits directly on the
branch, not via `fix/*` merges): `e52045d` (LUMI-61), `ca6169d` (release test assertions),
`713300d` (LUMI-60), `3109216` (LUMI-66), `1ab5885` (LUMI-67), `de889e3` (LUMI-71),
`9da96df` (LUMI-72), `1327c82` (LUMI-71).

In flight at verification time (not merged into `1.1.1`): `fix/ops-hardening` (`ccdbbef`,
LUMI-82), `fix/claims-crashes` (`2b4150c`, master merge only), the third-wave branches
created at `aa399f1` with no commits yet (`fix/backup-review`, `fix/boot-review`,
`fix/cross-review`, `fix/installer-review`, `fix/packaging-review`, `fix/shell-perf`,
`fix/system-overlay`, `fix/updates-review`), and the branches still at `1327c82` with no
commits yet (`fix/a11y`, `fix/api-auth`, `fix/api-hardening`, `fix/evidence-tooling`,
`fix/infra-tail`, `fix/lib-modules`, `fix/memory`, `fix/real-tests`, `fix/release-runbook`,
`fix/rtl-i18n`, `fix/runtime-hardening`, `fix/security-docs`, `fix/test-audit`,
`fix/ui-audit`).

## Post-verification note

While this pass was running, `1.1.1` advanced from `aa399f1` to `1e08d3a` (merge of
`fix/ops-hardening`, `ccdbbef`, LUMI-82: Operation Manager save retry, bounded pool,
watchdog, archive rotation, word-boundary scrubber, schema version). That merge adds 7 tests
to `tools/test-platform.py` (LUMI-82's own run reported 660 checks across 23 suites) and was
not part of this verification run. Other fix branches were still committing at the same time
(`fix/security-docs` `400186e`, `fix/claims-crashes` `2b4150c`), so the results above apply
to `aa399f1`; re-run `bash tools/run-tests.sh` and `python tools/release-gate.py` once the
fix wave has finished merging.

## Verdict

The merged `1.1.1` state at `aa399f1` passes the full local suite (655 checks across 23
suites, exit 0) and the release gate reproduces the committed three-number readiness: **40
closed / 29 implemented but untested / 2 pending hardware** (69 evidenced, 2 pending, 0
failed; 97.18%; `NOT READY FOR STABLE`). The docs agree on the gate numbers and on `1.1.1`
not being shipped; the stale items are the test count (653 vs 655), the `1.1.1` fix list
(missing `acf8c6d` and `90fdf8b`), the i18n key count (2374 vs 2436), the missing
memory-growth disclosure, and README's missing literal verdict. No code or test failures
were found. Not release-ready: the ISO is not rebuilt, there are no hardware tests, and 29
runtime checks remain untested.
