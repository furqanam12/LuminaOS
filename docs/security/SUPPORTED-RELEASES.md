# Supported Releases and Support Policy

**Owner:** Release subsystem owner
**Review trigger:** every release; reviewed when a version reaches end of support.
**Compliance tests:** `tools/test-release.py`, `tools/release-gate.py`.
**Status labels:** see `SECURITY.md` (enforced / partially enforced / policy only).

## Current status (27 Dec 2026)

| Version | Codename | Status | Notes |
|---|---|---|---|
| 1.0 | Aurora | Archived | Original live/install ISO at `E:/LuminaOS/ISO/LuminaOS-1.0-amd64.iso`; source and report in `E:/LuminaOS/Archive/LuminaOS-1.0` |
| 1.0.1 | — | Archived fix pass | Ported into the 1.1 tree |
| 1.1 | Aurora | **Not a stable release** | ISO `E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso` (sha256 `795b7ae8…0993`, built 25 Dec 2026, gitRevision `226bf53`) built and validated in VirtualBox (BIOS/UEFI live desktop, offline Calamares install, post-install boot). Release gate verdict: **NOT READY FOR STABLE** (master report: 69 evidenced, 2 pending — A-08 physical installation and C-11 battery; 31 runtime-pending checks). Checksum-only, unsigned. |
| 1.1.1 | — | Branch, not a release | Post-ISO fixes on branch `1.1.1`; not in the 1.1 ISO; rebuild and validation pending |

No release is currently labelled **Stable** or recommended for everyday use on a
primary computer until the 71-point release gate (Master Plan section 53) is
fully evidenced on a freshly built ISO and real hardware. — **enforced** (the
gate reports `NOT READY FOR STABLE`; `tools/release-gate.py`).

## Support lifecycle (target)

- Each stable release receives security updates for **9 months** after
  publication, or until the next stable release has been out for 3 months,
  whichever is longer. — **policy only**.
- Release channels: **Stable** (default), **Beta** (preview of next milestone),
  **Development** (rolling from `master`, no stability promise). — **policy only**.
- Every release publishes: ISO, SHA-256, GPG signature (when a key is
  configured), manifest, SBOM, known issues, upgrade instructions and archived
  previous artifacts. — **partially enforced** (`build.sh` produces the ISO,
  SHA-256, manifest and SBOM; the signature is optional; known issues and
  upgrade instructions are written by hand).

## Hardware support statement

Support is defined by the hardware certification database (18-field records,
levels: Verified / Compatible / Limited / Experimental / Unsupported). "Boots"
is not "Verified". Until records exist for a device, treat it as
**Experimental**. Minimum provisional targets: 64-bit dual-core, 4 GB RAM,
25 GB storage, 1366x768 display. — **policy only** (no verified records exist
yet; see `KNOWN-ISSUES.md`).

## Security reporting

See `docs/security/INCIDENT-RESPONSE.md`. Do not publish exploit details before
a fix. — **policy only**.

## Known limitations (disclose with every preview release)

- Physical hardware validation (Wi-Fi/Bluetooth/suspend/battery/printers) is
  pending.
- Native X11 apps are not sandboxed.
- Wayland session is not available; X11 + XRender compositing is the supported
  path.
- Android (Waydroid) support is experimental and requires kernel binder support.
- Windows application compatibility is best-effort with Wine and is not
  guaranteed.
- **API token boundary is the user account, not the process:** there is no
  HTTP token bootstrap (`/api/auth/token` returns `404`); `lumina-shell` and
  `lumina-app` inject the token into their own WebKit pages, and native clients
  read the `0600` token file. Other local users, cross-site pages and DNS
  rebinding are protected against; processes of the same user can read the
  token file by design. Tokenless pixel routes remain forgeable but expose only
  confined pixel data. See `SECURITY.md` and `KNOWN-ISSUES.md`.
- The 1.1 ISO is not GPG-signed; signing is opt-in via `LUMINA_GPG_KEY`.
