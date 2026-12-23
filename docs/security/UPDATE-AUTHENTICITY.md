# Update Authenticity and Release Integrity

**Owner:** Release subsystem owner
**Review trigger:** build pipeline, signing keys, repository configuration, CI workflow.
**Compliance tests:** `tools/test-release.py`, `tools/verify-release.sh`, `tools/test-security-policy.py`

## Release artifacts

A release consists of:

- `LuminaOS-<version>-amd64.iso`
- `.sha256` checksum file
- `.asc` detached ASCII-armored GPG signature (when `LUMINA_GPG_KEY` is set)
- `.manifest.json` release manifest: product, version, codename, build time, git revision,
  ISO size and SHA-256, and SBOM summary (package name/version/architecture/source)
- Inside the image: `/usr/share/lumina/sbom.json` (full package inventory) and
  `/usr/share/lumina/build-info.json`

## Verification

```
tools/verify-release.sh LuminaOS-<version>-amd64.iso
```

The script checks the SHA-256 file, validates the manifest against the ISO, and verifies
the detached GPG signature when present. A checksum alone proves only file consistency; the
signature establishes who built the artifact.

## CI

- Every push runs `tools/run-tests.sh` (syntax, security, policy, feature, platform, AI,
  installer, release, motion, performance suites).
- Tags build the ISO in a clean GitHub runner, sign it when `GPG_KEY_ID`/`GPG_PRIVATE_KEY`
  secrets are configured, run `verify-release.sh`, and upload ISO + signature + manifest +
  checksum to the release.

## Package and update channels

- Debian APT packages from signed Debian repositories; the Security Centre flags insecure
  APT options (`trusted=yes`, `allow-insecure`).
- Lumina desktop packages are built from this tree as versioned `.deb` packages with a
  locally signed APT repository (see `docs/PACKAGING.md` when added in Stage 4).
- Failed/interrupted updates leave a journal that drives the recovery UI
  (`/api/update/history` `recoveryNeeded`, `lumina-pkg recover`).

## Key handling

- Signing keys are never stored in the repository. CI uses repository secrets.
- Losing or rotating a key requires publishing the new fingerprint and re-signing releases.
- If release infrastructure is suspected compromised: revoke the key, publish an advisory,
  rebuild from a clean checkout of the tagged revision, and compare SBOM/manifests.
