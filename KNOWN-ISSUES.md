# Known Issues and Limitations (honest disclosure)

**Updated:** 24 December 2026. Every unchecked release gate is disclosed here,
never hidden behind a "stable" label (Master Plan section 53, Assessment section 24).

## Release status
LuminaOS 1.1 is **not a stable release**. The canonical source tree passes
`tools/run-tests.sh` (648 local checks across 23 suites), but no ISO has been rebuilt or booted
from this tree in this pass.

## P0 / release-blocking work still pending
- **ISO rebuild and boot validation** — `sudo bash build.sh` on Debian/Ubuntu,
  then BIOS + UEFI boot, live session, installed system and
  `tools/validate-guest.py`.
- **Runtime security validation** — polkit `manage-units` removal, LightDM
  lock, live/install cleanup, and API token/session isolation on a real booted
  image.
- **Linux runtime integration on the new ISO** — re-run `tools/run-tests.sh`,
  `packaging/build-packages.sh`, `systemd-analyze verify` and
  `tools/verify-installed-system.py --root /` on the newly built and installed
  image (the Debian 13 guest run covered the current source tree).
- **Physical hardware validation** — Wi-Fi/Bluetooth/suspend/resume/battery/
  printers on real laptops; hardware certification DB has no verified records yet.

## Known architectural limitations
- Native X11/GTK applications are not sandboxed; per-app camera/mic permissions
  are not enforceable (listed honestly in the Privacy Centre).
- Wayland is not implemented; X11 + XRender compositing is the supported path
  (`docs/GRAPHICS-COMPATIBILITY.md`).
- Secure Boot is not claimed as tested; the Security Centre reports the
  firmware state accurately.
- Android (Waydroid) is experimental and gated on kernel binder, Weston and an
  installed system; disabled with an explanation when unsupported.
- Windows (Wine) compatibility is best-effort; no application profiles are
  marked Verified until tested and recorded in the Compatibility Centre.
- AI Assistant is optional; cloud chat needs a user-supplied Nous Portal API
  key and never executes actions without explicit confirmation.
- Full-screen screen magnification is partial (`xmag` window only).
- Reproducible binary builds are not yet verified; manifests record source
  revision, build time and SBOM for comparison.
- Endurance milestones (2/8/24/72 h) and LuminaBench full profiles require a
  booted reference machine and are reported Pending until measured.
- **API token bootstrap is not a local-process boundary.** `GET /api/auth/token`
  is gated only by browser same-origin headers (`Sec-Fetch-Site: same-origin` or
  a matching `Referer`), which stops cross-site pages and DNS rebinding, and the
  token file is `0600` so other OS users cannot read it from disk. However, any
  local process of the same user — or any local process that forges the header
  (for example `curl -H 'Sec-Fetch-Site: same-origin'`) — can fetch the session
  token. Planned fix: a per-user Unix socket with `SO_PEERCRED` (or equivalent)
  for token bootstrap and native clients.
- **Native GTK/X11 applications stay English.** The shell, all 26 Lumina pages,
  notifications, Store/Security/Privacy backend strings and the 23 desktop
  entries are localized through the 2,300+ key `en.json`/`ur.json` catalogue
  (RTL + Nastaliq), but native apps (Terminal, GTK dialogs, package names and
  command output) keep their own English interface.

## Hardware and firmware gaps (honest disclosure)
- **Firmware packages shipped:** `firmware-linux-nonfree` (pulls
  `firmware-misc-nonfree` + `firmware-amd-graphics`), `firmware-iwlwifi`,
  `firmware-realtek`, `firmware-atheros`, `firmware-brcm80211`,
  `firmware-sof-signed`, `firmware-intel-graphics`, `firmware-intel-sound`,
  `firmware-intel-misc`, `firmware-mediatek`, `firmware-cirrus`,
  `firmware-nvidia-gsp`, `firmware-linux-free`, plus `intel-microcode`,
  `amd64-microcode` and `iucode-tool`.
- **Firmware not shipped (size or niche):** `firmware-qcom-soc` (~305 MB
  installed, ARM laptops), `firmware-nvidia-tesla-535-gsp` (server GPUs),
  `firmware-b43-installer` (needs network during install), printer/scanner
  firmware and TV-capture firmware. Install them from Debian `non-free-firmware`
  if a device needs them.
- **Physical hardware is still unverified** (see P0 above): Wi-Fi, Bluetooth,
  battery/AC events, backlight keys, suspend/hibernate and touchpad gestures
  have not been exercised on a real laptop. The VirtualBox VM has no touchpad
  (only a tablet/mouse), no cpufreq driver and no hardware backlight, so
  touchpad toggles, CPU governor changes and `brightnessctl` paths are covered
  by unit tests and the API contract, not by VM hardware.
- **Touchpad controls** cover libinput tap-to-click, natural scrolling,
  disable-while-typing and scroll method (two-finger/edge/both); multi-finger
  gesture daemons (three-finger workspace swipe, pinch zoom) are not shipped.
- **Brightness** uses `brightnessctl`/sysfs backlight when present, otherwise
  xrandr software dimming, which needs an active CRTC. On a headless VM boot
  with no CRTC the API now reports an explicit error instead of pretending the
  level changed.
- **Urdu keyboard:** Debian xkb-data has no `ur` symbols file; LuminaOS ships a
  small `/usr/share/X11/xkb/symbols/ur` wrapper around `pk(urd-phonetic)` and
  registers it in `evdev.xml` at build time, falling back to `us,pk`/`pk` when
  the wrapper is not installed.
- **Time sync:** `systemd-timesyncd` is installed and enabled by `build.sh`;
  the old Nov-20 VM image predates it.

## Release gate and evidence tooling
- `tools/release-gate.py` now labels every check with an `evidenceLevel`
  (`source`, `runtime`, `source+runtime`, `none`) and a `runtimePending` flag, so
  source-verified checks are no longer presented as runtime passes. Runtime
  checks are resolved only from validated, fresh evidence records in
  `release/evidence/records/` (schema: `release/EVIDENCE_SCHEMA.md`); a `fail`
  overrides a `pass`, and stale or invalid records are rejected and listed.
- `tools/evidence.py validate` checks every record; `tools/evidence.py record`
  writes a schema-valid record with the current revision, host facts and
  artifact hash. No evidence records exist yet, so the gate remains `NOT READY
  FOR STABLE` (41 evidenced, 30 pending, 0 failed, 59 runtimePending).
- The package check note now records that 6 `.deb` packages were built on
  Debian 13 (`release/evidence/package-sha256.txt`); runtime install evidence is
  still pending.

## Verification approach
Run `python3 tools/release-gate.py` to see the full 71-check status with check
IDs, evidence levels and evidence paths; pending items are listed explicitly.
Run `python3 tools/evidence.py validate` to validate evidence records.
