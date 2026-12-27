# Build and acceptance guide

This guide describes the cleanest way to build and validate LuminaOS 1.1.

## Recommended Windows/WSL2 route

If you are preparing the build from Windows, use the dedicated workflow in `release/wsl2/README.md`. It imports a build copy of WSL Ubuntu onto the `E:` drive, stages the source inside the WSL ext4 filesystem, builds the ISO, and copies artifacts to `E:\LuminaOS\Artifacts`.

Quick sequence:

```powershell
cd "E:\LuminaOS\Source\LuminaOS-1.1-tree"
.\release\wsl2\prepare-wsl2.ps1
.\release\wsl2\build-in-wsl.ps1 -Source (Get-Location).Path
.\release\wsl2\vm-acceptance.ps1 -Source (Get-Location).Path
```

## Host requirements

- Debian or Ubuntu x86-64, or WSL 2 with a real Linux filesystem.
- `sudo` access.
- At least **8 GiB free** on the build filesystem. About 12 GiB is comfortable.
- Internet access for `debootstrap` and package installation.
- VirtualBox 7.x or QEMU for guest validation.

The Windows host used to prepare this release kit had only about **7 GiB free** on `C:` and no detected `VBoxManage`, so the ISO was built on a Debian 13 VirtualBox guest instead.

## Current release artifact

The final 1.1 ISO is built and validated:

- `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` — 2,653,388,800 bytes, SHA-256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`, manifest gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`, 2069 packages, built 2026-12-25T21:33:18+0500.
- `LuminaOS-1.1-amd64.iso.sha256` and `LuminaOS-1.1-amd64.iso.manifest.json` sit alongside the ISO; `sha256sum -c` passes.
- Older builds are archived in `E:\LuminaOS\Artifacts\archive\` (the 2025-11-20 release and the earlier 1.1 builds `1fe92a0`, `42ed9f86`, `ea06af85`).
- Validated on this ISO: BIOS and UEFI live desktop (`tools/validate-guest.py` 38/38, Calculator opens, 65 apps); offline Calamares installation (37/37 jobs in 14 min 29 s at 2048 MB guest RAM); post-install boot from disk to the greeter at 1024x768 and the desktop; installation media removal; `tools/verify-installed-system.py` reports `ok: true`; UX checks F-02, F-08, F-09, F-10, F-11 and E-02, F-05 pass on the installed system.
- Fixes in this ISO compared with the earlier `42ed9f86` build: `GRUB_GFXMODE` includes 1024x768 with `GRUB_GFXPAYLOAD_LINUX=keep` (installed boot), `lumina-live-cleanup` removes `/home/*/Desktop/Install LuminaOS.desktop`, and the polkit `allow_gui` annotation for `lumina-pkg` makes Store install/remove and Update Centre work on installed systems.
- Release gate: 71 checks — **40 closed** (a recorded passing result exists), **29 implemented but untested** (code/spec exists, runtime test pending), **2 pending hardware** (A-08 physical installation, C-11 battery behavior). 69 of 71 checks have some recorded evidence (97.18%); of those, 40 are closed with a passing result and 29 are implemented but still waiting on a runtime test; 2 need physical hardware. Compatibility fields: 69 evidenced, 2 pending, 0 failed (`NOT READY FOR STABLE`); `evidenced` means some recorded evidence exists — source-level or runtime — not a runtime pass. The 12 runtime performance/reliability/endurance checks (C-01, C-02, C-03, C-05, C-06, C-07, C-08, C-10, D-07, D-08, D-09, D-12) are closed with passing results from runs on the installed system from this ISO (`release/evidence/perf/`, `release/evidence/reliability/`).

## Clean build

```bash
cd /path/to/LuminaOS-1.1-tree
bash tools/run-tests.sh
bash build.sh          # uses sudo internally; keeps your gpg keyring for signing
```

Recommended wrapper:

```bash
chmod +x tools/build-release.sh
./tools/build-release.sh
```

The wrapper checks dependencies and disk space, runs `tools/run-tests.sh`
(syntax checks and all 23 test suites), starts the build, verifies the ISO
checksum, verifies the GPG signature when signing is enabled, and writes
`release/build-manifest.json`.

### Offline package pool (optional)

`build.sh` copies an offline apt pool (`pool/` + `dists/`) into the ISO when
one is available, so the installer can install packages without network
access. It looks in `../orchardos/work/iso/pool` by default; set
`ORCHARDOS_POOL=/path/to/pool` to use another pool directory (its sibling
`dists/` directory is copied alongside it). The build log states whether the
pool was used, and `LuminaOS-1.1-amd64.iso.manifest.json` records the pool's
file list and SHA-256 checksum under `pool`. Without a pool the build still
succeeds and the installer fetches packages online during installation.

### GPG signing (optional)

```bash
LUMINA_GPG_KEY="release@example.org" ./tools/build-release.sh
```

This produces `LuminaOS-1.1-amd64.iso.asc` and fails the build if signing or
verification fails.  In CI, configure `GPG_KEY_ID` and `GPG_PRIVATE_KEY`
repository secrets; the tag build imports the key and publishes the `.asc`.

## Outputs

- `LuminaOS-1.1-amd64.iso`
- `LuminaOS-1.1-amd64.iso.sha256`
- `LuminaOS-1.1-amd64.iso.manifest.json`
- `LuminaOS-1.1-amd64.iso.asc` (when `LUMINA_GPG_KEY` is set)

Verify manually:

```bash
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
gpg --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso   # signed builds
```

## VirtualBox VM

Use the supplied creator:

```bash
cd virtualbox
./create-luminaos-vm.sh ../LuminaOS-1.1-amd64.iso
```

Or on Windows:

```powershell
.\create-luminaos-vm.ps1 -Iso "C:\path\to\LuminaOS-1.1-amd64.iso"
```

Recommended VM profile:

- Debian 64-bit
- 2 CPUs
- 4 GB RAM
- VMSVGA, 128 MB video memory, 3D off
- EFI
- 30 GB dynamic disk
- NAT
- USB tablet
- Host audio enabled

## Guest validation

Inside the live guest:

```bash
python3 tools/validate-guest.py
```

The script is read-only, checks the local API and expected system files, prints JSON, and exits non-zero if any required check fails. It supports `--json` for machine-readable output only. On the final ISO `795b7ae8` it passes 38/38 in both BIOS and UEFI live sessions (`release/evidence/boot/validate-guest-live.json`).

Inside the installed system:

```bash
python3 tools/verify-installed-system.py --root /
```

On the installed system from ISO `795b7ae8` it reports `{"ok": true, "violations": [], "autologin": null, "autologinDropins": []}` (`release/evidence/install/installed-check.json`).

For performance comparison:

```bash
python3 tools/benchmark-performance.py --label balanced --seconds 60
# switch to VM / low-power and sign out/in
python3 tools/benchmark-performance.py --label low-power --seconds 60
```

Record both JSON outputs in the release record. Do not publish a performance percentage unless the benchmark was actually run on the target VM.

## Evidence records

The release gate resolves runtime checks from validated evidence in
`release/evidence/gate-evidence.json` (keyed by the exact requirement string,
with the ISO SHA-256 and a real artifact) and from validated evidence records in
`release/evidence/records/` (format: `release/EVIDENCE_SCHEMA.md` and
`release/evidence/README.md`). The gate currently reads 28 valid gate-evidence
entries; the ISO build record in `release/evidence/records/` is reported stale
on branch `1.1.1` (0 valid records, 1 problem: recorded revision `226bf53` is
the pre-rewrite hash of `591c482`, and the post-ISO fixes changed source after
the ISO was built), so A-01 is evidenced from `gate-evidence.json`. Gate
headline: 71 checks — 40 closed, 29 implemented but untested, 2 pending
hardware (69 of 71 have some recorded evidence, 97.18%; compatibility fields:
69 evidenced, 2 pending, 0 failed; `NOT READY FOR STABLE`). After each validation step, record what was
actually exercised:

```bash
# Build: revision, ISO hash and size are filled in automatically
python3 tools/evidence.py record --id iso-build-2026-12-24   --result "A-01=pass:build.sh completed"   --result "A-02=pass:release/build-manifest.json written"   --artifact LuminaOS-1.1-amd64.iso   --attachment release/evidence/iso-build.log

# Boot / install / guest checks (one record per run)
python3 tools/evidence.py record --id live-boot-bios-2026-12-24   --result "A-04=pass:BIOS boot reached the live desktop"   --result "A-06=pass:desktop, dock, top bar and Control Centre rendered"

python3 tools/evidence.py validate
python3 tools/release-gate.py --json release/evidence/release-gate.json   --markdown release/evidence/release-gate.md
```

Rules that keep the gate honest:

- Record only checks that were actually exercised; use `inconclusive` when a
  run cannot prove the requirement and `fail` when it did not hold.
- `source.gitRevision` is filled from the current `git HEAD`; a record stays
  fresh across later commits that touch only `release/**`, `docs/**`,
  `.github/**`, top-level docs and the evidence tooling. Any change to
  `build.sh`, `src/`, `system/`, `packaging/` or `virtualbox/` makes older
  evidence stale.
- When `--artifact` points at a file that is present, the gate verifies its
  SHA-256 and size; a mismatch rejects the record.
- A `fail` result overrides any `pass`; rejected or stale records are listed
  in the gate output and never count.

## Manual acceptance

Work through `release/RELEASE_CHECKLIST.md` and `release/QA_MATRIX.md`. Any **[GUEST]** item not executed must remain unchecked in the final record.
