# LuminaOS 1.1 “Aurora” — release notes

LuminaOS 1.1 is an update to the 1.0 release. It keeps the same design language and system architecture while adding performance controls, a cleaner installer experience, first-run setup, accessibility options, productivity improvements and compatibility tooling.

## Release status

The final 1.1 ISO is built and validated in VirtualBox:

- `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` — 2,653,388,800 bytes, SHA-256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`, manifest gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`, 2069 packages, built 2026-12-25T21:33:18+0500. The `.sha256` and `.manifest.json` files sit alongside it.
- Validated on this ISO: BIOS and UEFI live desktop (`tools/validate-guest.py` 38/38, Calculator opens, 65 apps); offline Calamares installation (37/37 jobs in 14 min 29 s at 2048 MB guest RAM); post-install boot from disk to the greeter at 1024x768 and the desktop; installation media removal; `tools/verify-installed-system.py` reports `ok: true`; UX checks F-02, F-08, F-09, F-10, F-11 and E-02, F-05 pass on the installed system.
- Fixes in this ISO compared with the earlier `42ed9f86` build: `GRUB_GFXMODE` includes 1024x768 with `GRUB_GFXPAYLOAD_LINUX=keep` (installed boot), `lumina-live-cleanup` removes `/home/*/Desktop/Install LuminaOS.desktop`, and the polkit `allow_gui` annotation for `lumina-pkg` makes Store install/remove and Update Centre work on installed systems.
- Release gate: 71 checks — **40 closed** (a recorded passing result exists), **29 implemented but untested** (code/spec exists, runtime test pending), **2 pending hardware** (A-08 physical installation, C-11 battery behavior). 69 of 71 checks have some recorded evidence (97.18%); of those, 40 are closed with a passing result and 29 are implemented but still waiting on a runtime test; 2 need physical hardware. The compatibility fields read 69 evidenced, 2 pending, 0 failed (`NOT READY FOR STABLE`); `evidenced` means some recorded evidence exists — source-level or runtime — not a runtime pass. The 12 runtime performance/reliability/endurance checks (C-01, C-02, C-03, C-05, C-06, C-07, C-08, C-10, D-07, D-08, D-09, D-12) are closed with passing results from runs on the installed system from this ISO. See `release/RELEASE_STATUS.md` and `KNOWN-ISSUES.md`.

## Highlights

### Performance
- Balanced and VM / low-power presets.
- Reduced motion, transparency, dock magnification and shadow control.
- Shared CPU-time sampling and one-second statistics cache.
- Less idle work in desktop icons, dock, top bar and Task Manager.
- Read-only benchmark tool for before/after comparison.

### Installer and first run
- Branded `lumina-install` launcher and correctly named desktop shortcut.
- Generic Calamares launchers hidden from the application list.
- Installed systems open a guided setup wizard once.
- Installed GRUB safe-graphics recovery entry.
- `.desktop` files in the Desktop folder display their real name and icon.
- Installed boot uses `GRUB_GFXMODE` with 1024x768 and `GRUB_GFXPAYLOAD_LINUX=keep`; the live installer shortcut is removed from the installed desktop by `lumina-live-cleanup`.

### Accessibility
- Interface scale from 80% to 150% for built-in application windows.
- High-contrast dark and light palettes.
- Strong keyboard focus indicator.
- Keyboard activation for common clickable controls.
- Settings → Accessibility page.

### Command palette
- Ctrl+K opens a searchable palette for apps, settings and actions.
- Keyboard navigation with arrows, Enter and Escape.

### File Explorer
- Undo / redo for common operations.
- Split view with independent navigation and drag-and-drop.
- Keep both / Replace / Skip conflict handling.
- ZIP/TAR extraction, ZIP creation and permissions editing.
- Ctrl+L address editing and Trash restore support.

### Notifications
- Action buttons.
- Snooze for 15 minutes.
- Quiet hours, including overnight schedules.
- Per-app Normal / Silent / Off rules.

### Compatibility
- New Compatibility Wizard.
- Wine setup and configuration.
- Flatpak/Store entry point.
- Waydroid status and live-session guard.

## Known limitations

- The release gate is still `NOT READY FOR STABLE`: 40 checks are closed, 29 are implemented but still waiting on a runtime test, and 2 need physical hardware — A-08 (physical installation) and C-11 (battery behavior) require real hardware and have not been tested. No physical hardware or battery testing has been performed.
- Post-ISO fixes for the next build live on branch `1.1.1` and are **not** in this 1.1 ISO: `e52045d` (surface swallowed backend error-handling failures), `ca6169d` (release test assertions for the final ISO docs), `713300d` (localize UI strings, fix accessibility gaps, surface UI errors), `3109216` (Task Manager Processes page blank fix), `1ab5885` (Kali Terminal first-run sudo journal noise; misplaced greeter `lightdm_greeter_set_resettable()` call that logged a CRITICAL on every greeter start), `de889e3` (separate desktop widget cards: tighter card shadow, wider gap), `9da96df` (redesigned This PC and Trash desktop icons), `1327c82` (match widget glass to the taskbar: translucent blurred glass), `acf8c6d` (document the offline build pool, log its status, record its checksum in the manifest), `90fdf8b` (release gate reports closed / implemented-untested / pending-hardware), `ccdbbef` (harden Operation Manager: save retry, bounded pool, watchdog, archive rotation, word-boundary scrubber, schema version), and `400186e` (rewrite security docs with real threat model and enforcement status); `1.1.1` also includes master's release-state docs and evidence (merge `20d447e`); `master` is the release state.
- Runtime security validation (polkit prompts, light-locker crash/VT-switch, two concurrent sessions) is pending; the security checks are implemented but untested (source-evidenced only).
- No GPG-signed release artifact has been published yet; signing tooling is available (`LUMINA_GPG_KEY`).
- Guest validation of LUKS, btrfs snapshots, Orca, Waydroid, CUPS printing, Bluetooth pairing, audio output switching, user creation, Wine and the daily-driver application launch flows on the final ISO is still pending.
- Android support remains experimental and unavailable in the live session.
- **Memory and endurance (honest numbers):** the 2 h endurance run on the installed system is `observed`, not a pass. The quiet window (18:00–19:14Z, 74 min) drifted from 914.2 to 983.2 MiB — OLS **+36.8 MiB/h (95% CI ±6.2)**, Theil–Sen +32.2 MiB/h, endpoint +69.0 MiB — while the whole-run −316.95 MiB/h is dominated by test apps closing in the first ~45 min. The quiet rise is not monotonic (+68 MiB step at 18:12–18:13Z, then decay and a slow climb; last 15 min flat) and is **not proven to be a leak** (no per-process attribution, 74 min only; an 8 h+ run with per-process sampling is needed). Idle RAM is 72.8% (1436 MiB) vs 57.2% (1128 MiB) on 1.0 — about 310–315 MiB more at idle. See `KNOWN-ISSUES.md`.
- **Deep-test cases that are not crashes:** Thunderbird's "window disappeared" was a harness timing race (process alive, main window on screen, closed cleanly via the API; slow start on live); Android apps' "process not alive" is expected because Waydroid is not installed (the launcher exits 1 with a notification to run Android setup in the Compatibility Wizard). See `KNOWN-ISSUES.md`.
- Windows application compatibility remains app-dependent.
- Compositing is intentionally kept enabled; disabling it caused black areas in VirtualBox on 1.0.

## Build

```bash
sudo bash build.sh
```

Output:

```text
LuminaOS-1.1-amd64.iso
LuminaOS-1.1-amd64.iso.sha256
LuminaOS-1.1-amd64.iso.manifest.json
```

See `release/BUILD_AND_ACCEPTANCE.md` for the full workflow.

## Upgrade note

This is not an in-place upgrade package. Boot the ISO and perform a clean installation or validate manually before replacing production media.
