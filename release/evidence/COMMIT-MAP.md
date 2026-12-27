# Commit map — build-time revisions after the 26 December 2026 history rewrite

On 26 December 2026 the repository history was rewritten to remove a tooling
co-author trailer from commit messages, so every commit hash changed. Hashes
recorded at build time — in ISO manifests, in
`release/evidence/records/iso-build-2026-12-25.json`, and in the evidence
summaries in `release/evidence/gate-evidence.json` — are build-time facts and
are kept unchanged. This file maps each build-time revision to the commit with
the same tree in the current history.

The mapping is verified by identical tree hashes: `git rev-parse <rev>^{tree}`
returns the same object id for both sides, so the source tree is byte-identical
and only the commit metadata differs. The old hashes are not reachable from any
branch in the current history; they may still exist as dangling objects in a
local clone until `git gc`, and they are absent in a fresh clone.

| Build-time revision | Current-history revision | Tree (identical) | Subject | Recorded in |
|---|---|---|---|---|
| `226bf531f3c5fbeed9d32e916b1178b696ef0e1c` | `591c4827998649dda626beec258122cd086b6b31` | `d421240c33071be7f6b45b6e09d43b6aa086ed91` | Fix installed-system Store/updates: allow_gui on org.luminaos.pkg polkit action; UX + update runtime evidence | Final ISO `795b7ae8` manifest `gitRevision`; `release/evidence/records/iso-build-2026-12-25.json`; `release/evidence/gate-evidence.json` evidence text; `release/evidence/ux/795b7ae8/` (ISO directory) |
| `1fe92a0d985d2825683d9e3ca5d9ecbe413e64d8` | `231211dbf912fe940ddd6062ba452126bb4d573d` | `0ff691ce1a31194ea7a16237c1ec1dc3e183965f` | Installer: ship filesystem tools and remove only installed live packages | Archived 1.1 build `1fe92a0` manifest |
| `8916ec592008322cab33540d3c5342bce9bb8413` | `36175a244821e9963e32523a336219eeb6d8788e` | `39e3e5473d7e891142b0d0146cfe2116d7556709` | Calamares: run lumina-cleanup before umount | Archived build `8916ec5` manifest; `release/evidence/install-diagnostic/install-validation.json` |
| `900f37a8ca3e3a829cf1612f58385dd6361b44f4` | `ef5f36548aae720750551b052d180978d4bdeb73` | `c6f5b7919429e70eae2a2caebaa1f3511da01b2b` | Installed boot: add 1024x768 to GRUB_GFXMODE and keep gfxpayload | Archived build `900f37a` manifest; evidence text for the final ISO |

## How the tooling uses this map

- `tools/evidence.py` reads the first two 40-hex hashes of every table row
  above. When a record's `source.gitRevision` is not reachable in the current
  history, `python tools/evidence.py validate` prints a `WARN` line (and the
  JSON report carries it under `warnings`) naming the revision and pointing at
  this file.
- A record keeps `source.gitRevision` as the build-time hash and adds
  `source.gitRevisionCurrent` with the current-history equivalent (for example
  `release/evidence/records/iso-build-2026-12-25.json`). Freshness is then
  evaluated against the current-history revision, and the tree hashes are
  compared when both commit objects are present.
- If `gitRevisionCurrent` is absent, the map entry is used as the fallback.
- `tools/ux-evidence.py` embeds the same mapping (`COMMIT_MAP`) so the report
  it writes inside the guest carries both the build-time revision from
  `/usr/share/lumina/build-info.json` and the current-history equivalent.

## Adding a mapping

1. Find the rewritten commit with the same tree:
   `git log --all --format='%H %T %s' | grep <tree>`.
2. Verify both sides: `git rev-parse <old>^{tree}` and
   `git rev-parse <new>^{tree}` must print the same hash.
3. Add a table row with the build-time revision first and the current-history
   revision second.
