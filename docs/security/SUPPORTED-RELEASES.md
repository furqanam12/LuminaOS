# Supported Releases and Support Policy

**Owner:** Release subsystem owner
**Review trigger:** every release; reviewed when a version reaches end of support.
**Compliance tests:** `tools/test-release.py`, `tools/release-gate.py`.

## Current status (24 Dec 2026)

| Version | Codename | Status | Notes |
|---|---|---|---|
| 1.0 | Aurora | Archived | Original live/install ISO in `E:/LuminaOS/ISO` |
| 1.0.1 | — | Archived fix pass | Ported into 1.1 tree |
| 1.1 | Aurora | **Source patch stage — not a stable release** | Security, reliability, packaging and motion work complete in source; ISO must be rebuilt on Debian/Ubuntu and guest/hardware validation is pending |

No release is currently labelled **Stable** or recommended for everyday use on a primary
computer until the 71-point release gate (Master Plan section 53) is evidenced on a freshly
built ISO and real hardware.

## Support lifecycle (target)

- Each stable release receives security updates for **9 months** after publication, or until
  the next stable release has been out for 3 months, whichever is longer.
- Release channels: **Stable** (default), **Beta** (preview of next milestone),
  **Development** (rolling from `master`, no stability promise).
- Every release publishes: ISO, SHA-256, GPG signature (when key configured), manifest,
  SBOM, known issues, upgrade instructions and archived previous artifacts.

## Hardware support statement

Support is defined by the hardware certification database (18-field records, levels:
Verified / Compatible / Limited / Experimental / Unsupported). "Boots" is not "Verified".
Until records exist for a device, treat it as **Experimental**. Minimum provisional targets:
64-bit dual-core, 4 GB RAM, 25 GB storage, 1366x768 display.

## Security reporting

See `docs/security/INCIDENT-RESPONSE.md`. Do not publish exploit details before a fix.

## Known limitations (disclose with every preview release)

- Physical hardware validation (Wi-Fi/Bluetooth/suspend/battery/printers) is pending.
- Native X11 apps are not sandboxed.
- Wayland session is not available; X11 + XRender compositing is the supported path.
- Android (Waydroid) support is experimental and requires kernel binder support.
- Windows application compatibility is best-effort with Wine and is not guaranteed.
