# Update Authenticity and Release Integrity

**Owner:** Release subsystem owner
**Review trigger:** build pipeline, signing keys, repository configuration, CI workflow.
**Compliance tests:** `tools/test-release.py`, `tools/verify-release.sh`, `tools/test-security-policy.py`
**Status labels:** see `SECURITY.md` (enforced / partially enforced / policy only).

## Release artifacts

A release consists of:

- `LuminaOS-<version>-amd64.iso`
- `.sha256` checksum file
- `.asc` detached ASCII-armored GPG signature (only when `LUMINA_GPG_KEY` is set)
- `.manifest.json` release manifest: product, version, codename, build time, git
  revision, ISO size and SHA-256, and SBOM summary (package name/version/
  architecture/source)
- Inside the image: `/usr/share/lumina/sbom.json` (full package inventory) and
  `/usr/share/lumina/build-info.json`

— **enforced** (`build.sh`; `test-release.py` checks the wiring). The signature
is optional: **no signed ISO has been published yet**.

## Verification

```
tools/verify-release.sh LuminaOS-<version>-amd64.iso
```

The script checks the SHA-256 file and validates the manifest against the ISO
when present, and verifies the detached GPG signature when present. A missing
`.sha256`, manifest or `.asc` is a **warning**, not a failure. A checksum alone
proves only file consistency; the signature establishes who built the artifact.
— **partially enforced** (signature is optional and missing signatures only
warn).

## CI

- Every push and pull request runs `tools/run-tests.sh` (syntax, security,
  policy, feature, platform, AI, installer, release, motion, performance and
  other suites). — **enforced** (`.github/workflows/ci.yml`).
- Tags (`v*`) build the ISO in a clean GitHub runner, sign it when
  `GPG_KEY_ID`/`GPG_PRIVATE_KEY` secrets are configured, run
  `verify-release.sh`, upload the ISO, signature (when present), manifest and
  checksum as workflow artifacts, and attach the ISO, signature (when present)
  and checksum to the GitHub Release. — **partially enforced** (signing is
  optional; the manifest is a workflow artifact, not a release asset).
- Target (LUMI-86): `tools/check-policies.py` runs in `tools/run-tests.sh` and
  CI and requires release signing for tagged builds. — **policy only** today.

## Package and update channels

- Debian APT packages come from signed Debian repositories; the Security Centre
  flags insecure APT options (`trusted=yes`, `allow-insecure`,
  `allow-unauthenticated`, `Acquire::AllowInsecureRepositories`). — **enforced**
  (advisory scan).
- Lumina desktop packages are built from this tree as versioned `.deb` packages
  (`packaging/build-packages.sh`). `tools/build-repo.sh` builds a local APT
  repository that is signed only when `LUMINA_REPO_GPG_KEY` is set; without a
  key it explicitly warns that the repository is UNSIGNED and must not be added
  as a trusted source (see `docs/PACKAGING.md`). — **partially enforced**
  (repository signing is opt-in).
- Failed/interrupted updates leave a journal that drives the recovery UI
  (`/api/update/history` `recoveryNeeded`, `lumina-pkg recover`). — **enforced**.

## Key handling

- Signing keys are never stored in the repository. CI uses repository secrets.
  — **enforced** (no key material in the tree; CI reads secrets).
- Losing or rotating a key requires publishing the new fingerprint and
  re-signing releases. — **policy only** (no published key or fingerprint yet).
- If release infrastructure is suspected compromised: revoke the key, publish an
  advisory, rebuild from a clean checkout of the tagged revision, and compare
  SBOM/manifests. — **policy only**.
