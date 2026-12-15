# LuminaOS 1.1 release status

**Status:** source complete; ISO and guest validation pending.

## Completed

- Performance implementation: 1.1 patch.
- Installer and first-run implementation.
- Accessibility and command palette implementation.
- Files, notification and compatibility implementation.
- Version set to **1.1** in `build.sh`.
- VM creator examples updated to `LuminaOS-1.1-amd64.iso`.
- Release notes, QA matrix, build guide, checklist and sign-off template written.
- Automated source validation:
  - `tools/test-features.py`: 26/26 passed.
  - `tools/test-installer.py`: 8/8 passed.
  - `tools/test-security.py`: 42/42 passed.
  - `tools/test-release.py`: 8/8 passed.
  - `tools/test-motion.py`: 14/14 passed.
  - `tools/test-performance.py`: 58/58 passed.
  - `tools/test-performance.js`: 25/25 passed.
- Platform features wired in source (guest validation pending):
  - GPG ISO signing (`tools/sign-iso.sh`, `LUMINA_GPG_KEY`, CI secrets)
  - Calamares LUKS1 encryption + ext4/btrfs/xfs selection
  - btrfs snapshots (`lumina-snapshot`, `/api/snapshots`, Settings → Storage)
  - Orca screen reader + AT-SPI stack and Accessibility toggle
  - Flatpak system remote, hardened Wine failure detection, signed Waydroid repo setup
- Daily-driver work suite wired in source (guest validation pending):
  - Preinstalled office/media/dev/remote/printing/Bluetooth/firmware/Wine packages
  - File associations for Office, PDF, media, archives, Windows programs, mail, remote desktop
  - Working Settings pages: Printers (add/default/remove/discover), Bluetooth (pair/connect/remove/scan), Sound output device, Accounts (create with password, change password, delete) via `lumina-pkg` helper commands
  - Android launcher (`lumina-android`, nested Weston on X11) and Waydroid image initialization
  - System Check app and `GET /api/readiness`; `cups`/`bluetooth` enabled in `build.sh`

## Not completed

- No ISO was built.
- No checksum for a 1.1 ISO exists yet.
- No virtual machine was booted.
- No live-session, installer, installed-boot or feature acceptance test was run in a guest.
- No performance percentages are claimed.

## Host assessment

The Windows preparation host reported approximately **7 GB free** on the workspace drive (`C:`). The build script requires at least **8 GB**, and roughly 12 GB is recommended. `VBoxManage` was not detected. The WSL status check was blocked by the local command-safety policy.

## WSL2 workflow

A non-destructive WSL2-on-E: workflow has been added under `release/wsl2/`. It exports a copy of an existing WSL distro to `E:\LuminaOS-WSL`, imports it as `LuminaBuild`, stages the source inside the WSL ext4 filesystem, builds the ISO, and copies artifacts to `E:\LuminaOS-Artifacts`. It does not unregister the original distro.

## Required next action

Move or copy the source to a Linux filesystem with at least 8 GB free, then run:

```bash
chmod +x tools/build-release.sh tools/validate-guest.py
./tools/build-release.sh
```

After the ISO is built, boot it using the commands in `release/BUILD_AND_ACCEPTANCE.md`, run `tools/validate-guest.py` inside the guest, and complete `release/RELEASE_CHECKLIST.md`.
