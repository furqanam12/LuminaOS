# Install validation — diagnostic run on ISO 42ed9f86 (8916ec5)

**Status: diagnostic only — NOT recorded in `gate-evidence.json`.** The Captain
directed that the six install gate checks (A-07, A-09, A-10, A-11, A-12, A-13)
be recorded against the rebuilt ISO that carries the GRUB and cleanup fixes,
not against this ISO.

- ISO: `E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso` (before rebuild)
- sha256: `42ed9f860e9baf42437d8aecf580f0a374fbbf0e47b69fa76964a9bc49aa8dbb`
- manifest gitRevision: `8916ec592008322cab33540d3c5342bce9bb8413`
- VM: `LuminaOS-1.1-InstallTest` — BIOS, 4096 MB, 2 vCPU, VBoxSVGA 128 MB,
  20 GB dynamic VDI `C:\LuminaOS-Build\install20.vdi` (SATA 0), ISO on SATA 1.

## What was exercised

| Step | Result | Artifact |
|---|---|---|
| Boot live ISO with NIC removed (`--nic1 none`) | Live desktop reached; only `lo`, no route, nmcli disconnected | `01-live-desktop.png`, `02-offline-proof.log` |
| Calamares offline install to blank 20 GB VDI (erase disk, ext4, MBR bootloader, user `furqan` / password `<redacted>`, hostname `lumina-installtest`, autologin unchecked) | **All 37/37 jobs completed**, "All done" at 09:34:16 UTC — 8 min 3 s from Install click (09:26:13 UTC). Job 36/37 `lumina-live-cleanup` ran before job 37/37 `umount` | `03`–`12-*.png`, `calamares-session.log`, `install-timing.log` |
| Power off, eject ISO (`SATA-1-0=emptydrive`), boot from disk | **As-installed GRUB config fails in VirtualBox BIOS**: Guru Meditation 1155 (VINF_EM_TRIPLE_FAULT) at 7 s, RIP 0xa013e real mode | see "Root cause" below |
| Apply GRUB fix, reboot, log in as `furqan` | Boots to Aurora greeter (1024x768) and Lumina desktop | `14-testD.png`, `17-reboot-greeter.png`, `15-installed-desktop.png` |
| `tools/verify-installed-system.py --root / --json` (inside installed system) | `{"ok": true, "violations": [], "autologin": null, "autologinDropins": []}` | `installed-check.json` |
| `tools/validate-guest.py` (inside installed system) | 36/38 — the 2 failures are `Installer launcher` (`/usr/share/applications/lumina-install.desktop`) and `Desktop installer shortcut` (`/etc/skel/Desktop/Install LuminaOS.desktop`), which `live_policy.py` intentionally removes from installed systems; validate-guest.py is the live-session validator | `validate-guest-installed.json` |
| Installed-system facts | `furqan` uid 1000, groups `sudo audio video plugdev netdev bluetooth lp dialout cdrom floppy scanner users vboxadd`; no `lumina` user; `/etc/live`, `2000-lumina`, `sudoers.d/lumina*`, `/home/lumina`, autologin drop-ins all absent; 2058 packages; `live-boot`, `live-config`, `calamares-settings-debian` removed; network DHCP 10.0.2.15 | `installed-system-facts.log` |

## Root cause of the post-install boot failure (P0)

`build.sh:196` writes `/etc/default/grub.d/lumina.cfg` with
`GRUB_GFXMODE=1920x1080,1280x800,auto` and no `GRUB_GFXPAYLOAD_LINUX`. In
VirtualBox VBoxSVGA (BIOS/VBE, 128 MB, 1024x768 screen) neither 1920x1080 nor
1280x800 is available, so GRUB falls back to 640x480 gfxterm and booting the
installed kernel from that state fails.

Single-variable tests on the installed disk (boot from disk, ISO detached):

| GRUB gfxmode | gfxpayload | Result |
|---|---|---|
| `1920x1080,1280x800,auto` (as-installed) | none | Guru Meditation 1155 triple fault at 7 s |
| `1920x1080,1280x800,auto` | `keep` | hangs/spins ~1 core, frozen GRUB frame, no X11 — `keep` alone is NOT a fix |
| `1024x768,800x600,auto` | none | **boots** to Aurora greeter at 1024x768 |
| `1024x768,800x600,auto` | `keep` | **boots** to greeter + desktop, login works |

**Minimal fix:** `GRUB_GFXMODE=1920x1080,1280x800,1024x768,auto` in
`build.sh` (same list the live ISO's `iso-grub.cfg` already uses). Adding
`GRUB_GFXPAYLOAD_LINUX=keep` is optional hardening.

Note: the installed system's first boot runs `update-grub` (lumina-swap-setup
adds `resume=`), which regenerates `grub.cfg` from
`/etc/default/grub.d/lumina.cfg` — a manual `grub.cfg` edit is wiped on first
boot, so the fix must be in `build.sh` (new ISO).

## Second finding (A-11 runtime): installer shortcut leaks to installed desktop

`/home/furqan/Desktop/Install LuminaOS.desktop` exists in the installed system.
Calamares' `users` job copies `/etc/skel` (which still contains
`Desktop/Install LuminaOS.desktop`) before `lumina-live-cleanup` (job 36)
removes the skel copy. `lumina-live-cleanup` should also remove
`/home/*/Desktop/Install LuminaOS.desktop` (and the Captain has asked LUMI-52
to add this to the cleanup for the rebuilt ISO).

## Other observations

- `VBoxManage guestcontrol` as the installed user fails with
  `VERR_AUTHENTICATION_FAILURE` in the installed system (it works in the live
  session, where it accepts any credentials and always runs as `lumina`).
  There is no `sshd` in the image. Verification was therefore done from a
  terminal in the installed desktop, fetching tools from a host HTTP server on
  `10.0.2.2:8899` (VirtualBox NAT) and POSTing results back.
- `lumina-swap-setup` ran on first boot and regenerated `grub.cfg` (no
  `resume=` problem observed; the boot failure was purely the 640x480 GRUB
  fallback).
- The installed system was left with the GRUB fix applied
  (`/etc/default/grub.d/lumina.cfg` + `update-grub`); VDI persists at
  `C:\LuminaOS-Build\install20.vdi`.
