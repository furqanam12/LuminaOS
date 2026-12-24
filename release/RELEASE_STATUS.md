# LuminaOS 1.1 release status

**Status:** source complete; fresh ISO build and boot validation pending.

**Updated:** 24 December 2026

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
- Automated source validation: `bash tools/run-tests.sh` passes **648 checks**
  across 23 suites on Windows; the last Debian 13 guest run
  (`Linux luminaos-pc 6.12.117+deb13-amd64`) passed 389 checks and is due a
  re-run on the new ISO.
- Release gate (`tools/release-gate.py`): 71 checks — **41 evidenced, 30
  pending, 0 failed** (`NOT READY FOR STABLE`); 59 checks are flagged
  `runtimePending` until runtime evidence is recorded. Runtime checks are
  resolved only from validated, fresh evidence records in
  `release/evidence/records/` (schema: `release/evidence/schema/lumina-evidence.schema.json`,
  guide: `release/EVIDENCE_SCHEMA.md`). No evidence records exist yet.
- Evidence logs and JSON are in `release/evidence/`.

## Not completed

- No ISO was built from this tree yet.
- No virtual machine was booted with a new ISO; the older installed VM was
  booted over SSH only for installed-system checks.
- No live-session, installer, installed-boot or feature acceptance test has
  been run on a newly built ISO.
- Runtime security validation (polkit prompts, light-locker crash/VT-switch,
  two concurrent sessions) is pending.
- Physical hardware validation is pending; the hardware certification database
  has no verified records yet.
- Full LuminaBench profiles and 2 h/8 h/24 h/72 h endurance runs are pending.
- No GPG-signed release artifact has been published.

## Required next action

Build a fresh ISO on Debian/Ubuntu (`sudo bash build.sh` or
`./tools/build-release.sh`), boot it (BIOS + UEFI), run
`tools/validate-guest.py` inside the live session, install, reboot, and run
`tools/verify-installed-system.py --root /` on the newly installed system.
Record each run with `python3 tools/evidence.py record ...` (see
`release/EVIDENCE_SCHEMA.md`), validate with `python3 tools/evidence.py validate`,
then complete `release/RELEASE_CHECKLIST.md` and re-run
`python3 tools/release-gate.py`.

A non-destructive WSL2-on-E: workflow is available under `release/wsl2/` if a
Linux build host is needed.
