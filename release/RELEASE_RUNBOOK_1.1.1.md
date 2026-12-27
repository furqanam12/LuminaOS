# LuminaOS 1.1.1 release runbook

**Scope:** merge branch `1.1.1` into `main`, tag `v1.1.1`, build and GPG-sign the
ISO on a Debian/Ubuntu host (or WSL2), run the validation matrix and the
71-check release gate, refresh the evidence records and manifests, and publish.

**Status of this document:** documentation only. No ISO was rebuilt and nothing
was pushed while writing it. The Windows device `DESKTOP-J2OFNCU` has no WSL
distro and no `../orchardos` package pool, so the build must run on a Linux host
(or in a WSL2 distro prepared with `release/wsl2/prepare-wsl2.ps1`).

**Written:** 27 December 2026 (PKT), thread LUMI-98, branch
`fix/release-runbook` off `1.1.1`.

**Repository:** `https://github.com/furqanam12/LuminaOS.git`
(local default branch `master` = remote default branch `main`; release branch
`1.1.1`).

---

## 0. Current state and preconditions

### 0.1 Refs at the time of writing

| Ref | Commit | Notes |
|---|---|---|
| `origin/main` / local `master` | `3caa2ff` | 1.1 release state; `master` is an ancestor of `1.1.1` |
| `1.1.1` | `ca19a10` | post-ISO fixes + merged fix wave (`fix/build-pool` LUMI-88, `fix/gate-honesty` LUMI-80, `fix/ops-hardening` LUMI-82, `fix/security-docs` LUMI-93) |
| `origin/1.1.1` | `1327c82` | stale remote copy; not yet pushed with the fix wave |
| `fix/claims-crashes`, `fix/final-verify` | ahead of `1.1.1` | still unmerged when this runbook was written; merge them (or confirm with the Captain they are excluded) before releasing |

`1.1.1` is moving while the fix wave finishes. Always re-read
`git rev-parse 1.1.1` and `git branch --no-merged 1.1.1` at the start; do not
assume the SHAs above are final.

### 0.2 What is in `1.1.1` and what is not

- `1.1.1` contains the post-ISO fixes LUMI-60..72 plus the fix wave LUMI-80..99
  merged through `fix/*` branches. `master`/`main` does **not** contain them.
- The shipped ISO `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` is still the
  1.1 build: 2,653,388,800 bytes, SHA-256
  `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`,
  manifest gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`, 2069
  packages, built 2026-12-25T21:33:18+0500. None of the 1.1.1 fixes are in it.
- The old ISO build record `release/evidence/records/iso-build-2026-12-25.json`
  is **stale** on `1.1.1` (source changed after `226bf53`). That is expected
  until the new ISO is built and a new record is written.

### 0.3 Baseline gate and tests on `1.1.1`

Run on a checkout of `1.1.1` (on Windows Git Bash use `python`; on Linux use
`python3`):

```bash
bash tools/run-tests.sh
python3 tools/evidence.py validate
python3 tools/release-gate.py
```

Expected baseline (at `aa399f1`; counts grow as fix branches merge):

```text
==> All local tests passed
==> Total: 1002 checks passed across 31 suites
```

```text
OK   release/evidence/records/iso-build-2026-12-25.json  id=iso-build-2026-12-25  rev=226bf531f3c5  freshness=stale  artifact=verified  results=1
FAIL release/evidence/records/iso-build-2026-12-25.json  stale: built from 226bf531f3c5, current HEAD is <sha>
Evidence validation: 1 record(s), 1 problem(s)
```

```text
Release gate: 71 checks — 69 evidenced, 2 pending, 0 failed
Readiness: 40 closed, 29 implemented but untested, 2 pending hardware
Evidenced: 69 of 71 checks have some recorded evidence (97.18%)
Runtime verification pending: 31 check(s)
Gate evidence: 28 valid entries, 0 problem(s) (release/evidence/gate-evidence.json)
Evidence records: 0 valid, 1 problem(s)
  evidence problem: release/evidence/records/iso-build-2026-12-25.json — stale: built from 226bf531f3c5, current HEAD is <sha>
Verdict: NOT READY FOR STABLE (see pending/failed checks)
```

The 2 pending checks are A-08 (physical installation) and C-11 (battery
behavior); both require real hardware. The 29 implemented-but-untested checks
are listed in `release/VERIFICATION-1.1.1.md` (once merged) and in the gate
output. `--strict` exits 1 while any check is pending; without `--strict` the
gate exits 0 and prints the honest verdict.

### 0.4 Machine roles and requirements

| Role | Requirements |
|---|---|
| Git/merge/tag host | Any machine with the repo, push rights to `origin`, and a GPG key if signing the tag (`git tag -s`). The Windows device works for this. |
| Linux build host | Debian 13 (trixie) recommended, or Ubuntu 24.04 x86_64; 4+ vCPU, 4+ GB RAM, **8 GiB free minimum (12 GiB comfortable)**, `sudo`, internet access to `deb.debian.org`, ~2 h for a clean build. |
| WSL2 alternative | Existing Ubuntu/Debian WSL distro, ≥20 GB free on `E:`, `release/wsl2/prepare-wsl2.ps1` (imports `LuminaBuild` on `E:` without unregistering the source distro). |
| VM validation host | VirtualBox 7.x or QEMU; 4 GB RAM / 2 vCPU / 30 GB disk per VM; BIOS and UEFI VMs. |
| Signing key | GPG secret key in the build user's keyring (`LUMINA_GPG_KEY` = key id, fingerprint or email). For CI: repository secrets `GPG_KEY_ID` and `GPG_PRIVATE_KEY`. |

Tools used below: `git`, `gpg`, `sha256sum`, `python3` (Linux) / `python`
(Windows Git Bash), `gh` (optional, for GitHub Release), `VBoxManage`
(VirtualBox), `tmux`/`screen` (recommended on the build host).

### 0.5 Pre-flight checklist

- [ ] All fix branches merged into `1.1.1`:
      `git branch --no-merged 1.1.1` prints nothing (or only branches the
      Captain explicitly excluded).
- [ ] `git status --short` is clean on the release checkout.
- [ ] `bash tools/run-tests.sh` passes; record the printed total.
- [ ] `python3 tools/release-gate.py` matches the baseline in §0.3 (or the
      updated numbers if more fixes merged).
- [ ] GPG signing key available (`gpg --list-secret-keys --keyid-format LONG`)
      and public key exported (`luminaos-release-key.asc`).
- [ ] Linux build host has ≥8 GiB free (`df -h`), `sudo`, and the build tools
      (§3.1).
- [ ] Decision made: **local build is canonical** or **CI tag build is
      canonical** (see §8). Do not mix the two; pushing the tag triggers CI's
      `build-iso` job, which builds and attaches its own ISO to the GitHub
      Release.

---

## 1. (a) Merge `1.1.1` into `main`

### 1.1 Merge any remaining fix branches into `1.1.1` first

```bash
git fetch origin --tags
git switch 1.1.1
git pull --ff-only origin 1.1.1 2>/dev/null || true   # remote may be stale; local 1.1.1 is ahead
git branch --no-merged 1.1.1
```

If branches are listed (at the time of writing: `fix/claims-crashes`,
`fix/final-verify`), merge each one and re-run the tests:

```bash
git merge --no-ff fix/<name> -m "Merge fix/<name> into 1.1.1"
bash tools/run-tests.sh
```

Expected: `Merge made by the 'ort' strategy.`; tests end with
`==> All local tests passed` and `==> Total: <N> checks passed across 31 suites`.
If a merge conflicts, resolve it, `git add` the resolved files, commit, and
re-run the tests. Do not force-push `1.1.1`.

### 1.2 Confirm `main` is an ancestor of `1.1.1`

```bash
git fetch origin --tags
git rev-parse origin/main 1.1.1
git merge-base --is-ancestor origin/main 1.1.1 && echo "fast-forward possible"
```

Expected at the time of writing:

```text
3caa2ff5aa750cd9b3f63ce9498bbf69811d48b8
<1.1.1 sha>
fast-forward possible
```

If `origin/main` is **not** an ancestor (someone pushed to `main` after the
fix wave started), merge `origin/main` into `1.1.1` first, resolve conflicts,
and re-run the tests:

```bash
git switch 1.1.1
git merge origin/main -m "Merge origin/main into 1.1.1"
```

Historical conflict to expect if both branches changed release assertions:
`tools/test-release.py` (the 1.1.1 branch once asserted `57 evidenced, 14
pending, 0 failed` while `main` asserts `69 evidenced, 2 pending, 0 failed`).
Resolve by keeping the assertions that match the current
`release/RELEASE_STATUS.md` and the gate output on the merged tree, then run
`bash tools/run-tests.sh`.

### 1.3 Merge `1.1.1` into `main`

On a fresh clone (remote default branch is `main`):

```bash
git clone https://github.com/furqanam12/LuminaOS.git luminaos-release
cd luminaos-release
git fetch origin --tags
git switch main
git merge --ff-only origin/main
git merge --no-ff 1.1.1 -m "Merge branch '1.1.1' into main for the 1.1.1 release"
```

In the canonical tree where the local branch is named `master` (same commit as
`origin/main`):

```bash
git switch master
git merge --ff-only origin/main        # only if master is behind origin/main
git merge --no-ff 1.1.1 -m "Merge branch '1.1.1' into main for the 1.1.1 release"
```

`--no-ff` records an explicit release merge commit (recommended). `--ff-only`
is the linear alternative; it fast-forwards `main` to `1.1.1`'s tip.

Expected output (`--no-ff`):

```text
Merge made by the 'ort' strategy.
 <files changed...>
```

or (`--ff-only`):

```text
Updating 3caa2ff..<1.1.1 sha>
Fast-forward
 <files changed...>
```

### 1.4 Verify the merge

```bash
git log --oneline -5
git diff --stat origin/main..HEAD
bash tools/run-tests.sh
python3 tools/release-gate.py
```

Expected:

- `git log` shows the merge commit on top of `1.1.1`'s tip.
- `git diff --stat origin/main..HEAD` lists the 1.1.1 changes (source, docs,
  evidence, tests).
- Tests: `==> All local tests passed` and `==> Total: <N> checks passed across
  31 suites` (1002 at the final `1.1.1` tip `85ebdab`; 653 at `226bf53`; use
  the actual printed total).
- Gate: `71 checks — 69 evidenced, 2 pending, 0 failed`, `Readiness: 40 closed,
  29 implemented but untested, 2 pending hardware`, `28 valid entries, 0
  problem(s)`, `Evidence records: 0 valid, 1 problem(s)` (the stale
  `iso-build-2026-12-25.json`; expected until the new build), verdict
  `NOT READY FOR STABLE`. On the merged tree `tools/evidence.py` finds
  `E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso` automatically (it checks both
  `E:/LuminaOS/Artifacts` and the legacy `E:/LuminaOS-Artifacts`).

### 1.5 Push `main`

```bash
git push origin main
# if the local branch is named master:
# git push origin master:main
```

Expected:

```text
To https://github.com/furqanam12/LuminaOS.git
   <old>..<new>  main -> main
```

Do not force-push `main` (the history was rewritten once on 26 Dec; do not
repeat that). If the push is rejected, fetch and merge `origin/main` into
`1.1.1` (or the release branch), re-run tests, and push again.

---

## 2. (b) Tag `v1.1.1`

### 2.1 Create the tag on the merge commit

```bash
git switch main            # or master
git rev-parse HEAD         # <MAIN_SHA>
git tag -s v1.1.1 -m "LuminaOS 1.1.1" <MAIN_SHA>
```

`-s` creates a GPG-signed annotated tag (prompts for the key passphrase if
protected). If the git host has no signing key, use an annotated tag instead:
`git tag -a v1.1.1 -m "LuminaOS 1.1.1" <MAIN_SHA>`.

Verify:

```bash
git cat-file -t v1.1.1                 # -> tag
git tag -v v1.1.1                      # -> gpg: Good signature from "..."
git rev-parse v1.1.1^{commit} main     # both lines must print the same SHA
```

### 2.2 Tag naming and ISO version

- The tag **must** start with `v` (`v1.1.1`): CI triggers `build-iso` only for
  `refs/tags/v*`.
- The ISO filename stays `LuminaOS-1.1-amd64.iso` because `build.sh` has
  `VERSION="1.1"` and `tools/test-release.py` asserts that value and the
  `LuminaOS-1.1-amd64.iso` references in the VirtualBox scripts. `1.1.1` is a
  patch release tag on the 1.1 product line. Changing `VERSION` is LUMI-88's
  scope (`build.sh`) and would require updating the VirtualBox scripts and
  `tools/test-release.py`.

### 2.3 When to push the tag

Pushing the tag triggers `.github/workflows/ci.yml`: the `test` job runs
`bash tools/run-tests.sh`, then `build-iso` builds on `ubuntu-latest` and
attaches the ISO, `.asc` and `*.sha256` to the GitHub Release (see §8 for
gaps). Choose one path and stick to it:

- **Local build canonical (recommended for control):** keep the tag local
  while you build, sign and validate on the Linux host (§3–§6). Push the tag
  at publish time (§7). Note that CI will still rebuild on tag push and attach
  its own ISO to the GitHub Release unless LUMI-86 changes `ci.yml`; either
  let CI's build be the published artifact and validate that exact artifact,
  or have `ci.yml` stop auto-attaching and publish the locally validated
  artifacts manually.
- **CI tag build canonical:** push the tag now, wait for `build-iso`, download
  the CI artifact, and run the validation matrix on that exact ISO. Record
  evidence with `--git-rev <TAG_COMMIT>` (the tag commit is the build
  revision). See §8 for the CI gaps that must be closed first (signing
  enforcement, permissions, timeout, manifest attachment).

```bash
git push origin v1.1.1
```

Expected:

```text
To https://github.com/furqanam12/LuminaOS.git
 * [new tag]         v1.1.1 -> v1.1.1
```

---

## 3. (c) Build the ISO on a Debian/Ubuntu host (or WSL2)

### 3.1 Prepare the Linux build host

Debian 13 (trixie) is the reference host (it matches the chroot target and the
previous build host). Ubuntu 24.04 also works if its `debootstrap` has the
`trixie` script (`ls /usr/share/debootstrap/scripts/trixie`); if that file is
missing, use a Debian 13 host or install a newer `debootstrap`.

```bash
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  debootstrap squashfs-tools xorriso grub-pc-bin grub-efi-amd64-bin \
  grub-common mtools dosfstools debian-archive-keyring librsvg2-bin \
  imagemagick dpkg-dev rsync python3 python3-pil fonts-inter nodejs \
  git gnupg ca-certificates tmux
df -h .          # at least 8 GiB free; 12+ GiB comfortable
nproc; free -h
```

`tools/build-release.sh` checks for `sudo python3 node debootstrap mksquashfs
xorriso grub-mkrescue grub-mkfont rsvg-convert convert` and refuses to start if
any is missing. `build.sh` also installs missing host tools itself, but
pre-installing keeps the build deterministic.

### 3.2 Get the source at the tag

```bash
git clone https://github.com/furqanam12/LuminaOS.git luminaos-1.1.1
cd luminaos-1.1.1
git fetch --tags
git checkout v1.1.1
git rev-parse HEAD                 # must equal git rev-parse v1.1.1^{commit}
git status --short                 # must be empty
```

Keep the `.git` directory: `build.sh` records `git rev-parse HEAD` in
`/usr/share/lumina/build-info.json` and `tools/build-manifest.py` records it in
the ISO manifest. A source tarball without `.git` produces
`"gitRevision": "unknown"` and breaks traceability.

### 3.3 Run the source tests

```bash
bash tools/run-tests.sh
```

Expected: `==> All local tests passed` and `==> Total: <N> checks passed across
31 suites` (1002 at the final `1.1.1` tip `85ebdab`; 653 at `226bf53` — record
the actual number for the sign-off). On Windows two tests skip for host reasons
(`test_client_hands_request_to_zygote_socket`,
`test_systemd_analyze_verify`); on Debian 13 they should run or skip only if
`systemd-analyze` is unavailable.

### 3.4 Build and sign with the wrapper

Run in `tmux`/`screen` so an SSH disconnect does not kill the build. The
wrapper runs the tests again, builds, verifies the checksum and signature, and
writes `release/build-manifest.json`.

```bash
chmod +x tools/build-release.sh
LUMINA_GPG_KEY="<KEY_ID>" ./tools/build-release.sh 2>&1 | tee build-1.1.1.log
```

`<KEY_ID>` is the signing key id, fingerprint or email in the invoking user's
GPG keyring (see §4). If you are not signing yet, omit `LUMINA_GPG_KEY` and
sign afterwards with `tools/sign-iso.sh` (§4.2); the release build should be
signed.

Expected output sequence:

```text
==> LuminaOS release build wrapper
Source: /path/to/luminaos-1.1.1
Version: 1.1
==> Running local validation suites
...
==> All local tests passed
==> Total: <N> checks passed across 31 suites
==> Building ISO
==> Host tools
==> Generating artwork (icons, window theme, boot branding)
==> Bootstrapping Debian 13 (trixie)          # first build only; reused if work/chroot exists
==> Base system + Lumina runtime packages
==> Removing leftovers from older desktop builds (if the chroot was re-used)
==> Installing Lumina shell, apps and system config
customize: done
==> ISO tree
==> Offline package pool: not found at .../orchardos/work/iso/pool (set ORCHARDOS_POOL to use one).
    The installer will fetch packages online during installation.
==> squashfs (xz)
==> Hybrid BIOS + UEFI ISO
Release manifest written: .../LuminaOS-1.1-amd64.iso.manifest.json
==> Signing ISO (GPG)
Signed: .../LuminaOS-1.1-amd64.iso.asc
-rw-r--r-- ... LuminaOS-1.1-amd64.iso
Done: .../LuminaOS-1.1-amd64.iso
==> Verifying checksum
LuminaOS-1.1-amd64.iso: OK
==> Verifying GPG signature
gpg: Signature made ...
gpg: Good signature from "<key identity>" ...
Wrote .../release/build-manifest.json
==> Build complete
ISO: .../LuminaOS-1.1-amd64.iso
Checksum file: .../LuminaOS-1.1-amd64.iso.sha256
Manifest: .../release/build-manifest.json
Next: boot the ISO and run release/RELEASE_CHECKLIST.md.
```

Notes:

- **Time:** a clean build is ~2 h on 4 vCPUs (debootstrap + ~2000 packages +
  `mksquashfs -comp xz` + `grub-mkrescue`; the recorded 1.1 build spent ~1 h 59
  min in `mksquashfs`, ~37 s in `grub-mkrescue`). A reused `work/chroot` skips
  debootstrap/package installation, but the xz squashfs still dominates.
- **Offline package pool (optional):** `build.sh` copies `pool/` + `dists/`
  from `ORCHARDOS_POOL` (default `../orchardos/work/iso/pool`) when present.
  On a fresh Linux host the pool is absent; the build still succeeds, the log
  says `Offline package pool: not found ...`, and the manifest records
  `"pool": {"used": false}`. The installer still installs offline from the
  squashfs (as validated on `795b7ae8`); the pool only lets Calamares install
  extra packages from the ISO medium. If you have a pool, set
  `ORCHARDOS_POOL=/path/to/pool` (its sibling `dists/` is copied alongside).
- **Optional Ollama:** leave `INSTALL_OLLAMA` unset (off by default).
- **Direct build alternative:** `LUMINA_GPG_KEY="<KEY_ID>" bash build.sh` skips
  the wrapper's dependency/disk checks, test re-run, checksum/signature
  verification and `release/build-manifest.json`. If you use it, run the
  verification commands in §3.5 manually. The wrapper is recommended.

### 3.5 Verify the build artifacts

```bash
ls -lh LuminaOS-1.1-amd64.iso LuminaOS-1.1-amd64.iso.sha256 \
       LuminaOS-1.1-amd64.iso.manifest.json LuminaOS-1.1-amd64.iso.asc \
       release/build-manifest.json

sha256sum -c LuminaOS-1.1-amd64.iso.sha256
# expected: LuminaOS-1.1-amd64.iso: OK

gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
# expected: gpg: Signature made ...
#           gpg: using RSA key <fingerprint>
#           gpg: Good signature from "<uid>"
#           Primary key fingerprint: <fingerprint>

bash tools/verify-release.sh LuminaOS-1.1-amd64.iso
# expected:
# ==> SHA-256
# LuminaOS-1.1-amd64.iso: OK
# ==> Manifest
# manifest OK: version 1.1 (Aurora), <N> packages, git <TAG_COMMIT>
# ==> Signature
# gpg: ... Good signature ...
# signature OK
# Release verification finished.
```

Check the manifest and the in-image build info:

```bash
python3 - <<'PY'
import json, subprocess
m = json.load(open("LuminaOS-1.1-amd64.iso.manifest.json"))
tag = subprocess.check_output(["git", "rev-parse", "v1.1.1^{commit}"], text=True).strip()
print("format:", m.get("format"))
print("versionName:", m.get("versionName"), "codename:", m.get("codename"))
print("gitRevision:", m.get("gitRevision"), "matches tag:", m.get("gitRevision") == tag)
print("iso:", m.get("iso"))
print("packages:", (m.get("sbom") or {}).get("packageCount"))
print("pool:", (m.get("pool") or {}).get("used"))
PY
```

Expected: `format: lumina-release-manifest`, `versionName: 1.1`,
`codename: Aurora`, `gitRevision` equals the tag commit, `iso.size` matches
`ls -l` (~2.65 GB), `iso.sha256` matches `sha256sum`, `packages` ~2069,
`pool.used` false (or true with `fileCount`/`sha256` if a pool was used).

```bash
unsquashfs -cat work/iso/live/filesystem.squashfs usr/share/lumina/build-info.json
# expected: {"format":"lumina-build-info","version":"1.1","codename":"Aurora",
#            "built":"<UTC>","gitRevision":"<TAG_COMMIT>","sbom":"/usr/share/lumina/sbom.json"}
```

`file LuminaOS-1.1-amd64.iso` should report an ISO 9660 filesystem with a DOS/MBR
boot sector and volume id `LUMINAOS`; the size should be plausible (not
truncated, ~2.65 GB).

### 3.6 WSL2 alternative (if no Linux host is available)

This machine has no WSL distro, so `prepare-wsl2.ps1` will stop with
`No source distro found. Run: wsl --install -d Ubuntu-24.04 ; reboot ; rerun
this script.` On a Windows machine with an existing Ubuntu/Debian distro:

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force
cd "E:\LuminaOS\Source\LuminaOS-1.1-tree"
.\release\wsl2\prepare-wsl2.ps1
.\release\wsl2\build-in-wsl.ps1 -Source (Get-Location).Path -Artifacts "E:\LuminaOS\Artifacts"
```

What the scripts do:

- `prepare-wsl2.ps1` checks ≥20 GB free on `E:`, exports an existing
  Ubuntu/Debian distro to `E:\LuminaOS-WSL\exports\`, imports it as
  `LuminaBuild` on `E:\LuminaOS-WSL\LuminaBuild` (version 2), and warns before
  `wsl --shutdown`. It does **not** unregister or delete the source distro.
- `build-in-wsl.ps1` converts the source and artifact paths to `/mnt/...`,
  runs `wsl-build.sh` inside `LuminaBuild`. `wsl-build.sh` installs the build
  dependencies, copies the source into
  `~/LuminaOS/builds/LuminaOS-performance-<UTC stamp>` on the WSL ext4
  filesystem, runs `bash tools/run-tests.sh`, runs `./tools/build-release.sh`,
  copies the ISO, `.sha256`, `.asc` (if present) and `release/build-manifest.json`
  to the artifacts directory, and writes `wsl-build-status.txt` with
  `build_time_utc`, `source`, `stage`, `iso`, `iso_sha256`,
  `guest_validation=pending`.

Expected outputs in `E:\LuminaOS\Artifacts\`:

```text
LuminaOS-1.1-amd64.iso
LuminaOS-1.1-amd64.iso.sha256
LuminaOS-1.1-amd64.iso.asc            # only if signing was enabled inside WSL
build-manifest.json
wsl-build-status.txt
```

**WSL2 gaps to know:**

- `wsl-build.sh` does **not** forward `LUMINA_GPG_KEY` and does not import a
  GPG key into the WSL distro, so `./tools/build-release.sh` builds **unsigned**
  by default. To sign in WSL2, import the key inside `LuminaBuild` and run the
  wrapper there with the variable set, e.g.:

  ```powershell
  wsl -d LuminaBuild -- bash -lc 'gpg --batch --import /mnt/e/path/to/release-secret-key.asc && cd ~/LuminaOS/builds/<stage> && LUMINA_GPG_KEY="<KEY_ID>" ./tools/build-release.sh'
  ```

  (or copy the unsigned ISO out and sign it on the Windows host with
  `gpg --detach-sign --armor`).
- `wsl-build.sh` copies `release/build-manifest.json` but **not**
  `LuminaOS-1.1-amd64.iso.manifest.json` (the SBOM/release manifest). Copy it
  manually from the stage directory (`~/LuminaOS/builds/<stage>/`) to
  `E:\LuminaOS\Artifacts\`.
- `vm-acceptance.ps1`'s default `-Source` is an old path
  (`C:\Users\...\Downloads\New folder\LuminaOS-performance`); pass
  `-Source (Get-Location).Path` explicitly. Its default `-Iso` is
  `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso`.
- The WSL2 build runs inside the ext4 VHDX; make sure the VHDX has ≥8 GiB free
  (the source staging copy plus chroot plus ISO plus squashfs).

### 3.7 CI tag build alternative

If you push the tag and let CI build (§2.3, §8), the workflow's `build-iso` job
runs on `ubuntu-latest` with `GPG_KEY_ID`/`GPG_PRIVATE_KEY` secrets and
uploads the artifact `LuminaOS-v1.1.1` containing the ISO, `.asc`,
`.manifest.json` and `*.sha256`. Download it with:

```bash
gh run list --workflow ci.yml --limit 5
gh run watch <run-id>
gh run download <run-id> -n LuminaOS-v1.1.1 -D ci-artifact/
```

Then run the verification commands in §3.5 on `ci-artifact/LuminaOS-1.1-amd64.iso`
and use that ISO's SHA-256 everywhere below. Read §8 first: CI currently has
gaps for a signed tag build (optional signing, missing `contents: write`,
90-minute timeout, manifest not attached to the release, etc.).

---

## 4. (d) Sign the ISO with GPG (`LUMINA_GPG_KEY` / `GPG_KEY_ID` secrets)

### 4.1 Prepare the key

```bash
gpg --list-secret-keys --keyid-format LONG
# expected: sec   rsa4096/<KEY_ID> ...
#           uid           [ultimate] <name> <email>
gpg --armor --export <KEY_ID> > luminaos-release-key.asc
gpg --fingerprint <KEY_ID>
```

Publish `luminaos-release-key.asc` and the fingerprint with the release (attach
the public key to the GitHub Release and include the fingerprint in the release
notes). Never commit or upload the private key.

### 4.2 Sign locally

Automatic (recommended): set `LUMINA_GPG_KEY` when running the wrapper or
`build.sh` (§3.4). `build.sh` calls `tools/sign-iso.sh`, which runs:

```bash
gpg --batch --yes --local-user "$KEY" --detach-sign --armor --output "$ISO.asc" "$ISO"
gpg --batch --verify "$SIG" "$ISO"
```

Standalone (for an already-built ISO):

```bash
LUMINA_GPG_KEY="<KEY_ID>" bash tools/sign-iso.sh LuminaOS-1.1-amd64.iso
# expected: Signed: LuminaOS-1.1-amd64.iso.asc
```

Verify:

```bash
head -1 LuminaOS-1.1-amd64.iso.asc
# expected: -----BEGIN PGP SIGNATURE-----
gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
# expected: gpg: Signature made ...
#           gpg: Good signature from "<uid>"
#           Primary key fingerprint: <fingerprint>
echo $?    # 0
```

**Passphrase-protected keys:** `tools/sign-iso.sh` uses `gpg --batch` without
`--pinentry-mode loopback`/`--passphrase`, so a protected key fails in batch
mode unless the passphrase is already cached in `gpg-agent`. For automation
and CI, use a passphrase-less signing subkey (recommended), or sign
interactively:

```bash
gpg --local-user "<KEY_ID>" --detach-sign --armor \
    --output LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
```

(Adding loopback passphrase support to `tools/sign-iso.sh` is a tooling change
outside this runbook's scope; report it if needed.)

### 4.3 CI secrets for the tag build

In GitHub: **Settings → Secrets and variables → Actions → New repository
secret** (or `gh secret set`):

| Secret | Value |
|---|---|
| `GPG_KEY_ID` | Key id, fingerprint or email of the signing key (e.g. `<KEY_ID>` or the 40-hex fingerprint). Passed to `build.sh` as `LUMINA_GPG_KEY`. |
| `GPG_PRIVATE_KEY` | ASCII-armored private key block: `gpg --armor --export-secret-keys <KEY_ID>` (includes `-----BEGIN PGP PRIVATE KEY BLOCK-----` ... `-----END PGP PRIVATE KEY BLOCK-----`). |

```bash
gh secret set GPG_KEY_ID --body "<KEY_ID>"
gpg --armor --export-secret-keys <KEY_ID> | gh secret set GPG_PRIVATE_KEY
gh secret list
# expected: GPG_KEY_ID  Updated ... / GPG_PRIVATE_KEY  Updated ...
```

Expected CI behavior when both secrets are set: the `Import signing key
(optional)` step runs `printf '%s' "$GPG_PRIVATE_KEY" | gpg --batch --import`
and prints `gpg: key <ID>: public key imported` / `secret key imported`; the
`Build` step runs `bash build.sh` with `LUMINA_GPG_KEY=${{ env.GPG_KEY_ID }}`,
which signs and verifies via `tools/sign-iso.sh`; `Checksum and release
verification` runs `tools/verify-release.sh` and prints `signature OK`; the
artifact and GitHub Release include `LuminaOS-1.1-amd64.iso.asc`.

If `GPG_KEY_ID` is set but `GPG_PRIVATE_KEY` is empty, the import step fails
explicitly (`GPG_KEY_ID is set but GPG_PRIVATE_KEY is empty`). If both are
unset, CI builds **unsigned** and still succeeds — see §8 gap CI-2.

---

## 5. (e) Run the validation matrix and the release gate

### 5.1 Source-level checks

```bash
bash tools/run-tests.sh
```

Expected: `==> All local tests passed` and `==> Total: <N> checks passed across
31 suites` (1002 at the final `1.1.1` tip `85ebdab`; 653 at `226bf53` — record
the actual total). Also re-run the full suite inside the installed 1.1.1 system
if possible (the
last Debian 13 guest run was 389 checks before the final fix rounds; this is a
known pending item in `KNOWN-ISSUES.md`).

### 5.2 Artifact checks

```bash
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
bash tools/verify-release.sh LuminaOS-1.1-amd64.iso
```

Expected: `LuminaOS-1.1-amd64.iso: OK`; `gpg: Good signature`; `manifest OK:
version 1.1 (Aurora), <N> packages, git <TAG_COMMIT>`; `signature OK`; `Release
verification finished.`

### 5.3 VM setup

Recommended VM profile (from `release/BUILD_AND_ACCEPTANCE.md`): Debian 64-bit,
2 vCPU, 4096 MB RAM (2048 MB for the offline install run as recorded), VMSVGA
with 128 MB video, 3D off, 30 GB dynamic disk, NAT, USB tablet, audio on. The
supplied creators default to EFI; create a second VM with BIOS firmware for
the BIOS boot check.

Linux host:

```bash
cd virtualbox
NAME=LuminaOS-1.1.1-UEFI ./create-luminaos-vm.sh ../LuminaOS-1.1-amd64.iso
# BIOS VM: create, then before first boot:
# VBoxManage modifyvm "LuminaOS-1.1.1-BIOS" --firmware bios
```

Windows host:

```powershell
.\virtualbox\create-luminaos-vm.ps1 -Iso "E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso" `
  -Name "LuminaOS-1.1.1-UEFI" -MemoryMB 4096 -Cpus 2 -DiskGB 30
# or the wrapper (pass -Source explicitly; its default is an old path):
.\release\wsl2\vm-acceptance.ps1 -Iso "E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso" `
  -VMName "LuminaOS-1.1.1-UEFI" -Source (Get-Location).Path
```

Useful `VBoxManage` commands:

```bash
VBoxManage list vms
VBoxManage startvm "LuminaOS-1.1.1-UEFI" --type gui
VBoxManage modifyvm "LuminaOS-1.1.1-UEFI" --nic1 none      # offline install / network-off test
VBoxManage modifyvm "LuminaOS-1.1.1-UEFI" --nic1 nat       # restore network
VBoxManage storageattach "LuminaOS-1.1.1-UEFI" --storagectl SATA --port 1 --device 0 \
  --type dvddrive --medium emptydrive                      # detach ISO for post-install boot
VBoxManage controlvm "LuminaOS-1.1.1-UEFI" savestate       # suspend for D-08
```

Save new evidence under a per-ISO directory (recommended:
`release/evidence/1.1.1/<area>/` or `release/evidence/ux/<new-short-sha>/`) so
old `795b7ae8` evidence is not overwritten; update the artifact paths in
`release/evidence/gate-evidence.json` accordingly.

### 5.4 Validation matrix

Run each item on the **new** ISO and record only what was actually exercised.
The gate-evidence key column is the exact JSON key in
`release/evidence/gate-evidence.json`.

| Check | What to run | Expected result | Evidence to save | Gate-evidence key |
|---|---|---|---|---|
| A-01 Clean build | `LUMINA_GPG_KEY=... ./tools/build-release.sh` (§3.4) | Build completes; ISO + `.sha256` + `.manifest.json` + `.asc`; `sha256sum -c` OK | `release/evidence/iso-build.log`, `iso-squash.log` | `Clean build succeeds` |
| A-02 Build manifest | Inspect `LuminaOS-1.1-amd64.iso.manifest.json` and `release/build-manifest.json` | `gitRevision` = tag commit; SBOM package count; `iso.sha256` matches; wrapper manifest written | manifest files + log | `Build manifest recorded` (source check; runtime record optional) |
| A-03 Signed artifacts | `gpg --batch --verify ...asc ...iso`; `tools/verify-release.sh` | `Good signature`; `signature OK` | `.asc`, verification log | `Release artifacts authenticated` (source check; runtime record optional) |
| A-04 BIOS boot | BIOS VM, GRUB → Start LuminaOS | Live desktop reached; screenshot/log | `boot/bios-desktop.png`, `bios-run.log` | `BIOS boot verified` |
| A-05 UEFI boot | EFI VM, GRUB → Start LuminaOS | Live desktop reached; screenshot/log | `boot/uefi-desktop.png`, `uefi-run.log` | `UEFI boot verified` |
| A-06 Live desktop | In live guest: `python3 tools/validate-guest.py` | JSON `{"ok": true, "summary": "38/38 checks passed", ...}`, exit 0 | `validate-guest-live.json` | `Live desktop functional` |
| A-07 Install | Calamares install to disk (erase disk, user `furqan`, no autologin) | 37/37 jobs complete (~14–15 min at 2048 MB) | install log, `12-install-finished.png` | `Installation to disposable disk verified` |
| A-08 Physical install | Real hardware install | **Pending hardware** — cannot be done in a VM; leave pending and disclose | — | (no entry; stays pending) |
| A-09 Offline install | `VBoxManage modifyvm <vm> --nic1 none` before install | Install completes with no network | `02-offline-proof.log` | `Offline installation verified` |
| A-10 Post-install boot | Detach ISO, boot from disk | Greeter at 1024x768 → desktop | `13-installed-greeter.png`, `14-installed-desktop.png` | `Post-installation boot verified` |
| A-11 Installed check | In installed guest: `python3 tools/verify-installed-system.py --root / --json` | `{"ok": true, "violations": [], "autologin": null, "autologinDropins": []}` | `installed-check.json` | `Live-session defaults absent from installed system` (source check; entry ignored by gate) |
| A-12 Account | Check installed user (`id`, `/etc/passwd`, no `lumina` user) | Personal account created; no live user | `installed-system-facts.log` | `Correct personal account created` (source check; entry ignored by gate) |
| A-13 Media removal | Boot from disk with ISO detached | Boots without ISO | `media-removal.log` | `Installation media removal verified` |
| A-14 Docs | `KNOWN-ISSUES.md` present | Source check passes | — | — |
| C-01 1.0 baseline | Historical 1.0 measurement notes | Carried forward; see §6.5 for the old-ISO hash handling | `perf/baseline-1.0-notes.md` | `1.0 baseline recorded` |
| C-02 Balanced | Installed VM: `python3 tools/luminabench.py --profile 1.1-balanced --json release/evidence/perf/luminabench-balanced.json --markdown release/evidence/perf/luminabench-balanced.md` | JSON + Markdown report written; profile `1.1-balanced` | benchmark JSON/MD | `1.1 Balanced benchmark recorded` |
| C-03 Low-power | Settings → System → Performance → VM / low-power, sign out/in; `python3 tools/luminabench.py --profile 1.1-low-power --json ... --markdown ...` | JSON + Markdown report written; profile `1.1-low-power` | benchmark JSON/MD | `1.1 Low-power benchmark recorded` |
| C-05 Idle CPU | `luminabench.py` output (`idle_cpu` / `idle_mem_balanced.json`) | Idle CPU documented | `perf/idle_mem_balanced.json` | `Idle CPU documented` |
| C-06 Memory | `luminabench.py` output | Memory documented | `perf/idle_mem_balanced.json` | `Memory documented` |
| C-07 Launch times | `luminabench.py` output | Launch timings recorded | `perf/launch.json` | `Application launch times measured` |
| C-08 Frame consistency | `luminabench.py` output | Frame summary recorded | `perf/frame-summary.md` | `Frame consistency measured` |
| C-10 Long-duration memory | `python3 tools/endurance.py --duration 7200 --interval 30 --json release/evidence/reliability/endurance-2h.json` | 2 h run; summary JSON/MD; note any quiet-period growth honestly | `reliability/endurance-2h.json`, `endurance-summary.md` | `Long-duration memory behavior evaluated` |
| C-11 Battery | Physical laptop battery test | **Pending hardware** — leave pending and disclose | — | (no entry; stays pending) |
| D-07 Low memory | Boot VM with low RAM (e.g. 1024–2048 MB), exercise desktop/apps | No crash/OOM; log/screenshot | `reliability/lowmem.json` | `Low memory tested` |
| D-08 Sleep/resume | `VBoxManage controlvm <vm> savestate`, then start; or suspend/resume | Resumes to usable desktop | `reliability/sleep-resume.json` | `Sleep and resume tested` |
| D-09 Network disconnect | `VBoxManage modifyvm <vm> --nic1 none`, exercise apps, restore `nat` | No hang/crash; reconnects | `reliability/net-disconnect.json` | `Network disconnection tested` |
| D-12 Extended endurance | 2 h minimum; 8 h / 24 h / 72 h milestones if available | Endurance JSON with verdict; short runs are `inconclusive` | `reliability/endurance-2h.json` | `Extended endurance test passed` |
| E-02 Upgrade | Installed VM: `python3 tools/ux-evidence.py --out ~/ux-evidence --checks all --password <pw>` (or manual Update Centre check) | Update Centre check/install/upgrade succeeds; history recorded | `ux/<short-sha>/ux-evidence.json` | `Upgrade workflow tested` |
| E-06 Archive | `ls -l E:\LuminaOS\Artifacts\archive\` + checksums | Previous ISO archived (`795b7ae8`, `ea06af85`, `42ed9f86`, `1fe92a0`, 2025-11-20) | `updates/archive-check.log` | `Previous release artifacts archived` |
| F-02 Shortcuts | `ux-evidence.py` / desktop shortcut launch | Calculator launches from desktop shortcut | `ux/<short-sha>/ux-evidence.json` | `Desktop shortcuts function correctly` |
| F-05 Store | `ux-evidence.py` / Store install+remove | Install/remove/restore works | `ux/<short-sha>/ux-evidence.json` | `Store installation and removal verified` |
| F-08 Keyboard nav | `ux-evidence.py` / keyboard traversal | Keyboard-only traversal works | `ux/<short-sha>/ux-evidence.json` | `Keyboard navigation verified` |
| F-09 Themes | `ux-evidence.py` / light+dark switch | Both themes render | `ux/<short-sha>/screenshots/f09-*.png` | `Light and dark themes verified` |
| F-10 Small screen | `ux-evidence.py` / 1366x768 | Layout usable | `ux/<short-sha>/screenshots/f10-*.png` | `Small-screen layouts verified` |
| F-11 HiDPI | `ux-evidence.py` / 1920x1080, 2560x1600, 150% | Layout usable | `ux/<short-sha>/screenshots/f11-*.png` | `High-resolution display behavior verified` |
| B-02, B-04..B-08, B-10 | Runtime security checks (polkit prompt, two sessions, lock, PAM, permissions, update delivery) | Optional; if not run, remain implemented-untested | logs/screenshots | evidence records (`tools/evidence.py record`) |
| D-10, D-11, first-run, a11y, palette, Files, notifications, compatibility | Manual `release/RELEASE_CHECKLIST.md` [GUEST] items and `release/QA_MATRIX.md` rows | Check off only what was exercised; leave others unchecked | logs/screenshots | evidence records where applicable |

`tools/ux-evidence.py` runs **inside** the live or installed LuminaOS desktop
session as the desktop user:

```bash
python3 tools/ux-evidence.py --out ~/ux-evidence --checks all --password <pw>
```

It writes `ux-evidence.json`, `ux-evidence.log` and `screenshots/` into
`--out`; expected JSON: `"format": "lumina-ux-evidence"`, `results` with
`E-02`, `F-02`, `F-05`, `F-08`, `F-09`, `F-10`, `F-11` all `"status": "pass"`.
Copy the output into `release/evidence/ux/<new-short-sha>/`.

### 5.5 Record evidence for each run

Use the recorder so revision, timestamp, host facts and artifact hashes are
filled in automatically:

```bash
python3 tools/evidence.py record --id live-boot-bios-2026-12-27 \
  --result "A-04=pass:BIOS boot reached the live desktop; GRUB menu + LightDM auto-login" \
  --result "A-06=pass:validate-guest.py 38/38; Calculator opens; 65 apps" \
  --attachment release/evidence/1.1.1/boot/bios-desktop.png \
  --attachment release/evidence/1.1.1/boot/validate-guest-live.json \
  --notes "ISO <NEW_ISO_SHA256>; VirtualBox <version>; BIOS"
```

Expected: `Evidence record written: release/evidence/records/<id>.json (N
result(s))`. Repeat per run (boot, install, UX, perf, reliability). Use
`--git-rev <TAG_COMMIT>` if you record from a checkout whose `HEAD` is not the
build revision (e.g. recording on Windows from the Linux build's artifacts).
Use `inconclusive` when a run cannot prove the requirement and `fail` when it
did not hold; a `fail` overrides any `pass`.

### 5.6 Update `release/evidence/gate-evidence.json` for the new ISO

All 30 entries currently carry `iso_sha256` =
`795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`. After the
new ISO is in place, every entry that was re-validated on the new ISO must be
updated to the new SHA-256, with a new `recorded` timestamp, the new artifact
path and evidence text describing the new run. Entries not re-run on the new
ISO must be set to `"status": "pending"` (or removed) — do not leave old-ISO
claims pointing at the new hash.

Find entries still carrying the old hash:

```bash
python3 - <<'PY'
import json
p = "release/evidence/gate-evidence.json"
d = json.load(open(p, encoding="utf-8"))
old = "795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993"
for k, v in d.items():
    if v.get("iso_sha256") == old:
        print("OLD:", k)
PY
```

Expected after the update: no output. A helper to rewrite the hash for entries
you have re-validated (run only after the artifacts/evidence text are updated;
it rewrites every entry still carrying the old hash, so handle C-01/E-06 as
described below):

```bash
python3 - <<'PY'
import json
p = "release/evidence/gate-evidence.json"
old = "795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993"
new = input("new ISO sha256: ").strip()
assert len(new) == 64 and all(c in "0123456789abcdef" for c in new), "need 64 lowercase hex"
d = json.load(open(p, encoding="utf-8"))
changed = []
for k, v in d.items():
    if v.get("iso_sha256") == old:
        v["iso_sha256"] = new
        changed.append(k)
with open(p, "w", encoding="utf-8") as f:
    json.dump(d, f, indent=1)
    f.write("\n")
print("updated", len(changed), "entries:")
for k in changed:
    print(" -", k)
PY
```

**Historical entries (C-01 1.0 baseline, E-06 archive):** these do not validate
the new ISO. Either (a) keep the old ISO in `E:\LuminaOS\Artifacts\archive\`
and pass both ISOs to the gate (`--iso` is repeatable, or set `LUMINA_ISO` to a
path list) so entries with the old hash remain valid, or (b) update them to
the new ISO hash only if you re-confirmed the check on the new release date
(E-06 archive listing can be re-run; C-01 is a historical 1.0 measurement and
should keep the old ISO hash with both ISOs passed to the gate, or be marked
pending with an honest note). Do not claim a 1.0 baseline was measured on the
1.1.1 ISO.

The two entries `Live-session defaults absent from installed system` (A-11)
and `Correct personal account created` (A-12) are ignored by the gate because
those checks are resolved from source; keep them consistent or remove them.
The gate reports `28 valid entries` (30 entries minus the 2 ignored) when all
28 runtime keys are valid.

### 5.7 Run the release gate

```bash
python3 tools/evidence.py validate
python3 tools/release-gate.py \
  --json release/evidence/release-gate.json \
  --markdown release/evidence/release-gate.md
```

Expected after the new build and refreshed evidence (assuming all 28 runtime
keys re-validated on the new ISO, with A-08 and C-11 still pending hardware):

```text
Evidence validation: <N> record(s), 0 problem(s)
```

```text
Release gate: 71 checks — 69 evidenced, 2 pending, 0 failed
Readiness: 40 closed, 29 implemented but untested, 2 pending hardware
Evidenced: 69 of 71 checks have some recorded evidence (97.18%)
Runtime verification pending: 31 check(s)
Gate evidence: 28 valid entries, 0 problem(s) (release/evidence/gate-evidence.json)
Evidence records: <N> valid, 0 problem(s)
Verdict: NOT READY FOR STABLE (see pending/failed checks)
```

The exact evidenced/pending counts depend on what was actually re-run: if a
check was not re-run on the new ISO, its entry is rejected/pending and the
count drops honestly. If new runtime evidence closes checks that are currently
`implemented_untested` (for example A-02 build manifest, A-03 signed
artifacts, E-01 packages, E-09 SBOM, or the B/D/F runtime checks), update the
`READINESS` mapping in `tools/release-gate.py` (LUMI-80 owns that file) and
the docs/tests to the new three-number headline. Never mark A-08 or C-11
closed without physical hardware.

`--strict` exits 1 while any check is pending; without `--strict` the gate
exits 0 and prints the verdict. Commit the regenerated
`release/evidence/release-gate.json` and `release/evidence/release-gate.md`.

### 5.8 Refresh docs and test assertions to the new ISO facts

After validation, update every document that carries the old ISO facts
(`795b7ae8…0993`, `226bf53`, 2,653,388,800 bytes, 2069 packages,
2026-12-25T21:33:18+0500, `69 evidenced, 2 pending, 0 failed`, 40/29/2, 1002
checks / 31 suites at 1.1.1 (653 / 23 at 226bf53), 2487 i18n keys) and the hard-coded assertions in
`tools/test-release.py`:

- `release/RELEASE_STATUS.md` — status, ISO table, "Validated on the final
  ISO" section, gate numbers, 1.1.1 fix list, pending list.
- `release/RELEASE_NOTES.md` — release status, ISO facts, 1.1.1 fixes, known
  limitations, GPG-signed note.
- `release/RELEASE_CHECKLIST.md` — ISO facts at top, checkboxes for what was
  actually exercised, gate line.
- `release/QA_MATRIX.md` — status legend ISO facts, rows for checks run,
  verified table.
- `release/ARTIFACT_MANIFEST.md` — new ISO row (size, SHA-256, manifest
  gitRevision, packages, built), `.asc`, `release/build-manifest.json`, and
  the old ISO moved to the archived table (keep the old hashes so
  `test_manifest_checksums` still finds them).
- `release/README.md`, `release/BUILD_AND_ACCEPTANCE.md` — current status and
  gate numbers.
- `release/SIGNOFF.md` — copy `release/SIGNOFF_TEMPLATE.md` and fill build
  identity, VM identity, validation summary, automated suite totals, defects,
  decision (approved with accepted limitations if A-08/C-11 remain pending
  hardware and 29 checks remain implemented-untested; otherwise rejected).
- `KNOWN-ISSUES.md`, `README.md`, `FINAL_SYSTEM_REPORT.md`, `CHANGELOG.md`,
  `docs/TECHNICAL-DELIVERABLES.md` — ISO facts, test counts, gate numbers,
  1.1.1 fix list, i18n key count (2487 at 1.1.1), memory-growth disclosure,
  README verdict wording.
- `release/evidence/README.md` — its "Current state" section still says
  `gate-evidence.json` is `{}` / 41 evidenced / 30 pending; update it to the
  current numbers.
- `tools/test-release.py` — update the hard-coded assertions: old ISO hash
  (`795b7ae8…`) in `RELEASE_STATUS.md` and `ARTIFACT_MANIFEST.md` (keep the old
  hash in the archived table, add the new hash), old gitRevision `226bf53…`
  (keep in archived table, add new), `"69 evidenced, 2 pending, 0 failed"` in
  `RELEASE_STATUS.md` (lines 50 and 306 on 1.1.1), `"Validated on the final
  ISO"` phrase, `"Guest-pending"`/`[GUEST]` markers, `"NOT READY FOR STABLE"`/
  `"pending"`/`"Physical hardware"`/`"A-08"`/`"C-11"` in status. Keep the
  `test_gpg_signing_wired_into_build_release_and_ci` markers in `ci.yml`
  (`tools/run-tests.sh`, `GPG_KEY_ID`, `GPG_PRIVATE_KEY`, `LUMINA_GPG_KEY`,
  `LuminaOS-*-amd64.iso.asc`) if LUMI-86 edits `ci.yml`, or update the test
  with the new workflow.

Then re-run:

```bash
bash tools/run-tests.sh
python3 tools/evidence.py validate
python3 tools/release-gate.py --json release/evidence/release-gate.json --markdown release/evidence/release-gate.md
```

Expected: tests pass (`==> All local tests passed`, `Total: <N> checks passed
across 31 suites`); evidence validation 0 problems; gate matches the committed
JSON/MD.

---

## 6. (f) Update the evidence records and the manifest

### 6.1 Archive the old ISO and artifacts

Before replacing the ISO in `E:\LuminaOS\Artifacts\` (or the Linux staging
directory), move the old build into `archive/` so E-06 stays true and the old
artifacts remain available:

```bash
mkdir -p "E:/LuminaOS/Artifacts/archive"
mv "E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso" \
   "E:/LuminaOS/Artifacts/archive/LuminaOS-1.1-amd64-795b7ae8.iso"
mv "E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso.sha256" \
   "E:/LuminaOS/Artifacts/archive/LuminaOS-1.1-amd64-795b7ae8.iso.sha256"
mv "E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso.manifest.json" \
   "E:/LuminaOS/Artifacts/archive/LuminaOS-1.1-amd64-795b7ae8.iso.manifest.json"
```

(On the Linux build host, copy the new artifacts to `E:\LuminaOS\Artifacts\`
via the shared folder/scp after archiving the old ones; or keep the canonical
artifacts in the repo root / `release/` — the gate discovers `LUMINA_ISO`,
`LUMINA_ARTIFACTS_DIR`, `release/*.iso`, repo-root `*.iso`,
`E:\LuminaOS\Artifacts\*.iso`, and legacy `E:\LuminaOS-Artifacts\*.iso`, in
that order.)

### 6.2 Place the new artifacts

Copy the new build outputs to `E:\LuminaOS\Artifacts\` (or the release staging
directory):

```text
LuminaOS-1.1-amd64.iso
LuminaOS-1.1-amd64.iso.sha256
LuminaOS-1.1-amd64.iso.manifest.json
LuminaOS-1.1-amd64.iso.asc
release/build-manifest.json          # wrapper manifest (optional alongside ISO)
luminaos-release-key.asc             # public signing key
```

Verify in place:

```bash
cd "E:/LuminaOS/Artifacts"
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
```

Expected: `LuminaOS-1.1-amd64.iso: OK`; `gpg: Good signature`.

### 6.3 Write the new build evidence record

From the repo root (on the build host, or on Windows with the ISO/logs copied
into place):

```bash
python3 tools/evidence.py record --id iso-build-2026-12-27 \
  --result "A-01=pass:build.sh completed on Debian 13; ISO <NEW_ISO_BYTES> bytes; sha256sum -c OK" \
  --result "A-02=pass:LuminaOS-1.1-amd64.iso.manifest.json written (gitRevision <TAG_COMMIT>, <N> packages); release/build-manifest.json written" \
  --result "A-03=pass:GPG-signed ISO; gpg --verify Good signature; tools/verify-release.sh signature OK" \
  --artifact LuminaOS-1.1-amd64.iso \
  --attachment release/evidence/iso-build.log \
  --attachment release/evidence/iso-squash.log \
  --notes "Built from tag v1.1.1 (<TAG_COMMIT>) on <host>; pool used: <false/true>; signed with <KEY_ID>"
```

Expected: `Evidence record written: release/evidence/records/iso-build-2026-12-27.json (3 result(s))`.
If the ISO is not in the repo root, use `--artifact release/evidence/iso-build.log`
(like the old record) or an absolute path; the gate's `gate-evidence.json`
entry for `Clean build succeeds` is what verifies the ISO hash. Use
`--git-rev <TAG_COMMIT>` if the checkout's `HEAD` is not the build revision.

### 6.4 Retire the stale record and old logs

```bash
mkdir -p release/evidence/archive
git mv release/evidence/records/iso-build-2026-12-25.json \
       release/evidence/archive/iso-build-2026-12-25.json
# replace the old build logs with the new ones (keep the old ones in archive/ if desired)
cp build-1.1.1.log release/evidence/iso-build.log
cp <squash log> release/evidence/iso-squash.log
```

`tools/evidence.py` only reads `release/evidence/records/*.json` and top-level
`release/evidence/*.json` with `"format": "lumina-evidence"`, so
`release/evidence/archive/` is ignored. Expected after this:

```bash
python3 tools/evidence.py validate
# OK   release/evidence/records/iso-build-2026-12-27.json  id=iso-build-2026-12-27  rev=<TAG_COMMIT>  freshness=current  artifact=verified  results=3
# Evidence validation: 1 record(s), 0 problem(s)
```

If you record from a later docs/evidence commit, `freshness` shows
`non-build-commits` (still accepted) as long as the later commits touch only
non-build paths (`release/**`, `docs/**`, `.github/**`, top-level docs, and
`tools/evidence.py`, `tools/release-gate.py`, `tools/test-pyramid.py`,
`tools/test-release.py`, `tools/run-tests.sh`). Any change to `build.sh`,
`src/`, `system/`, `packaging/`, `virtualbox/`, `tools/build-manifest.py`,
`tools/build-release.sh` or `tools/sign-iso.sh` after the build makes the
record stale — rebuild and re-record instead.

### 6.5 Update `release/evidence/gate-evidence.json`

Follow §5.6: update every re-validated entry to the new ISO SHA-256, new
`recorded` timestamp, new artifact path and evidence text; set un-run entries
to `pending`; handle C-01/E-06 historical entries as described. Verify:

```bash
python3 tools/evidence.py validate
python3 tools/release-gate.py --json release/evidence/release-gate.json --markdown release/evidence/release-gate.md
```

Expected: `Evidence validation: <N> record(s), 0 problem(s)`; gate
`Gate evidence: 28 valid entries, 0 problem(s)` (or fewer valid entries if
some checks were not re-run — honest), `Evidence records: <N> valid, 0
problem(s)`.

### 6.6 Update the manifests

1. **`LuminaOS-1.1-amd64.iso.manifest.json`** (SBOM/release manifest, written
   by `build.sh` via `tools/build-manifest.py iso`): verify `format:
   "lumina-release-manifest"`, `versionName: "1.1"`, `codename: "Aurora"`,
   `built`, `gitRevision` = tag commit, `iso.file/size/sha256`, `sbom.
   packageCount` (~2069) and `pool.used` (false without a pool; true with
   `fileCount`/`size`/`sha256`/`files` if a pool was staged). Do not hand-edit
   it; if it must be regenerated:

   ```bash
   python3 tools/build-manifest.py iso LuminaOS-1.1-amd64.iso \
     LuminaOS-1.1-amd64.iso.manifest.json \
     --sbom work/chroot/usr/share/lumina/sbom.json \
     --version 1.1 --codename Aurora --repo . \
     --pool work/iso/pool --pool-dists work/iso/dists
   # expected: Release manifest written: LuminaOS-1.1-amd64.iso.manifest.json
   ```

   (`work/chroot/usr/share/lumina/sbom.json` exists on the build host after
   the build; the pool flags record `{"used": false}` when the pool directory
   is absent.)

2. **`release/build-manifest.json`** (wrapper manifest, written by
   `tools/build-release.sh`): fields `product`, `version`, `built_at_utc`,
   `iso`, `iso_bytes`, `iso_sha256`, `checksum_file`, `iso_gpg_signature`,
   `source_tests: {"tools/run-tests.sh": "pass"}`, `guest_validation:
   "pending"`. After validation, update `guest_validation` to a short summary
   (e.g. `"passed: BIOS+UEFI live 38/38; offline install 37/37; installed
   boot; verify-installed-system ok"`), or leave it and rely on the evidence
   records. It is a release record, not read by the gate.

3. **`release/ARTIFACT_MANIFEST.md`**: add the new ISO row (path, size,
   SHA-256, manifest gitRevision, packages, built time), the `.asc`, the
   `release/build-manifest.json` status, and move the old `795b7ae8` ISO to
   the archived table with its hashes. Keep the old archived hashes
   (`3b74fc2e…`, `c8203781…`, `42ed9f86…`, `ea06af85…`) so
   `test_manifest_checksums` still finds ≥8 hashes.

4. **`release/evidence/records/iso-build-<date>.json`**: the new record from
   §6.3 (artifact hash/size, results A-01/A-02/A-03).

5. **`release/evidence/package-sha256.txt`**: only changes if the `.deb`
   packages are rebuilt with `packaging/build-packages.sh`; the ISO build does
   not rebuild them.

### 6.7 Commit the evidence, manifest and docs to `main`

Stage only the release files (never `git add -A` on a shared tree):

```bash
git add release/evidence/ release/RELEASE_STATUS.md release/RELEASE_NOTES.md \
        release/RELEASE_CHECKLIST.md release/QA_MATRIX.md \
        release/ARTIFACT_MANIFEST.md release/README.md \
        release/BUILD_AND_ACCEPTANCE.md release/SIGNOFF.md \
        release/evidence/README.md KNOWN-ISSUES.md README.md \
        FINAL_SYSTEM_REPORT.md CHANGELOG.md docs/TECHNICAL-DELIVERABLES.md \
        tools/test-release.py
git commit -m "Release 1.1.1: evidence, manifest and docs for ISO <NEW_SHORT_SHA>"
git push origin main
```

Expected: commit created; `main -> main` pushed. The tag `v1.1.1` stays on the
merge commit (the build revision); the evidence commit is after the tag and
touches only non-build paths, so the evidence record remains fresh
(`non-build-commits`).

---

## 7. (g) Publish

### 7.1 Pre-publish checklist

```bash
git status --short                       # clean
git log --oneline -3                     # merge commit + evidence commit
git rev-parse v1.1.1^{commit}            # tag commit (build revision)
git ls-remote --tags origin v1.1.1       # tag pushed?
cd "E:/LuminaOS/Artifacts"
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
```

- [ ] `main` pushed; tag `v1.1.1` pushed (or about to be pushed).
- [ ] ISO, `.sha256`, `.manifest.json`, `.asc`, `release/build-manifest.json`
      and `luminaos-release-key.asc` staged in `E:\LuminaOS\Artifacts\`.
- [ ] `python3 tools/evidence.py validate` → 0 problems;
      `python3 tools/release-gate.py` output recorded; `release/SIGNOFF.md`
      completed; `release/RELEASE_CHECKLIST.md` and `release/QA_MATRIX.md`
      updated; `bash tools/run-tests.sh` passes.
- [ ] Old ISO archived in `E:\LuminaOS\Artifacts\archive\`.
- [ ] Canonical build decision made (§2.3): local build or CI tag build.

### 7.2 Push the tag and watch CI

```bash
git push origin v1.1.1
gh run list --workflow ci.yml --limit 5
gh run watch <run-id>
```

Expected: `test` job passes (`bash tools/run-tests.sh`); `build-iso` runs on
`ubuntu-latest` (if the tag build is enabled and secrets are set) and either
succeeds or fails on the gaps listed in §8. If CI's `build-iso` succeeds it
creates/updates the GitHub Release `v1.1.1` and attaches the ISO, `.asc` and
`*.sha256` (not the manifest — see §8 CI-4).

### 7.3 Create or complete the GitHub Release

If CI created the release, upload the missing assets (manifest, public key,
source archive) and, if the local build is canonical, replace CI's ISO with
the locally validated one:

```bash
gh release view v1.1.1
gh release upload v1.1.1 \
  LuminaOS-1.1-amd64.iso.manifest.json \
  luminaos-release-key.asc \
  LuminaOS-1.1.1-source.tar.gz \
  LuminaOS-1.1.1-source.tar.gz.sha256
# If the local build is canonical and CI attached a different ISO:
# gh release upload v1.1.1 LuminaOS-1.1-amd64.iso LuminaOS-1.1-amd64.iso.sha256 \
#   LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso.manifest.json --clobber
# gh release delete-asset v1.1.1 <ci-extra-asset> --yes
```

If no release exists yet (CI disabled or local build canonical):

```bash
gh release create v1.1.1 \
  LuminaOS-1.1-amd64.iso \
  LuminaOS-1.1-amd64.iso.sha256 \
  LuminaOS-1.1-amd64.iso.manifest.json \
  LuminaOS-1.1-amd64.iso.asc \
  luminaos-release-key.asc \
  LuminaOS-1.1.1-source.tar.gz \
  LuminaOS-1.1.1-source.tar.gz.sha256 \
  --title "LuminaOS 1.1.1" \
  --notes-file release/RELEASE_NOTES.md
```

Expected: `https://github.com/furqanam12/LuminaOS/releases/tag/v1.1.1`.

Source archive for reproducibility:

```bash
git archive --format=tar.gz --prefix=LuminaOS-1.1.1/ \
  -o LuminaOS-1.1.1-source.tar.gz v1.1.1
sha256sum LuminaOS-1.1.1-source.tar.gz > LuminaOS-1.1.1-source.tar.gz.sha256
```

### 7.4 Post-publish verification (from a clean machine)

```bash
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
# expected: LuminaOS-1.1-amd64.iso: OK

gpg --import luminaos-release-key.asc
gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
# expected: gpg: Good signature from "<uid>"; Primary key fingerprint: <fingerprint>

bash tools/verify-release.sh LuminaOS-1.1-amd64.iso
# expected: SHA-256 OK; manifest OK: version 1.1 (Aurora), <N> packages, git <TAG_COMMIT>;
#           signature OK; Release verification finished.
```

Check the release assets:

```bash
gh release view v1.1.1 --json assets --jq '.assets[].name'
# expected: LuminaOS-1.1-amd64.iso, LuminaOS-1.1-amd64.iso.sha256,
#           LuminaOS-1.1-amd64.iso.manifest.json, LuminaOS-1.1-amd64.iso.asc,
#           luminaos-release-key.asc, LuminaOS-1.1.1-source.tar.gz,
#           LuminaOS-1.1.1-source.tar.gz.sha256
```

### 7.5 Final records

- Update `release/ARTIFACT_MANIFEST.md` / `release/RELEASE_STATUS.md` with the
  published URL and asset list (post-publish docs commit; non-build paths keep
  evidence fresh), and push `main`.
- Keep `release/SIGNOFF.md` with the honest decision (approved with accepted
  limitations if A-08/C-11 remain pending hardware and 29 checks remain
  implemented-untested; do not claim `READY FOR STABLE` while any check is
  pending).
- Archive the old ISO (done in §6.1) and keep the old evidence under
  `release/evidence/` for provenance.

---

## 8. CI: what a signed tag build needs, and gaps in `.github/workflows/ci.yml`

`ci.yml` is owned by LUMI-86; this section reports gaps and does not edit it.
Any `ci.yml` change must keep the markers asserted by
`tools/test-release.py::test_gpg_signing_wired_into_build_release_and_ci`
(`tools/run-tests.sh`, `GPG_KEY_ID`, `GPG_PRIVATE_KEY`, `LUMINA_GPG_KEY`,
`LuminaOS-*-amd64.iso.asc`) or update that test with the new workflow.

### 8.1 What the current workflow does

| Stage | Current `ci.yml` | Expected for a signed tag build |
|---|---|---|
| Trigger | `on.push.branches: ["**"]`, `on.push.tags: ["v*"]`, `pull_request` | Push tag `v1.1.1` → workflow runs; `build-iso` has `if: startsWith(github.ref, 'refs/tags/v')` and `needs: test` |
| `test` job | `ubuntu-latest`; `actions/checkout@v4`; `bash tools/run-tests.sh`; `node --version && python3 --version` | `==> All local tests passed`, `Total: <N> checks passed across 31 suites` |
| `build-iso` job | `ubuntu-latest`, `timeout-minutes: 90`, job env `GPG_KEY_ID: ${{ secrets.GPG_KEY_ID }}` | Needs `GPG_KEY_ID` + `GPG_PRIVATE_KEY` repository secrets |
| Install tools | `apt-get install debootstrap squashfs-tools xorriso grub-pc-bin grub-efi-amd64-bin grub-common mtools dosfstools debian-archive-keyring librsvg2-bin imagemagick dpkg-dev rsync python3-pil fonts-inter` | Runner provides `python3`, `node`, `git`, `gpg`, `sudo`; verify `debootstrap` has the `trixie` script |
| Import key | `if: env.GPG_KEY_ID != ''`; `printf '%s' "$GPG_PRIVATE_KEY" \| gpg --batch --import`; fails if `GPG_KEY_ID` set but `GPG_PRIVATE_KEY` empty | `gpg: key <ID>: public key imported` / `secret key imported` |
| Build | `bash build.sh` with `LUMINA_GPG_KEY: ${{ env.GPG_KEY_ID }}` | `build.sh` signs via `tools/sign-iso.sh`; `Signed: LuminaOS-1.1-amd64.iso.asc`; `gpg: Good signature` |
| Verify | `sha256sum LuminaOS-*-amd64.iso > LuminaOS-$(git describe --tags)-amd64.iso.sha256`; `cat LuminaOS-*.sha256`; `bash tools/verify-release.sh LuminaOS-*-amd64.iso` | `LuminaOS-1.1-amd64.iso: OK`; `manifest OK: version 1.1 (Aurora), <N> packages, git <TAG_COMMIT>`; `signature OK` |
| Upload artifact | `actions/upload-artifact@v4`, name `LuminaOS-${{ github.ref_name }}`, paths ISO, `.asc`, `.manifest.json`, `*.sha256`, retention 30 days | Artifact `LuminaOS-v1.1.1` contains all four |
| GitHub Release | `softprops/action-gh-release@v2`, files ISO, `.asc`, `*.sha256` | Release `v1.1.1` with ISO, `.asc`, `.sha256`, `.manifest.json`, public key, source archive |

### 8.2 Gaps found (report only — LUMI-86 owns `ci.yml`)

| ID | Severity | Gap | Evidence in `ci.yml` | Suggested fix |
|---|---|---|---|---|
| CI-1 | High | **No `permissions:` block** for `softprops/action-gh-release@v2`. The default `GITHUB_TOKEN` may be read-only (repo setting dependent), so the release attach step can fail with 403. | No `permissions:` at workflow or job level; `softprops/action-gh-release@v2` at the end of `build-iso`. | Add `permissions: contents: write` to the `build-iso` job (or workflow). |
| CI-2 | High | **Signing is optional for tag builds.** If `GPG_KEY_ID`/`GPG_PRIVATE_KEY` are unset, the import step is skipped, `build.sh` builds unsigned, `verify-release.sh` only warns (`no detached signature`), and the workflow still succeeds and publishes an unsigned ISO. The `.asc` globs match nothing (`upload-artifact` defaults to warn; the release action's behavior with a missing glob is not a reliable failure). | `if: ${{ env.GPG_KEY_ID != '' }}` on the import step; `LUMINA_GPG_KEY: ${{ env.GPG_KEY_ID }}`; no guard failing tag builds when secrets are missing. | Add a tag-build guard step: `test -n "$GPG_KEY_ID" && test -n "$GPG_PRIVATE_KEY"` (fail fast), and/or make `verify-release.sh` fail on a missing `.asc` for tag builds. |
| CI-3 | High | **Passphrase-protected keys unsupported.** `tools/sign-iso.sh` runs `gpg --batch --yes --local-user "$KEY" --detach-sign --armor` with no `--pinentry-mode loopback`/`--passphrase`; CI has no `GPG_PASSPHRASE` secret. A protected key fails signing in batch mode. | `tools/sign-iso.sh` line 29; `ci.yml` import step only imports the key. | Use a passphrase-less CI signing subkey (document it), or add loopback passphrase support to `sign-iso.sh` + a `GPG_PASSPHRASE` secret (LUMI-88/86). |
| CI-4 | Medium | **Release attach omits the SBOM/release manifest.** `softprops/action-gh-release@v2` files list has ISO, `.asc`, `*.sha256` but not `LuminaOS-*-amd64.iso.manifest.json` (the upload-artifact step includes it). No public key or source archive is attached. | `Attach to GitHub Release` `files:` block. | Add `LuminaOS-*-amd64.iso.manifest.json`, `luminaos-release-key.asc`, and the source archive (or attach them manually in §7.3). |
| CI-5 | Medium | **CI runs `bash build.sh` directly, not `tools/build-release.sh`.** No `release/build-manifest.json` (wrapper manifest with `iso_gpg_signature`, `source_tests`, `guest_validation`), no wrapper dependency/disk checks. Tests do run in the separate `test` job. | `Build` step: `run: bash build.sh`. | Run `./tools/build-release.sh` with `LUMINA_GPG_KEY` (it runs tests again, checks disk/tools, verifies checksum/signature, writes `release/build-manifest.json`), or add a step to generate/upload the wrapper manifest. |
| CI-6 | Medium | **Duplicate/misnamed checksum file.** `build.sh` writes `LuminaOS-1.1-amd64.iso.sha256`; CI writes a second `LuminaOS-$(git describe --tags)-amd64.iso.sha256` (e.g. `LuminaOS-v1.1.1-amd64.iso.sha256`). Both match `LuminaOS-*.sha256` and are uploaded/attached. `git describe --tags` also depends on the tag ref being present in the shallow checkout. | `sha256sum LuminaOS-*-amd64.iso > LuminaOS-$(git describe --tags)-amd64.iso.sha256`. | Keep `build.sh`'s checksum file (or name the CI one with `github.ref_name`), and avoid uploading two checksum files for the same ISO. |
| CI-7 | Medium | **`timeout-minutes: 90` is likely too short** for a clean build: the recorded 1.1 build spent ~1 h 59 min in `mksquashfs` (including an offline period; ~62 min effective on 4 vCPUs) plus debootstrap, ~2000 packages, customize and `grub-mkrescue`. GitHub-hosted `ubuntu-latest` also has ~14 GB free disk, tight against the 8–12 GiB requirement. | `timeout-minutes: 90`; `runs-on: ubuntu-latest`. | Raise to 180–240 minutes and/or use a larger runner; check `df -h` before building and free space if needed. |
| CI-8 | Medium | **No release gate / evidence validation step.** CI runs `tools/run-tests.sh` but not `tools/evidence.py validate` or `tools/release-gate.py`; a tag build can publish with stale/invalid evidence. (The gate is `NOT READY FOR STABLE` by design with 2 pending hardware checks, so `--strict` would fail; run non-strict and upload the report, or gate on 0 failed / 0 problems.) | No `evidence.py`/`release-gate.py` step in `ci.yml`. | Add a step running `python3 tools/evidence.py validate` and `python3 tools/release-gate.py --json ... --markdown ...` (non-strict) and upload the report as an artifact. |
| CI-9 | Medium | **Tag build auto-attaches to the GitHub Release.** If a local build is validated and the tag is pushed, CI rebuilds (different ISO hash) and attaches its own ISO to the release, so the published artifact is not the validated one. | `build-iso` runs on `refs/tags/v*` and ends with `softprops/action-gh-release@v2`. | Decide the canonical build: either make CI the canonical build and validate the CI artifact, or change `ci.yml` so tag builds don't auto-attach (e.g. `workflow_dispatch`/manual release) and publish the locally validated artifacts. |
| CI-10 | Low | **No `workflow_dispatch` / concurrency control.** Rebuilding a tag requires deleting/re-pushing the tag; two tag pushes could race. | `on:` has only `push`/`pull_request`. | Add `workflow_dispatch` (with a ref input) and a `concurrency` group. |
| CI-11 | Low | **No check that the tag is on `main`/the release commit.** Any `v*` tag on any branch triggers build and release attach. | `if: startsWith(github.ref, 'refs/tags/v')`. | Add a guard verifying the tagged commit is on `main` (or an allowlisted release branch). |
| CI-12 | Low | **`ubuntu-latest` debootstraps Debian 13 (trixie).** Verify the runner's `debootstrap` has `/usr/share/debootstrap/scripts/trixie`; if not, the build fails at debootstrap. | `Install build tools` installs Ubuntu's `debootstrap`. | Verify on the runner; if missing, use a Debian 13 container/host or install a newer `debootstrap`. |
| CI-13 | Low | **Release body/notes not set.** `softprops/action-gh-release@v2` has no `body`/`generate_release_notes`/`draft`; the GitHub Release body is empty. | `Attach to GitHub Release` `with:` only `files:`. | Add `body_path: release/RELEASE_NOTES.md` or `generate_release_notes: true`, and consider `draft: true` until assets are verified. |
| CI-14 | Low | **Only the ISO is signed.** The `.sha256` and `.manifest.json` are not signed; `verify-release.sh` verifies the `.asc` against the ISO only. | `tools/sign-iso.sh` signs `$ISO` only. | Optional hardening: also detach-sign the checksum and manifest and verify them. |
| CI-15 | Low | **ISO filename vs tag version.** Tag `v1.1.1` builds `LuminaOS-1.1-amd64.iso` (`build.sh` `VERSION="1.1"`), while CI's checksum file uses the tag (`LuminaOS-v1.1.1-amd64.iso.sha256`). This is expected for a patch release but confusing. | `build.sh` `VERSION="1.1"`; CI `git describe --tags`. | Document it (this runbook) or align naming in a future release (LUMI-88 owns `build.sh`; `test-release.py` asserts `VERSION="1.1"`). |
| CI-16 | Low | **`GPG_KEY_ID` in job-level `env` from `secrets` works, but the `if:` silently skips import when the secret is empty**; there is no explicit error for a missing secret on a tag build (same root as CI-2). | Job `env: GPG_KEY_ID: ${{ secrets.GPG_KEY_ID }}`; step `if: ${{ env.GPG_KEY_ID != '' }}`. | Fail fast on tag refs when `GPG_KEY_ID` or `GPG_PRIVATE_KEY` is empty. |
| CI-17 | Low | **CI shell steps use GitHub's default `bash -e`**, not `set -euo pipefail`; unset variables in the checksum/verify step are not caught. | `Checksum and release verification` `run:` block. | Add `set -euo pipefail` at the top of multi-line `run:` blocks. |

### 8.3 Secrets checklist for the tag build

- [ ] `GPG_KEY_ID` repository secret set (key id/fingerprint/email).
- [ ] `GPG_PRIVATE_KEY` repository secret set (ASCII-armored private key;
      passphrase-less CI subkey recommended).
- [ ] Repository Actions permissions allow `contents: write` for the workflow
      (or CI-1 fixed in `ci.yml`).
- [ ] `debootstrap` on `ubuntu-latest` supports `trixie` (CI-12 verified).
- [ ] Timeout raised / runner disk sufficient (CI-7).
- [ ] Canonical build decision made (CI-9).

---

## 9. Troubleshooting and rollback

| Symptom | Cause / fix |
|---|---|
| `ERROR: missing tools: ...` from `tools/build-release.sh` | Install the listed packages (§3.1); `node` comes from `nodejs`. |
| `ERROR: at least 8 GiB free is required` | Free disk on the build filesystem (`df -h`); the chroot + ISO + squashfs need ~8–12 GiB. |
| `debootstrap` fails with `No such script: .../trixie` | Host `debootstrap` lacks trixie scripts (possible on Ubuntu 24.04); use Debian 13 or a newer `debootstrap`. |
| Build fails mid-way | Re-run `./tools/build-release.sh`; it reuses `work/chroot` if present. If the chroot or `work/iso` is corrupt, remove `work/iso` (or `work/chroot` for a clean rebuild) and re-run. |
| `gpg: signing failed: Inappropriate ioctl for device` / batch signing fails | Passphrase-protected key in batch mode; use a passphrase-less signing subkey or sign interactively (§4.2). |
| `gpg: skipped "..." : No secret key` | `LUMINA_GPG_KEY` does not match a secret key in the invoking user's keyring; check `gpg --list-secret-keys --keyid-format LONG`. |
| `verify-release.sh` prints `WARN: no detached signature` | Build ran without `LUMINA_GPG_KEY`; sign with `tools/sign-iso.sh` (§4.2) or rebuild with the variable set. |
| Gate: `no ISO found in E:\LuminaOS\Artifacts, ...` | Place the ISO in `E:\LuminaOS\Artifacts\`, `release/`, or the repo root, or pass `--iso PATH` / set `LUMINA_ARTIFACTS_DIR` or `LUMINA_ISO`. |
| Gate: `iso_sha256 does not match any ISO found` | The entry still carries the old `795b7ae8…` hash; update it to the new ISO hash (§5.6) or pass both ISOs for historical entries. |
| Gate: `stale: built from 226bf531f3c5, current HEAD is ...` | Archive `release/evidence/records/iso-build-2026-12-25.json` (§6.4) and record the new build; or record with `--git-rev <TAG_COMMIT>`. |
| Gate: `artifact mismatch` | The artifact file changed after recording; re-record or restore the artifact. |
| `evidence.py validate` reports `stale` after docs commit | A build-path file changed after the build; only non-build paths (`release/**`, `docs/**`, `.github/**`, top-level docs, `tools/evidence.py`, `tools/release-gate.py`, `tools/test-pyramid.py`, `tools/test-release.py`, `tools/run-tests.sh`) may change after the build. Rebuild/re-record if a build input changed. |
| `tools/test-release.py` fails after updating docs | Update the hard-coded assertions to the new ISO hash/revision/gate numbers (§5.8); keep the old hashes in `ARTIFACT_MANIFEST.md` archived rows. |
| CI `Attach to GitHub Release` fails with 403 | Missing `permissions: contents: write` (CI-1); add it to `ci.yml` (LUMI-86) or set the repo's workflow permissions to read/write. |
| CI `build-iso` times out at 90 min | CI-7; raise `timeout-minutes` to 180–240 or use a larger runner. |
| CI builds unsigned | `GPG_KEY_ID`/`GPG_PRIVATE_KEY` secrets unset (CI-2); set them (§4.3). |
| `git describe --tags` fails in CI | Tag ref not present in the shallow checkout (CI-6); use `github.ref_name` or fetch tags. |
| Validation fails on the new ISO | Do not publish. Fix on `1.1.1`, rebuild, re-validate, re-record. If the tag was already pushed but nothing was published, delete the release/tag (`gh release delete v1.1.1 --yes`; `git push origin :refs/tags/v1.1.1`) and re-tag after the fix; if already public, prefer a new patch tag (`v1.1.2`) over rewriting a published tag. |

---

## 10. Appendix: quick command sheet

```bash
# 0. Pre-flight (on 1.1.1)
git fetch origin --tags
git branch --no-merged 1.1.1
bash tools/run-tests.sh
python3 tools/release-gate.py

# 1. Merge 1.1.1 -> main
git switch main            # or master
git merge --ff-only origin/main
git merge --no-ff 1.1.1 -m "Merge branch '1.1.1' into main for the 1.1.1 release"
bash tools/run-tests.sh
git push origin main

# 2. Tag
git tag -s v1.1.1 -m "LuminaOS 1.1.1"
git tag -v v1.1.1
git rev-parse v1.1.1^{commit} main

# 3. Build on Debian/Ubuntu (or WSL2)
git clone https://github.com/furqanam12/LuminaOS.git luminaos-1.1.1
cd luminaos-1.1.1 && git fetch --tags && git checkout v1.1.1
bash tools/run-tests.sh
LUMINA_GPG_KEY="<KEY_ID>" ./tools/build-release.sh 2>&1 | tee build-1.1.1.log
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
bash tools/verify-release.sh LuminaOS-1.1-amd64.iso

# 4. Sign (if not signed during build)
LUMINA_GPG_KEY="<KEY_ID>" bash tools/sign-iso.sh LuminaOS-1.1-amd64.iso
gpg --batch --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso

# 5. Validate in VMs (BIOS + UEFI live, offline install, installed boot, UX, perf, endurance)
#    Inside live guest:      python3 tools/validate-guest.py
#    Inside installed guest: python3 tools/verify-installed-system.py --root / --json
#    Inside installed guest: python3 tools/ux-evidence.py --out ~/ux-evidence --checks all --password <pw>
#    Installed VM:           python3 tools/luminabench.py --profile 1.1-balanced --json ... --markdown ...
#                            python3 tools/luminabench.py --profile 1.1-low-power --json ... --markdown ...
#                            python3 tools/endurance.py --duration 7200 --interval 30 --json ...
#    Record each run:        python3 tools/evidence.py record --id <slug> --result "A-04=pass:..." --attachment <file>

# 6. Evidence, manifest, docs
python3 tools/evidence.py record --id iso-build-2026-12-27 \
  --result "A-01=pass:..." --result "A-02=pass:..." --result "A-03=pass:..." \
  --artifact LuminaOS-1.1-amd64.iso --attachment release/evidence/iso-build.log
git mv release/evidence/records/iso-build-2026-12-25.json release/evidence/archive/
# update release/evidence/gate-evidence.json (new iso_sha256, recorded, artifact, evidence)
python3 tools/evidence.py validate
python3 tools/release-gate.py --json release/evidence/release-gate.json --markdown release/evidence/release-gate.md
bash tools/run-tests.sh
git add release/evidence/ release/*.md release/SIGNOFF.md KNOWN-ISSUES.md README.md \
        FINAL_SYSTEM_REPORT.md CHANGELOG.md docs/TECHNICAL-DELIVERABLES.md tools/test-release.py
git commit -m "Release 1.1.1: evidence, manifest and docs for ISO <NEW_SHORT_SHA>"
git push origin main

# 7. Publish
git push origin v1.1.1
gh run list --workflow ci.yml --limit 5
git archive --format=tar.gz --prefix=LuminaOS-1.1.1/ -o LuminaOS-1.1.1-source.tar.gz v1.1.1
sha256sum LuminaOS-1.1.1-source.tar.gz > LuminaOS-1.1.1-source.tar.gz.sha256
gh release create v1.1.1 LuminaOS-1.1-amd64.iso LuminaOS-1.1-amd64.iso.sha256 \
  LuminaOS-1.1-amd64.iso.manifest.json LuminaOS-1.1-amd64.iso.asc \
  luminaos-release-key.asc LuminaOS-1.1.1-source.tar.gz \
  LuminaOS-1.1.1-source.tar.gz.sha256 \
  --title "LuminaOS 1.1.1" --notes-file release/RELEASE_NOTES.md
```

---

## 11. Appendix: files and facts to update after the new ISO

| File | What changes |
|---|---|
| `release/evidence/iso-build.log`, `iso-squash.log` | New build logs (archive the old ones) |
| `release/evidence/records/iso-build-<date>.json` | New build record (A-01/A-02/A-03) |
| `release/evidence/records/iso-build-2026-12-25.json` | Move to `release/evidence/archive/` (stale) |
| `release/evidence/gate-evidence.json` | New `iso_sha256`, `recorded`, `artifact`, `evidence` for re-validated entries; `pending` for un-run entries |
| `release/evidence/release-gate.json`, `release-gate.md` | Regenerated by `tools/release-gate.py` |
| `release/evidence/README.md` | "Current state" section (currently stale: says `{}` / 41 evidenced / 30 pending) |
| `release/evidence/ux/<new-short-sha>/`, `boot/`, `install/`, `perf/`, `reliability/` | New validation artifacts |
| `LuminaOS-1.1-amd64.iso.manifest.json` | Generated by `build.sh` (gitRevision, ISO hash/size, SBOM, pool) |
| `release/build-manifest.json` | Generated by `tools/build-release.sh`; update `guest_validation` after validation |
| `release/ARTIFACT_MANIFEST.md` | New ISO row + archived old ISO row + `.asc` + wrapper manifest |
| `release/RELEASE_STATUS.md`, `RELEASE_NOTES.md`, `RELEASE_CHECKLIST.md`, `QA_MATRIX.md`, `README.md`, `BUILD_AND_ACCEPTANCE.md` | New ISO facts, gate numbers, validation results, 1.1.1 fixes |
| `release/SIGNOFF.md` | Copy of `SIGNOFF_TEMPLATE.md`, completed |
| `KNOWN-ISSUES.md`, `README.md`, `FINAL_SYSTEM_REPORT.md`, `CHANGELOG.md`, `docs/TECHNICAL-DELIVERABLES.md` | New ISO facts, test counts, gate numbers, i18n key count, memory disclosure |
| `tools/test-release.py` | Hard-coded ISO hash/revision/gate-number assertions updated to the new ISO (keep old hashes in archived rows) |
| `release/evidence/package-sha256.txt` | Only if `.deb` packages are rebuilt (not part of the ISO build) |
