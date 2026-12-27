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
**not** in the 1.1 ISO: `e52045d` (surface swallowed backend error-handling
failures), `ca6169d` (release test assertions for the final ISO docs),
`713300d` (localize UI strings, fix accessibility gaps, surface UI errors),
`3109216` (Task Manager Processes page blank fix), `1ab5885` (Kali Terminal
first-run sudo journal noise; misplaced greeter
`lightdm_greeter_set_resettable()` call that logged a CRITICAL on every
greeter start), `de889e3` (separate desktop widget cards: tighter card
shadow, wider gap), `9da96df` (redesigned This PC and Trash desktop icons),
and `1327c82` (match widget glass to the taskbar: translucent blurred glass).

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
- Desktop and apps: Prism design system, Spaces, Lens, 2374-key English/Urdu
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
- Automated source validation: `bash tools/run-tests.sh` passes **653 checks**
  across 23 suites on Windows (at `226bf53`). The last full Debian 13 guest run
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
