# Boot validation evidence — final ISO 795b7ae8

Real runs of the final LuminaOS 1.1 ISO (`E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso`,
2,653,388,800 bytes, sha256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`,
manifest `gitRevision 226bf531f3c5fbeed9d32e916b1178b696ef0e1c`, manifest built `2026-12-25T21:33:18+0500`;
guest `build-info.json` built `2026-12-25T14:10:11Z`)
in VirtualBox 7.2.22 headless, live session only (no hard disk attached).

Both VMs: 2048 MB RAM, 2 vCPUs, VBoxSVGA 128 MB VRAM, NAT, DVD attached on SATA port 1,
boot order DVD then disk. The live session auto-logs in as `lumina` (password `live`);
the runs were driven from the host with `VBoxManage guestcontrol` and
`VBoxManage controlvm screenshotpng`.

| Check | Gate key | Artifact |
|---|---|---|
| A-04 | `BIOS boot verified` | `bios-desktop.png` |
| A-05 | `UEFI boot verified` | `uefi-desktop.png` |
| A-06 | `Live desktop functional` | `validate-guest-live.json` |

## BIOS boot (`LuminaOS-1.1-BIOS`, firmware BIOS, 2026-12-25 16:39–16:44 UTC)

- `bios-desktop.png` — full live desktop (topbar, dock, desktop icons, widgets, Welcome window), BIOS boot, final ISO.
- `bios-desktop-calculator.png` — same session after launching Calculator through `POST /api/app/open`.
- `bios-validate-guest.json` — `tools/validate-guest.py` inside the live session: **38/38 checks passed**.
- `bios-functional.txt` — `/api/app/open {"id":"calculator"}` → `{"ok": true}`; `/api/windows` lists
  Welcome + Calculator (active, pid 3589); `/api/apps` → 65 apps.
- `bios-guest-info.txt` — kernel 6.12.122+deb13-amd64, cmdline `boot=live components quiet splash loglevel=3
  username=lumina hostname=luminaos`, `build-info.json` gitRevision `226bf53…`, os-release `LuminaOS 1.1`,
  live medium `/dev/sr0` iso9660 + squashfs loop + tmpfs overlay, session `lumina` on seat0, Xorg :0,
  xrandr 1024x768, lightdm/NetworkManager/vboxadd-service active, `/api/sys` `live: true`, `os: LuminaOS 1.1`.
- `bios-run.log` — harness log: guestcontrol ready at 54 s, shell + API 200 at 106 s, desktop painted 140 s
  after startvm, validate-guest rc=0.
- `bios-VBox.log` — VirtualBox VM log for the run.

## UEFI boot (`LuminaOS-1.1-UEFI`, firmware EFI, 2026-12-25 16:48–16:52 UTC)

- `uefi-desktop.png` — full live desktop (topbar, dock, desktop icons, widgets, Welcome window), UEFI boot, final ISO.
- `uefi-desktop-calculator.png` — same session after launching Calculator through `POST /api/app/open`.
- `uefi-validate-guest.json` — `tools/validate-guest.py` inside the live session: **38/38 checks passed**.
- `uefi-functional.txt` — `/api/app/open {"id":"calculator"}` → `{"ok": true}`; `/api/windows` lists
  Welcome + Calculator (active, pid 3571); `/api/apps` → 65 apps.
- `uefi-guest-info.txt` — same live-session facts as BIOS (build-info gitRevision `226bf53…`, `/dev/sr0`,
  squashfs + overlay, session `lumina`, Xorg :0, `/api/sys` `live: true`).
- `uefi-run.log` — harness log: guestcontrol ready at 64 s, shell + API 200 at 91 s, desktop painted 130 s
  after startvm, validate-guest rc=0.
- `uefi-VBox.log` — VirtualBox VM log for the run.

## Notes

- `validate-guest-live.json` is the UEFI live-session validator output (identical 38/38 result to the BIOS run).
- Boot-to-desktop times are wall-clock from `VBoxManage startvm` to the first guestcontrol probe where
  `lumina-shell` was running and `/api/sys` answered HTTP 200 with the per-boot token (probe interval ~5 s):
  BIOS 116 s, UEFI 96 s; the desktop is fully painted ~20–40 s later (screenshot > 800 KB). The host was also
  running another 2 GB validation VM during these runs.
- The only journal `err` lines in both live sessions are `pipewire-pulse` D-Bus/autolaunch warnings
  (no audio device in the VM); no LuminaOS service errors.
- Both VMs were powered off after their runs; no hard disk was attached, so nothing was installed or modified.
- Earlier runs on ISO `42ed9f86` and `ea06af85` were superseded; those ISOs are archived under
  `E:\LuminaOS-Artifacts\archive\`.
