# Known Issues and Limitations (honest disclosure)

**Updated:** 24 December 2026. Every unchecked release gate is disclosed here,
never hidden behind a "stable" label (Master Plan section 53, Assessment section 24).

## Release status
LuminaOS 1.1 is **not a stable release**. The canonical source tree passes
`tools/run-tests.sh` (377 local checks), but no ISO has been rebuilt or booted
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

## Verification approach
Run `python3 tools/release-gate.py` to see the full 71-check status with
evidence paths; pending items are listed explicitly.
