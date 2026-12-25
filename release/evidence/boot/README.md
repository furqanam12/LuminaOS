# Boot validation evidence — final ISO 42ed9f86

Real runs of the final LuminaOS 1.1 ISO (`E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso`,
2,653,388,800 bytes, sha256 `42ed9f860e9baf42437d8aecf580f0a374fbbf0e47b69fa76964a9bc49aa8dbb`,
manifest `gitRevision 8916ec592008322cab33540d3c5342bce9bb8413`, built `2026-12-25T12:55:46+0500`)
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

## BIOS boot (`LuminaOS-1.1-BIOS`, firmware BIOS, 2026-12-25 09:01–09:04 UTC)

- `bios-desktop.png` — full live desktop (topbar, dock, desktop icons, widgets, Welcome window), BIOS boot, final ISO.
- `bios-desktop-calculator.png` — same session after launching Calculator through `POST /api/app/open`.
- `bios-validate-guest.json` — `tools/validate-guest.py` inside the live session: **38/38 checks passed**.
- `bios-functional.txt` — `/api/app/open {"id":"calculator"}` → `{"ok": true}`; `/api/windows` lists
  Welcome + Calculator (active, pid 3558); `/api/apps` → 65 apps.
- `bios-guest-info.txt` — kernel 6.12.122+deb13-amd64, cmdline `boot=live components quiet splash loglevel=3
  username=lumina hostname=luminaos`, `build-info.json` gitRevision `8916ec5…`, os-release `LuminaOS 1.1`,
  live medium `/dev/sr0` iso9660 + squashfs loop + tmpfs overlay, session `lumina` on seat0, Xorg :0,
  xrandr 1024x768, lightdm/NetworkManager/vboxadd-service active, `/api/sys` `live: true`, `os: LuminaOS 1.1`.
- `bios-run.log` — harness log: guestcontrol ready at 45 s, shell + API 200 at 70 s, validate-guest rc=0.
- `bios-VBox.log` — VirtualBox VM log for the run.

## UEFI boot (`LuminaOS-1.1-UEFI`, firmware EFI, 2026-12-25 09:09–09:12 UTC)

- `uefi-desktop.png` — full live desktop (topbar, dock, desktop icons, widgets, Welcome window), UEFI boot, final ISO.
- `uefi-desktop-calculator.png` — same session after launching Calculator through `POST /api/app/open`.
- `uefi-validate-guest.json` — `tools/validate-guest.py` inside the live session: **38/38 checks passed**.
- `uefi-functional.txt` — `/api/app/open {"id":"calculator"}` → `{"ok": true}`; `/api/windows` lists
  Welcome + Calculator (active, pid 3553); `/api/apps` → 65 apps.
- `uefi-guest-info.txt` — same live-session facts as BIOS (build-info gitRevision `8916ec5…`, `/dev/sr0`,
  squashfs + overlay, session `lumina`, Xorg :0, `/api/sys` `live: true`).
- `uefi-run.log` — harness log: guestcontrol ready at 47 s, shell + API 200 at 72 s, validate-guest rc=0.
- `uefi-VBox.log` — VirtualBox VM log for the run.

## Notes

- `validate-guest-live.json` is the UEFI live-session validator output (identical 38/38 result to the BIOS run).
- Boot-to-desktop times are wall-clock from `VBoxManage startvm` to the first guestcontrol probe where
  `lumina-shell` was running and `/api/sys` answered HTTP 200 with the per-boot token (probe interval ~5 s,
  host also running other validation VMs): BIOS 70 s, UEFI 72 s.
- The only journal `err` lines in both live sessions are `pipewire-pulse` D-Bus/autolaunch warnings
  (no audio device in the VM); no LuminaOS service errors.
- Both VMs were powered off after their runs; no hard disk was attached, so nothing was installed or modified.
