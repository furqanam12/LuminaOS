# Artifact manifest

## Historical source snapshots (superseded)

These earlier cumulative patch zips are superseded by the canonical git tree and are recorded here for provenance only:

| Artifact | Files | Size | SHA-256 |
|---|---:|---:|---|
| `LuminaOS-Performance-Patch-1.1.zip` | 128 | 44,371,050 | `edfd3e17bbce31db17004997707ebe5e54308c72014db81157725b94751423d8` |
| `LuminaOS-Installer-FirstRun-Patch.zip` | 135 | 44,381,211 | `a5ef33e9f0772ef841703add41db034f7472115920f78c331d90bb8c16fa32f9` |
| `LuminaOS-Features-1.4-1.5-Patch.zip` | 138 | 44,393,458 | `3be3efd05bffb290a3442531b6308c636ad2c83d91ea32673f9b470ee72acf44` |

## Current source

The canonical source is this git repository (branch `master`); releases are git tags and no patch zips are produced. The 6 versioned `.deb` packages built on Debian 13 are recorded in `release/evidence/package-sha256.txt` (lumina-core, shell, ui, apps, live-config, desktop).

## Final 1.1 ISO

Built on Debian 13 with `build.sh`; artifacts are in `E:\LuminaOS\Artifacts\`:

| Artifact | Name | Status |
|---|---|---|
| ISO | `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` | Built — 2,653,388,800 bytes, SHA-256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`, manifest gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`, 2069 packages, built 2026-12-25T21:33:18+0500 |
| ISO checksum | `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso.sha256` | Present — `sha256sum -c` passes |
| Build manifest | `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso.manifest.json` | Present — ISO digest, source revision, SBOM summary (2069 packages) |
| Guest validation output | `release/evidence/boot/validate-guest-live.json` | Present — 38/38 on the live ISO (BIOS and UEFI) |
| Installed-system check | `release/evidence/install/installed-check.json` | Present — `verify-installed-system.py` `ok: true` |
| Balanced benchmark | `release/evidence/perf/luminabench-balanced.{json,md}` | Present — measured on the installed system from ISO `795b7ae8` |
| Low-power benchmark | `release/evidence/perf/luminabench-lowpower.{json,md}` | Present — measured on the installed system from ISO `795b7ae8` |
| Performance and reliability evidence | `release/evidence/perf/`, `release/evidence/reliability/` | Present — C-01, C-02, C-03, C-05, C-06, C-07, C-08, C-10, D-07, D-08, D-09, D-12 |
| Completed sign-off | `release/SIGNOFF.md` | Pending — release gate is `NOT READY FOR STABLE` (40 closed, 29 implemented but untested, 2 pending hardware; 69 of 71 have some recorded evidence, 97.18%; compatibility fields: 69 evidenced, 2 pending, 0 failed; pending hardware: A-08, C-11) |

`release/build-manifest.json` is written by the `tools/build-release.sh` wrapper; the final ISO was built with `build.sh`, which writes the manifest alongside the ISO.

## Archived builds

Older builds are kept in `E:\LuminaOS\Artifacts\archive\`:

| Build | Artifact | SHA-256 |
|---|---|---|
| 2025-11-20 release | `LuminaOS-1.1-amd64-2025-11-20.iso` (1,298,214,912 bytes) + `.sha256` + `.zip` | `3b74fc2e00ba06ae890ccb610f263b29ef9f68a030048460785b7cb3235dc4a4` |
| `1fe92a0` | `LuminaOS-1.1-amd64-1fe92a0.iso` (2,653,388,800 bytes) + `.sha256` + `.manifest.json` | `c8203781490040d8ab700e3f188ede3569187706d48abb4f47451f038d1d2dd2` |
| `42ed9f86` | `LuminaOS-1.1-amd64-42ed9f86.iso` (2,653,388,800 bytes) + `.sha256` + `.manifest.json` | `42ed9f860e9baf42437d8aecf580f0a374fbbf0e47b69fa76964a9bc49aa8dbb` |
| `ea06af85` | `LuminaOS-1.1-amd64-ea06af85.iso` (2,653,388,800 bytes) + `.sha256` + `.manifest.json` | `ea06af8510fc5fa201bbf51b94c7eee022844f4c17b3b3ec7bc8f4231ef541fb` |

## Release documentation

- `release/README.md`
- `release/RELEASE_NOTES.md`
- `release/RELEASE_CHECKLIST.md`
- `release/QA_MATRIX.md`
- `release/BUILD_AND_ACCEPTANCE.md`
- `release/RELEASE_STATUS.md`
- `release/SIGNOFF_TEMPLATE.md`
- `release/wsl2/README.md`
- `release/wsl2/prepare-wsl2.ps1`
- `release/wsl2/wsl-build.sh`
- `release/wsl2/build-in-wsl.ps1`
- `release/wsl2/vm-acceptance.ps1`

## Verification commands

On Linux (from `E:\LuminaOS\Artifacts` or wherever the ISO is):

```bash
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
python3 tools/validate-guest.py > release/guest-validation.json
```

On Windows, PowerShell can verify the ISO checksum:

```powershell
Get-FileHash .\LuminaOS-1.1-amd64.iso -Algorithm SHA256
```
