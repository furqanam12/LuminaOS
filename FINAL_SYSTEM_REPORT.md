# LuminaOS 1.1 "Aurora" — Engineering Status Report

**Updated:** 27 December 2026
**Scope:** canonical source tree `Source/LuminaOS-1.1-tree` and final ISO `795b7ae8`
(gitRevision `226bf53`), verified on Windows and on Debian 13 VirtualBox guests
(Linux 6.12.117+deb13-amd64 / 6.12.122+deb13-amd64).

## Final ISO

| Field | Value |
|---|---|
| Path | `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| Size | 2,653,388,800 bytes |
| SHA-256 | `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993` |
| Manifest gitRevision | `226bf531f3c5fbeed9d32e916b1178b696ef0e1c` |
| Packages | 2069 |
| Built | 2026-12-25T21:33:18+0500 |

`LuminaOS-1.1-amd64.iso.sha256` and `LuminaOS-1.1-amd64.iso.manifest.json` sit
alongside the ISO. Older builds are archived in `E:\LuminaOS\Artifacts\archive\`
(the 2025-11-20 release and the earlier 1.1 builds `1fe92a0`, `42ed9f86`,
`ea06af85`).

Fixes in this ISO compared with the earlier `42ed9f86` build: `GRUB_GFXMODE`
includes 1024x768 with `GRUB_GFXPAYLOAD_LINUX=keep` (installed boot),
`lumina-live-cleanup` removes `/home/*/Desktop/Install LuminaOS.desktop`, and
the polkit `allow_gui` annotation for `lumina-pkg` makes Store install/remove
and Update Centre work on installed systems.

## Status (precise format — Assessment §20.2)

```
Implementation:               In progress (all 7 implementation stages complete in source)
Automated source tests:       Passed — 653 checks across 23 suites on Windows at 226bf53
                              (the 1.1 release state); branch 1.1.1 at ca19a10 has 662 checks
                              across 23 suites (661 pass, 1 fails: test-release.py expects
                              "24 Dec 2026" in docs/security/SUPPORTED-RELEASES.md, which
                              LUMI-93 rewrote with "27 Dec 2026"); last Debian 13 guest run:
                              389 checks / 16 suites, pre-fix-round; re-run pending
Linux runtime verification:   Partial — 6 .deb packages built, systemd units verified,
                              /proc benchmarks + installed-system check run; final ISO
                              795b7ae8 built and validated in VirtualBox
VM validation:                BIOS + UEFI live desktop (validate-guest.py 38/38, Calculator
                              opens, 65 apps); offline Calamares install 37/37 jobs in
                              14m29s at 2048 MB; post-install boot from disk to the greeter
                              at 1024x768 and desktop; media removal; verify-installed-system.py
                              ok; UX checks F-02, F-08, F-09, F-10, F-11 and E-02, F-05 pass
Physical hardware validation: Pending (A-08 physical installation, C-11 battery)
Release approval:             Pending — NOT READY FOR STABLE (71-check gate: 40 closed,
                              29 implemented but untested, 2 pending hardware; 69 of 71 have
                              some recorded evidence, 97.18%)
```

> **Correction (23 Dec 2026):** an earlier auto-generated report claimed "100%
> complete", "ready for production", "0 critical issues" and "API key encrypted
> locally". Those claims were unsupported. The source audit found an
> unauthenticated root AI daemon with CORS `*`, shell injection in its command
> allowlist, a polkit local-root escalation, an open per-session token bootstrap,
> a broken `build.sh` install loop, LLM-output XSS, and an unsafe backup restore.
> All of these are now fixed and regression-tested; see the table below and
> `docs/TECHNICAL-DELIVERABLES.md`.
>
> **Independent audit (LUMI-4, 24 Dec 2026):** a read-only audit against the
> Master Plan and Technical Assessment found 10 P1 and ~20 P2 issues. All code
> items were fixed in commits `834c3ee` and `2676616`; documentation items were
> fixed in the follow-up documentation commit. The suite reported 653 checks
> across 23 suites at the 1.1 release state (`226bf53`); branch `1.1.1` at
> `ca19a10` has 662 checks across 23 suites (661 pass, 1 fails as noted above).

## Summary of what was fixed and built

| Area | Fix / implementation |
|---|---|
| AI Assistant | In-process `/api/ai/*` under the session token; fixed `argv` allowlist with `shell=False`; keyring or `0600` key storage (never returned by API); HTML-escaped output; offline local diagnostics; no root daemon |
| Session API | Per-session token rotation, dynamic port selection, browser same-origin gate for tokenless GETs, CSP + `Referrer-Policy` on all HTML |
| Privileges | Removed blanket `manage-units` polkit YES; live-only passwordless sudoers created at live boot and removed at install; `lumina-pkg` fixed subcommands |
| Lock & live/installed | `light-locker` / LightDM greeter lock; single `live_policy.py` spec + Calamares cleanup + `users.conf` (`doAutologin: false`); installed autologin requires explicit opt-in |
| Privacy & Security Centre | Enforceable-only Privacy Centre; diagnostics omit logs by default; 8 verified security fields with status/meaning/why/how/action and no arbitrary percentages |
| Reliability | Persistent Operation Manager + Activity Centre UI; atomic settings + reversible revisions; Notepad draft autosave; bounded shell recovery; 5-level Lumina Rescue + GRUB recovery submenu; verified backup/restore with staging, rollback and whitelisted paths |
| Packaging & updates | 6 versioned `.deb` packages (`packaging/build-packages.sh`, **built on Debian 13**), unsigned repo prototype (signing supported via `LUMINA_REPO_GPG_KEY`; the recorded build had no key set), Update Centre with sizes and interrupted-update repair, SBOM/manifest tooling |
| Desktop & UX | Prism tokens + `L.ui` components; Spaces; local deterministic Lens (AST-safe calculator); Data Saver; accessibility backends; 2374-key English/Urdu catalogue at the 1.1 ISO (2436 keys on `1.1.1` after LUMI-60 added 62) + RTL/Nastaliq + `Name[ur]` desktop entries (data-i18n wired across all 26 pages; backend strings localized); Store verification records; Compatibility Centre; 18-field hardware certification DB |
| Documentation | 11 ADRs, 10 security policies, Ownership/CODEOWNERS, Roadmap, Known Issues, Prism design system, Motion system, Graphics compatibility matrix, English + Urdu user guides, 15-deliverable traceability report |

## Evidence (25 December 2026)

```
Final ISO                                  E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso
                                           2,653,388,800 bytes, sha256 795b7ae8…0993,
                                           gitRevision 226bf53, 2069 packages,
                                           built 2026-12-25T21:33:18+0500
Live desktop (BIOS + UEFI, ISO 795b7ae8)   validate-guest.py 38/38; Calculator opens; 65 apps
Offline Calamares install (ISO 795b7ae8)   37/37 jobs in 14 min 29 s at 2048 MB guest RAM
Post-install boot (ISO 795b7ae8)           greeter at 1024x768, then desktop; media removed
Installed-system check                     verify-installed-system.py ok: true
Installed-system UX/update checks          F-02, F-08, F-09, F-10, F-11, E-02, F-05 pass
tools/run-tests.sh (Windows host)          653 checks passed across 23 suites (at 226bf53,
                                           the 1.1 release state)
tools/run-tests.sh (Windows host, 1.1.1)   662 checks across 23 suites at ca19a10: 661 pass,
                                           1 fails (test-release.py test_release_documents
                                           expects "24 Dec 2026" in
                                           docs/security/SUPPORTED-RELEASES.md, rewritten by
                                           LUMI-93 with "27 Dec 2026"; reported, fix pending)
tools/run-tests.sh (Debian 13 guest, last run) 389 checks / 16 suites (pre-fix-round; re-run pending)
tools/test-security.py                    68 OK   tools/test-security-policy.py  27 OK
tools/test-features.py                    48 OK   tools/test-platform.py         59 OK*
tools/test-systemd-units.py                7 OK   tools/test-swap-setup.py       10 OK
tools/test-stage2.py                      17 OK   tools/test-stage3.py           12 OK
tools/test-stage4.py                      10 OK   tools/test-stage5.py           12 OK
tools/test-stage6.py                      39 OK   tools/test-pyramid.py          24 OK
tools/test-ai.py                          23 OK   tools/test-installer.py         9 OK
tools/test-release.py                   10 tests*  tools/test-motion.py          23 OK
tools/test-performance.py                138 OK   tools/test-performance.js     30 OK
tools/test-apps.py                        10 OK   tools/test-hardware.py         21 OK
tools/a11y-audit.py                       15 OK   tools/test-stability.py        31 OK
tools/test-i18n.py                        19 OK
                                           * counts at ca19a10 (branch 1.1.1); at 226bf53
                                           test-platform.py had 52 and test-release.py had 8
                                           (653 total). At ca19a10 test-release.py has 10
                                           tests, 1 of which fails (see above).
packaging/build-packages.sh (Debian 13)   6 .deb packages built (dpkg-deb 1.22.22)
systemd-analyze verify                    3 units clean
tools/luminabench.py --quick (real /proc) Idle CPU median 3.8%, p95 7.6%, RAM 39.2%
                                          (24 Dec pre-final VM, 4 samples; final-ISO perf
                                          runs are in release/evidence/perf/)
tools/endurance.py --duration 3           inconclusive smoke (4 real /proc samples, 24 Dec;
                                          the 2 h run is release/evidence/reliability/endurance-2h.json)
tools/release-gate.py                     71 checks: 40 closed, 29 implemented but untested,
                                          2 pending hardware (69 of 71 have some recorded
                                          evidence, 97.18%; compatibility fields: 69 evidenced,
                                          2 pending, 0 failed, 31 runtimePending)
Performance/reliability evidence           C-01 (1.0 baseline on the 1.0 ISO live VM), C-02,
(release/evidence/perf/, reliability/)     C-03, C-05, C-06, C-07, C-08, C-10, D-07, D-08,
                                          D-09, D-12 closed in the gate; the 2 h endurance
                                          run's tool verdict is `observed`, not an automatic
                                          pass — see Memory and endurance below
```

Logs and JSON evidence: `release/evidence/`. Gate evidence:
`release/evidence/gate-evidence.json` (30 entries, 28 valid, 0 problems; A-11
and A-12 are ignored as source checks); the ISO build record in
`release/evidence/records/` is reported stale on this branch (0 valid records,
1 problem: recorded revision `226bf53` is the pre-rewrite hash of `591c482`,
and the 1.1.1 post-ISO fixes changed source after the ISO was built), so A-01
is evidenced from `gate-evidence.json`; schema: `release/EVIDENCE_SCHEMA.md`.
Full traceability: `docs/TECHNICAL-DELIVERABLES.md`.

**Release state:** `master` is the release state (HEAD `3caa2ff`; `226bf53` is
the pre-rewrite hash of `591c482`, same tree) — the final ISO `795b7ae8`
(gitRevision `226bf53`) plus evidence, documentation and test updates only.
Branch `1.1.1` carries the post-ISO fixes for the next build, which are
**not** in the 1.1 ISO: `e52045d` (surface swallowed backend error-handling
failures), `ca6169d` (release test assertions for the final ISO docs),
`713300d` (localize UI strings, fix accessibility gaps, surface UI errors),
`3109216` (Task Manager Processes page blank fix), `1ab5885` (Kali Terminal
first-run sudo journal noise; misplaced greeter
`lightdm_greeter_set_resettable()` call that logged a CRITICAL on every
greeter start), `de889e3` (separate desktop widget cards: tighter card
shadow, wider gap), `9da96df` (redesigned This PC and Trash desktop icons),
`1327c82` (match widget glass to the taskbar: translucent blurred glass),
`acf8c6d` (document the offline build pool, log its status, record its
checksum in the manifest), `90fdf8b` (release gate reports closed /
implemented-untested / pending-hardware), `ccdbbef` (harden Operation
Manager: save retry, bounded pool, watchdog, archive rotation, word-boundary
scrubber, schema version), and `400186e` (rewrite security docs with real
threat model and enforcement status). `1.1.1` also includes master's
release-state docs and evidence (merge `20d447e`).

The gate's honest headline is three numbers: **40 closed** (a recorded passing
result exists), **29 implemented but untested** (code/spec exists, runtime test
pending) and **2 pending hardware** (A-08 physical installation, C-11 battery
behavior). 69 of 71 checks have some recorded evidence (97.18%); of those, 40
are closed (28 with a recorded runtime pass and 12 source-only checks whose
requirement is fully satisfied) and 29 are implemented but still waiting on a
runtime test; 2 need physical hardware. In the compatibility fields,
`evidenced` means some recorded evidence exists — source-level or runtime — not
that every check has a passing runtime result. The 12 runtime
performance/reliability/endurance checks (C-01, C-02, C-03, C-05, C-06, C-07,
C-08, C-10, D-07, D-08, D-09, D-12) are closed in the gate: C-01 is the 1.0
baseline measured on the 1.0 release ISO live VM, and the other 11 are from
runs on the installed system from the final ISO (`release/evidence/perf/`,
`release/evidence/reliability/`). The 2 h endurance run (C-10, D-12) has tool
verdict `observed`, not an automatic pass — see Memory and endurance below.
31 checks remain `runtimePending` — 29 are implemented but still waiting on a
runtime test, and 2 (A-08, C-11) need physical hardware.

## Memory and endurance (honest numbers)

- **2 h endurance run (C-10, D-12) — `observed`, not a pass.** Quiet window
  18:00–19:14Z (149 samples, 74 min) on the installed 1.1 system: memory
  914.2 → 983.2 MiB, OLS **+36.8 MiB/h (95% CI ±6.2, R² 0.48)**, Theil–Sen
  +32.2 MiB/h, endpoint +69.0 MiB (+56.0 MiB/h). The whole-run linear trend
  (−316.95 MiB/h) is dominated by test apps closing in the first ~45 min
  (1413.3 → 914.3 MiB) and is not evidence of memory being freed. The quiet
  rise is not monotonic (+68 MiB step at 18:12–18:13Z with 18–30% CPU, then
  decay to ~942 MiB and a slow climb; last 15 min flat at −3.2 MiB/h);
  processes (140–144) and FDs (4480–4640) stayed flat; the run ended 430 MiB
  below its start. **Not proven to be a leak** — no per-process attribution
  and only 74 min of quiet data; an 8 h+ run with per-process sampling is
  needed. The run must not be described as showing flat memory.
- **Idle RAM is up from 1.0:** 72.8% used (1436 MiB of 1974 MiB, 537 MiB
  available) balanced and 74.0% (1460 MiB) low-power, versus 57.2% (1128 MiB)
  on 1.0 — about 310–315 MiB more at idle (23 lumina/WebKit processes, PSS
  1136.7 MiB, vs 6 processes / 159.5 MiB on 1.0); 1.1 swaps (315 MiB swapped
  at the environment snapshot).
- **Runtime deep test (LUMI-63) cases that are not crashes** (details in
  `KNOWN-ISSUES.md`): Thunderbird's "window disappeared" on the installed
  system was a harness timing race (first-run window replaced during settle;
  process alive, main window on screen, closed cleanly via the API; on live it
  was a slow start on 2 GB), and Android apps' "process not alive" is expected
  because Waydroid is not installed on a default install (`lumina-android`
  exits 1 with a notification to run Android setup in the Compatibility
  Wizard). Neither is a crash.

## Memory and endurance (honest numbers)

- **2 h endurance run (C-10, D-12) — `observed`, not a pass.** Quiet window
  18:00–19:14Z (149 samples, 74 min) on the installed 1.1 system: memory
  914.2 → 983.2 MiB, OLS **+36.8 MiB/h (95% CI ±6.2, R² 0.48)**, Theil–Sen
  +32.2 MiB/h, endpoint +69.0 MiB (+56.0 MiB/h). The whole-run linear trend
  (−316.95 MiB/h) is dominated by test apps closing in the first ~45 min
  (1413.3 → 914.3 MiB) and is not evidence of memory being freed. The quiet
  rise is not monotonic (+68 MiB step at 18:12–18:13Z with 18–30% CPU, then
  decay to ~942 MiB and a slow climb; last 15 min flat at −3.2 MiB/h);
  processes (140–144) and FDs (4480–4640) stayed flat; the run ended 430 MiB
  below its start. **Not proven to be a leak** — no per-process attribution
  and only 74 min of quiet data; an 8 h+ run with per-process sampling is
  needed. The run must not be described as showing flat memory.
- **Idle RAM is up from 1.0:** 72.8% used (1436 MiB of 1974 MiB, 537 MiB
  available) balanced and 74.0% (1460 MiB) low-power, versus 57.2% (1128 MiB)
  on 1.0 — about 310–315 MiB more at idle (23 lumina/WebKit processes, PSS
  1136.7 MiB, vs 6 processes / 159.5 MiB on 1.0); 1.1 swaps (315 MiB swapped
  at the environment snapshot).
- **Runtime deep test (LUMI-63) cases that are not crashes** (details in
  `KNOWN-ISSUES.md`): Thunderbird's "window disappeared" on the installed
  system was a harness timing race (first-run window replaced during settle;
  process alive, main window on screen, closed cleanly via the API; on live it
  was a slow start on 2 GB), and Android apps' "process not alive" is expected
  because Waydroid is not installed on a default install (`lumina-android`
  exits 1 with a notification to run Android setup in the Compatibility
  Wizard). Neither is a crash.

## Still open (must not be described as done)

- Physical hardware validation — A-08 (physical installation) and C-11
  (battery behavior) are the two pending-hardware gate checks; they require
  real hardware and remain pending. Wi-Fi, Bluetooth, suspend/resume, battery/AC
  events, backlight keys and printers have not been exercised on real laptops,
  and the hardware certification database has no verified records yet. No
  physical hardware or battery testing has been performed.
- Runtime security validation (polkit prompts, light-locker crash/VT-switch,
  two concurrent sessions); 7 of the 12 B checks (B-02, B-04–B-08, B-10) are
  implemented but untested (source-evidenced only); B-01, B-03, B-09, B-11
  and B-12 are closed on source evidence only.
- Guest validation of LUKS, btrfs snapshots, Orca, Waydroid, CUPS printing,
  Bluetooth pairing, audio output switching and Wine on the final ISO. (User
  creation and live-session cleanup were verified on the installed system:
  A-11 and A-12 have passing entries in `gate-evidence.json`, though the gate
  keeps them `implemented_untested` because they are source checks. The
  runtime deep test LUMI-63 exercised the 65-app catalogue on the installed
  system — 58/65 pass, 28/28 Settings pages — and on the live session — 53/65,
  the 12 fails being slow-start/harness-limit cases on the 2 GB live VM.)
- Debian guest re-run of `tools/run-tests.sh` on the installed 1.1 system (the
  last full guest run was 389 checks / 16 suites before the final fix rounds).
- GPG-sign a release artifact and publish verification instructions.

**Verdict:** NOT READY FOR STABLE — the final ISO `795b7ae8` (gitRevision
`226bf53`) is built and validated in VirtualBox for BIOS/UEFI live desktop,
offline installation, post-install boot, media removal, installed-system
checks, the UX/update checks and the performance/reliability runs listed
above; the gate's honest headline is 40 closed, 29 implemented but
untested and 2 pending hardware (69 of 71 checks have some recorded evidence,
97.18%). Release approval requires completing the 29 runtime tests, physical
hardware validation (A-08, C-11) and GPG signing.
