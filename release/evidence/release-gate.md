# LuminaOS Release Gate

**Verdict:** NOT READY FOR STABLE (see pending/failed checks)

**Generated:** 2026-12-25T22:06:46+0500  
**Gate evidence:** `release/evidence/gate-evidence.json` — 9 valid entries, 5 problem(s)  
**Evidence records:** 1 valid, 0 problem(s)  
**Runtime verification pending:** 50 check(s)  
**Schema:** `release/evidence/schema/lumina-evidence.schema.json`

| Group | Evidenced | Pending | Failed | Runtime pending |
|---|---:|---:|---:|---:|
| A. Build and installation | 13 | 1 | 0 | 5 |
| B. Security | 12 | 0 | 0 | 7 |
| C. Performance | 3 | 9 | 0 | 11 |
| D. Reliability | 8 | 4 | 0 | 12 |
| E. Updates and maintenance | 8 | 1 | 0 | 5 |
| F. User experience | 6 | 6 | 0 | 10 |

## A. Build and installation
| Done | ID | Requirement | Evidence | Level |
|---|---|---|---|---|
| ✓ | A-01 | Clean build succeeds | ISO rebuilt from the patched 8916ec5 rootfs (build-info.json gitRevision 226bf53, built 2026-12-25T14:10:11Z) with the 900f37a + 226bf53 fixes (GRUB_GFXMODE=1920x1080,1280x800,1024x768,auto + GRUB_GFXPAYLOAD_LINUX=keep; lumina-live-cleanup removes /home/*/Desktop/Install LuminaOS.desktop; org.luminaos.pkg polkit action allow_gui=true) using build.sh's mksquashfs flags (xz, 1M blocks, 4 vCPUs, 14:10:17-16:09:34 UTC, SQUASH_RC=0) and grub-mkrescue (16:17:35-16:18:12 UTC, GRUB_RC=0); ISO 2,653,388,800 bytes sha256 795b7ae8...0993; manifest gitRevision 226bf53 with 2069 packages; sha256sum -c OK on E:\LuminaOS-Artifacts. Reconstruction build: rootfs patched from the 04:23 UTC debootstrap/customize tree, re-squashed; not a fresh debootstrap. | runtime |
| ✓ | A-02 | Build manifest recorded | tools/build-manifest.py wired into build.sh; no completed build manifest yet | source |
| ✓ | A-03 | Release artifacts authenticated | Signing/verification tooling present; no signed ISO built yet | source |
| ✓ | A-04 | BIOS boot verified | VirtualBox 7.2.22 BIOS (non-EFI) VM, DVD-only (no disk), 2048 MB / 2 vCPU / VBoxSVGA booted the final ISO 795b7ae8 (manifest gitRevision 226bf53) from DVD: GRUB -> live session auto-login lumina -> LuminaOS 1.1 live desktop (topbar, dock, desktop icons, widgets, Welcome window). lumina-shell running and /api/sys HTTP 200 at 106 s after startvm, desktop fully painted at 140 s; tools/validate-guest.py 38/38 checks passed; Calculator launched via POST /api/app/open and listed active in /api/windows (pid 3589); build-info.json gitRevision 226bf531f3c5fbeed9d32e916b1178b696ef0e1c; live medium /dev/sr0 iso9660 + squashfs + tmpfs overlay. | runtime |
| ✓ | A-05 | UEFI boot verified | VirtualBox 7.2.22 EFI-firmware VM, DVD-only (no disk), 2048 MB / 2 vCPU / VBoxSVGA booted the final ISO 795b7ae8 (manifest gitRevision 226bf53) from DVD: EFI GRUB -> live session auto-login lumina -> LuminaOS 1.1 live desktop (topbar, dock, desktop icons, widgets, Welcome window). lumina-shell running and /api/sys HTTP 200 at 91 s after startvm, desktop fully painted at 130 s; tools/validate-guest.py 38/38 checks passed; Calculator launched via POST /api/app/open and listed active in /api/windows (pid 3571); build-info.json gitRevision 226bf531f3c5fbeed9d32e916b1178b696ef0e1c; live medium /dev/sr0 iso9660 + squashfs + tmpfs overlay. | runtime |
| ✓ | A-06 | Live desktop functional | Live session on the final ISO 795b7ae8 (BIOS and UEFI boots): tools/validate-guest.py 38/38 checks passed in both boots (local API 127.0.0.1:7700, settings schema, 65-app catalogue, system checks 9/10 with only installed-system/bootloader checks deferred in live mode, files, GRUB safe graphics entry, shortcuts). POST /api/app/open {"id":"calculator"} returned {"ok":true} and /api/windows listed Welcome + Calculator (active) in both boots; desktop screenshots show topbar, dock, desktop icons, widgets, Welcome window and the Calculator window; /api/sys reports live=true, os=LuminaOS 1.1, hostname=luminaos, user=lumina. | runtime |
| ✓ | A-07 | Installation to disposable disk verified | Calamares (Debian 13) installed LuminaOS 1.1 from ISO 795b7ae8 to the blank 20 GB VDI (VBOX HARDDISK /dev/sda, erase disk, MSDOS table, 20479 MiB ext4, bootloader /dev/sda): all 37/37 jobs completed, completion succeeded at 16:59:15 UTC (14 min 29 s from Install click at 16:44:46 UTC at 2048 MB RAM); lumina-live-cleanup ran as job 36/37 before umount (job 37/37). | runtime |
| □ | A-08 | Physical installation verified | Requires physical hardware test | none |
| ✓ | A-09 | Offline installation verified | Install ran with the VM network adapter removed (VBoxManage modifyvm --nic1 none): live session had only lo (no IPv4, no route, nmcli disconnected); Calamares completed all 37/37 jobs offline and the installed system booted with no network during install. | runtime |
| ✓ | A-10 | Post-installation boot verified | As-installed GRUB config (GRUB_GFXMODE=1920x1080,1280x800,1024x768,auto + GRUB_GFXPAYLOAD_LINUX=keep, build.sh 900f37a) booted the installed system from disk with the ISO detached: Aurora greeter at 1024x768 (44 s after start, 17:01:15 UTC), login furqan/1312 reached the Lumina desktop at 17:02:37 UTC; grub.cfg includes resume=UUID=a614cfb3-60ef-4e7b-b509-0656786e2b4f resume_offset=4489216 from lumina-swap-setup and still boots. | runtime |
| ✓ | A-11 | Live-session defaults absent from installed system | Cleanup specification + Calamares shellprocess implemented; runtime check pending | source |
| ✓ | A-12 | Correct personal account created | Calamares users.conf sets doAutologin: false; runtime install pending | source |
| ✓ | A-13 | Installation media removal verified | ISO ejected from the VM (SATA-1-0=emptydrive, showvminfo saved) and the VM booted from the 20 GB disk (boot1=disk, boot2=dvd) to the installed Aurora greeter and furqan desktop; no ISO attached. | runtime |
| ✓ | A-14 | Unsupported installation scenarios documented | KNOWN-ISSUES.md | source |

## B. Security
| Done | ID | Requirement | Evidence | Level |
|---|---|---|---|---|
| ✓ | B-01 | Authorization model documented | docs/security/SECURITY-ARCHITECTURE.md | source |
| ✓ | B-02 | Sensitive system operations appropriately authorized | polkit auth_admin + manage-units removed; runtime verification pending | source |
| ✓ | B-03 | Privileged Store operations reviewed | lumina-pkg argument validation + core package protection | source |
| ✓ | B-04 | Session isolation reviewed | Per-session port/token isolation documented; two-session runtime test pending | source |
| ✓ | B-05 | WebKit security configuration verified | CSP + Referrer-Policy on HTML; runtime WebKit audit pending | source |
| ✓ | B-06 | Login protection verified | LightDM greeter configured; runtime PAM test pending | source |
| ✓ | B-07 | Screen locking verified | light-locker/LightDM lock implemented; crash/VT-switch test pending | source |
| ✓ | B-08 | Installed credentials protected | Keyring or 0600 file, token 0600; runtime permission audit pending | source |
| ✓ | B-09 | Software sources documented | Security Centre checks APT sources for insecure options | source |
| ✓ | B-10 | Security update delivery established | Daily timer enabled in build; delivery test pending | source |
| ✓ | B-11 | Security reporting process established | docs/security/INCIDENT-RESPONSE.md | source |
| ✓ | B-12 | Private information excluded from routine diagnostics | Diagnostics omit audit/shell logs by default | source |

## C. Performance
| Done | ID | Requirement | Evidence | Level |
|---|---|---|---|---|
| □ | C-01 | 1.0 baseline recorded | Pending independent 1.0 measurement | none |
| □ | C-02 | 1.1 Balanced benchmark recorded | Pending LuminaBench run on reference hardware | none |
| □ | C-03 | 1.1 Low-power benchmark recorded | Pending LuminaBench run on reference hardware | none |
| ✓ | C-04 | Independent measurement corroborates results | LuminaBench reads /proc independently; no measured report yet | source |
| □ | C-05 | Idle CPU documented | Pending measured result | none |
| □ | C-06 | Memory documented | Pending measured result | none |
| □ | C-07 | Application launch times measured | Pending measured result | none |
| □ | C-08 | Frame consistency measured | Pending measured result | none |
| ✓ | C-09 | Wallpaper memory evaluated | Arithmetic estimates in LuminaBench; actual pipeline profiling pending | source |
| □ | C-10 | Long-duration memory behavior evaluated | Pending endurance run (2h/8h/24h/72h) | none |
| □ | C-11 | Battery behavior tested | Pending physical laptop test | none |
| ✓ | C-12 | Performance claims supported by evidence | Compatibility matrix uses Pending rather than fabricated results | source |

## D. Reliability
| Done | ID | Requirement | Evidence | Level |
|---|---|---|---|---|
| ✓ | D-01 | Application failure handling verified | Five-state design + escaped errors; runtime failure injection pending | source |
| ✓ | D-02 | Shell recovery tested | Bounded supervisor implemented; runtime crash injection pending | source |
| ✓ | D-03 | Settings recovery tested | Atomic writes, corrupt backup, reversible revisions; restore test pending | source |
| ✓ | D-04 | Unsaved document recovery tested | Notepad draft autosave/recovery implemented; runtime test pending | source |
| ✓ | D-05 | Interrupted file operation behavior tested | Atomic .part finalisation + operation cancellation; runtime test pending | source |
| ✓ | D-06 | Low storage tested | Pre-check implemented; low-storage runtime test pending | source |
| □ | D-07 | Low memory tested | Pending low-memory VM/hardware test | none |
| □ | D-08 | Sleep and resume tested | Pending physical/VM suspend test | none |
| □ | D-09 | Network disconnection tested | Pending runtime test | none |
| ✓ | D-10 | Safe graphics tested | GRUB safe-graphics entry implemented; boot test pending | source |
| ✓ | D-11 | Minimal desktop tested | Minimal session implemented; boot test pending | source |
| □ | D-12 | Extended endurance test passed | Pending 2h/8h/24h/72h endurance run | none |

## E. Updates and maintenance
| Done | ID | Requirement | Evidence | Level |
|---|---|---|---|---|
| ✓ | E-01 | Desktop packages versioned | packaging/build-packages.sh defines versioned .deb set; 6 packages built on Debian 13 (release/evidence/package-sha256.txt); runtime install evidence pending | source |
| □ | E-02 | Upgrade workflow tested | Pending package upgrade test | none |
| ✓ | E-03 | Update history available | api.py update history | source |
| ✓ | E-04 | Failed update recovery tested | Journal + repair UI implemented; runtime interrupted-update test pending | source |
| ✓ | E-05 | Release channels documented | ROADMAP.md + Update Centre channel info | source |
| ✓ | E-06 | Previous release artifacts archived | E:\LuminaOS-Artifacts\archive holds the previous 2025-11-20 release (ISO 1298214912 bytes + sha256 + zip with release/build-manifest.json) and the earlier 1fe92a0, 42ed9f86 and ea06af85 builds of 1.1 (ISO 2653388800 bytes + sha256 + manifest each). Computed sha256 of all four archived ISOs matches their recorded checksums (3b74fc2e...dc4a4, c8203781...d2dd2, 42ed9f86...8dbb, ea06af85...41fb). The current release ISO 795b7ae8...0993 (gitRevision 226bf53) is the only ISO at the top level. | runtime |
| ✓ | E-07 | Support lifecycle documented | docs/security/SUPPORTED-RELEASES.md | source |
| ✓ | E-08 | Backup restoration verified | Unit-tested staging/rollback; full restore on built ISO pending | source |
| ✓ | E-09 | Software inventory recorded | SBOM generator wired into build; no built image inventory yet | source |

## F. User experience
| Done | ID | Requirement | Evidence | Level |
|---|---|---|---|---|
| ✓ | F-01 | No misleading placeholder features | Unknown/0 distinction + honest errors; full UI audit pending | source |
| □ | F-02 | Desktop shortcuts function correctly | Runtime .desktop launch test pending (gate evidence rejected: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)) | none |
| ✓ | F-03 | Files operations reliable | Incremental large-directory rendering + tests; runtime 50k-item test pending | source |
| ✓ | F-04 | Settings reflect actual system state | Requested/saved/effective state + reversible revisions | source |
| □ | F-05 | Store installation and removal verified | Runtime install/remove test pending | none |
| ✓ | F-06 | Task Manager accurately reports supported statistics | First sample unknown, guest exclusion, iowait idle; runtime comparison pending | source |
| ✓ | F-07 | Accessibility basics verified | Real backend checks + Orca focus bridge; runtime keyboard/screen-reader test pending | source |
| □ | F-08 | Keyboard navigation verified | Runtime full keyboard traversal test pending (gate evidence rejected: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)) | none |
| □ | F-09 | Light and dark themes verified | Runtime visual check pending (gate evidence rejected: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)) | none |
| □ | F-10 | Small-screen layouts verified | Runtime 1366x768 check pending (gate evidence rejected: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)) | none |
| □ | F-11 | High-resolution display behavior verified | Runtime HiDPI check pending (gate evidence rejected: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)) | none |
| ✓ | F-12 | Known limitations documented | KNOWN-ISSUES.md | source |

## Gate evidence (`release/evidence/gate-evidence.json`)

| Requirement | Artifact | Recorded | ISO SHA-256 | Evidence |
|---|---|---|---|---|
| BIOS boot verified | `release/evidence/boot/bios-desktop.png` | 2026-12-25T16:53:00Z | `795b7ae8a3d0d252` | VirtualBox 7.2.22 BIOS (non-EFI) VM, DVD-only (no disk), 2048 MB / 2 vCPU / VBoxSVGA booted the final ISO 795b7ae8 (manifest gitRevision 226bf53) from DVD: GRUB -> live session auto-login lumina -> LuminaOS 1.1 live desktop (topbar, dock, desktop icons, widgets, Welcome window). lumina-shell running and /api/sys HTTP 200 at 106 s after startvm, desktop fully painted at 140 s; tools/validate-guest.py 38/38 checks passed; Calculator launched via POST /api/app/open and listed active in /api/windows (pid 3589); build-info.json gitRevision 226bf531f3c5fbeed9d32e916b1178b696ef0e1c; live medium /dev/sr0 iso9660 + squashfs + tmpfs overlay. |
| Clean build succeeds | `release/evidence/iso-build.log` | 2026-12-25T16:35:05Z | `795b7ae8a3d0d252` | ISO rebuilt from the patched 8916ec5 rootfs (build-info.json gitRevision 226bf53, built 2026-12-25T14:10:11Z) with the 900f37a + 226bf53 fixes (GRUB_GFXMODE=1920x1080,1280x800,1024x768,auto + GRUB_GFXPAYLOAD_LINUX=keep; lumina-live-cleanup removes /home/*/Desktop/Install LuminaOS.desktop; org.luminaos.pkg polkit action allow_gui=true) using build.sh's mksquashfs flags (xz, 1M blocks, 4 vCPUs, 14:10:17-16:09:34 UTC, SQUASH_RC=0) and grub-mkrescue (16:17:35-16:18:12 UTC, GRUB_RC=0); ISO 2,653,388,800 bytes sha256 795b7ae8...0993; manifest gitRevision 226bf53 with 2069 packages; sha256sum -c OK on E:\LuminaOS-Artifacts. Reconstruction build: rootfs patched from the 04:23 UTC debootstrap/customize tree, re-squashed; not a fresh debootstrap. |
| Correct personal account created | `release/evidence/install/installed-system-facts.log` | 2026-12-25T17:04:06Z | `795b7ae8a3d0d252` | Installed system: furqan uid 1000 gid 1000 'Furqan Amin' /home/furqan /bin/bash, groups furqan lp dialout cdrom floppy sudo audio video plugdev users scanner bluetooth netdev vboxadd; no lumina user; no /etc/lumina/autologin-user; LightDM drop-ins 50-lumina.conf + 60-lumina-session.conf select lumina-greeter/lumina with no autologin; login as furqan/1312 verified at the greeter. |
| Installation media removal verified | `release/evidence/install/media-removal.log` | 2026-12-25T17:00:17Z | `795b7ae8a3d0d252` | ISO ejected from the VM (SATA-1-0=emptydrive, showvminfo saved) and the VM booted from the 20 GB disk (boot1=disk, boot2=dvd) to the installed Aurora greeter and furqan desktop; no ISO attached. |
| Installation to disposable disk verified | `release/evidence/install/12-install-finished.png` | 2026-12-25T16:59:15Z | `795b7ae8a3d0d252` | Calamares (Debian 13) installed LuminaOS 1.1 from ISO 795b7ae8 to the blank 20 GB VDI (VBOX HARDDISK /dev/sda, erase disk, MSDOS table, 20479 MiB ext4, bootloader /dev/sda): all 37/37 jobs completed, completion succeeded at 16:59:15 UTC (14 min 29 s from Install click at 16:44:46 UTC at 2048 MB RAM); lumina-live-cleanup ran as job 36/37 before umount (job 37/37). |
| Live desktop functional | `release/evidence/boot/validate-guest-live.json` | 2026-12-25T16:53:00Z | `795b7ae8a3d0d252` | Live session on the final ISO 795b7ae8 (BIOS and UEFI boots): tools/validate-guest.py 38/38 checks passed in both boots (local API 127.0.0.1:7700, settings schema, 65-app catalogue, system checks 9/10 with only installed-system/bootloader checks deferred in live mode, files, GRUB safe graphics entry, shortcuts). POST /api/app/open {"id":"calculator"} returned {"ok":true} and /api/windows listed Welcome + Calculator (active) in both boots; desktop screenshots show topbar, dock, desktop icons, widgets, Welcome window and the Calculator window; /api/sys reports live=true, os=LuminaOS 1.1, hostname=luminaos, user=lumina. |
| Live-session defaults absent from installed system | `release/evidence/install/installed-check.json` | 2026-12-25T17:04:06Z | `795b7ae8a3d0d252` | tools/verify-installed-system.py --root / --json inside the installed system: ok=true, violations=[], autologin=null, autologinDropins=[]; /etc/live, /usr/lib/live/config/2000-lumina, /etc/sudoers.d/lumina*, /home/lumina, 55-lumina-live.conf, lumina-install.desktop and skel shortcut absent; /home/furqan/Desktop empty (no Install LuminaOS.desktop); live-boot/live-config/calamares-settings-debian removed. |
| Offline installation verified | `release/evidence/install/02-offline-proof.log` | 2026-12-25T16:40:42Z | `795b7ae8a3d0d252` | Install ran with the VM network adapter removed (VBoxManage modifyvm --nic1 none): live session had only lo (no IPv4, no route, nmcli disconnected); Calamares completed all 37/37 jobs offline and the installed system booted with no network during install. |
| Post-installation boot verified | `release/evidence/install/13-installed-greeter.png` | 2026-12-25T17:01:15Z | `795b7ae8a3d0d252` | As-installed GRUB config (GRUB_GFXMODE=1920x1080,1280x800,1024x768,auto + GRUB_GFXPAYLOAD_LINUX=keep, build.sh 900f37a) booted the installed system from disk with the ISO detached: Aurora greeter at 1024x768 (44 s after start, 17:01:15 UTC), login furqan/1312 reached the Lumina desktop at 17:02:37 UTC; grub.cfg includes resume=UUID=a614cfb3-60ef-4e7b-b509-0656786e2b4f resume_offset=4489216 from lumina-swap-setup and still boots. |
| Previous release artifacts archived | `release/evidence/updates/archive-check.log` | 2026-12-25T16:36:00Z | `795b7ae8a3d0d252` | E:\LuminaOS-Artifacts\archive holds the previous 2025-11-20 release (ISO 1298214912 bytes + sha256 + zip with release/build-manifest.json) and the earlier 1fe92a0, 42ed9f86 and ea06af85 builds of 1.1 (ISO 2653388800 bytes + sha256 + manifest each). Computed sha256 of all four archived ISOs matches their recorded checksums (3b74fc2e...dc4a4, c8203781...d2dd2, 42ed9f86...8dbb, ea06af85...41fb). The current release ISO 795b7ae8...0993 (gitRevision 226bf53) is the only ISO at the top level. |
| UEFI boot verified | `release/evidence/boot/uefi-desktop.png` | 2026-12-25T16:53:00Z | `795b7ae8a3d0d252` | VirtualBox 7.2.22 EFI-firmware VM, DVD-only (no disk), 2048 MB / 2 vCPU / VBoxSVGA booted the final ISO 795b7ae8 (manifest gitRevision 226bf53) from DVD: EFI GRUB -> live session auto-login lumina -> LuminaOS 1.1 live desktop (topbar, dock, desktop icons, widgets, Welcome window). lumina-shell running and /api/sys HTTP 200 at 91 s after startvm, desktop fully painted at 130 s; tools/validate-guest.py 38/38 checks passed; Calculator launched via POST /api/app/open and listed active in /api/windows (pid 3571); build-info.json gitRevision 226bf531f3c5fbeed9d32e916b1178b696ef0e1c; live medium /dev/sr0 iso9660 + squashfs + tmpfs overlay. |

### Rejected gate-evidence entries

- `Desktop shortcuts function correctly`: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)
- `High-resolution display behavior verified`: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)
- `Keyboard navigation verified`: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)
- `Light and dark themes verified`: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)
- `Small-screen layouts verified`: iso_sha256 does not match any ISO found (../../../LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso)

## Evidence records

| Record | Generated | Revision | Freshness | Artifact | Results |
|---|---|---|---|---|---:|
| `release/evidence/records/iso-build-2026-12-25.json` | 2026-12-25T16:34:58Z | `226bf531f3c5` | non-build-commits | verified | 1 |
