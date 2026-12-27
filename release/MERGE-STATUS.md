# Merge status — `fix/*` branches into `1.1.1`

> **Final state (27 December 2026):** all 41 `fix/*` branches are merged into `1.1.1` (tip `85ebdab`). The dry-run below is a point-in-time snapshot taken at `1.1.1` `2375239` before the remaining merges landed. At the final tip the suite is **1002 checks / 31 suites** (653 / 23 at `226bf53`), the en/ur catalogue is **2487 keys** each, and the release gate reads **40 closed / 29 implemented but untested / 2 pending hardware** (69 of 71 evidenced, 97.18%; 28 valid gate-evidence entries, 0 problems; 0 valid evidence records, 1 problem — the stale ISO build record).

Dry-run of `git merge --no-commit --no-ff <branch>` for every `fix/*` branch against `1.1.1`, run in a scratch worktree (`E:/LuminaOS/Source/wt-merge-dryrun`, branch `fix/merge-dryrun`). Every merge was aborted afterwards; no branch was modified and nothing was pushed.

- **Base:** `1.1.1` at `2375239` (worktree fast-forwarded to `1.1.1` before the run)
- **Snapshot:** 2026-12-27T09:01:09Z – 2026-12-27T09:01:25Z UTC (2026-12-27); `fix/infra-tail` committed afterwards and was re-tested at `76e916b` at 09:02 UTC
- **Branches checked:** 40 (`fix/*` except `fix/merge-dryrun`)

`1.1.1` is moving while fix branches land, so this is a point-in-time snapshot: each row records the branch head SHA that was tested. Re-run the loop at the bottom after new commits or merges.

## Summary

| Result | Count | Branches |
|---|---:|---|
| CONFLICT | 6 | `fix/backup-review`, `fix/cross-review`, `fix/infra-tail`, `fix/js-errors`, `fix/runtime-hardening`, `fix/updates-review` |
| CLEAN | 1 | `fix/real-tests` |
| NO COMMITS AHEAD | 33 | already merged into `1.1.1` or not yet committed |

## Results

| Branch | Head tested | Result | Files |
|---|---|---|---|
| `fix/backup-review` | `e48aa29` | **CONFLICT** | `src/lib/lumina/backup.py` |
| `fix/cross-review` | `13183df` | **CONFLICT** | `FINAL_SYSTEM_REPORT.md`, `docs/TECHNICAL-DELIVERABLES.md`, `release/evidence/README.md`, `release/evidence/release-gate.json`, `release/evidence/release-gate.md` |
| `fix/infra-tail` | `76e916b` | **CONFLICT** | `packaging/build-packages.sh`, `tools/build-manifest.py` |
| `fix/js-errors` | `5e550cd` | **CONFLICT** | `src/ui/apps/about.html`, `src/ui/apps/ai-assistant.html`, `src/ui/apps/calculator.html`, `src/ui/apps/compat.html`, `src/ui/apps/files.html`, `src/ui/apps/maintenance.html`, `src/ui/apps/notepad.html`, `src/ui/apps/photos.html`, `src/ui/apps/rescue.html`, `src/ui/apps/security.html`, `src/ui/apps/settings.html`, `src/ui/apps/setup.html`, `src/ui/apps/snip.html`, `src/ui/apps/store.html`, `src/ui/apps/taskmgr.html`, `src/ui/apps/updates.html`, `src/ui/apps/welcome.html`, `src/ui/desktop.html`, `src/ui/dock.html`, `src/ui/overlay.html`, `src/ui/taskview.html`, `src/ui/topbar.html` |
| `fix/runtime-hardening` | `a15b9f5` | **CONFLICT** | `src/bin/lumina-shell` |
| `fix/updates-review` | `d5325ff` | **CONFLICT** | `packaging/build-packages.sh`, `src/lib/lumina/updates.py`, `src/ui/apps/updates.html` |
| `fix/real-tests` | `04f2086` | CLEAN | `.github/workflows/ci.yml`, `build.sh`, `docs/security/UPDATE-AUTHENTICITY.md`, `tools/check-policies.py`, `tools/run-tests.sh`, `tools/test-api-integration.py`, `tools/verify-release.sh` |
| `fix/a11y` | `fe4a06f` | NO COMMITS AHEAD | — |
| `fix/api-auth` | `1327c82` | NO COMMITS AHEAD | — |
| `fix/api-docs` | `ca19a10` | NO COMMITS AHEAD | — |
| `fix/api-hardening` | `1327c82` | NO COMMITS AHEAD | — |
| `fix/arch-docs` | `67ff10b` | NO COMMITS AHEAD | — |
| `fix/asset-audit` | `ca19a10` | NO COMMITS AHEAD | — |
| `fix/boot-review` | `aa399f1` | NO COMMITS AHEAD | — |
| `fix/build-pool` | `acf8c6d` | NO COMMITS AHEAD | — |
| `fix/claims-crashes` | `a0e77d7` | NO COMMITS AHEAD | — |
| `fix/cli-audit` | `ca19a10` | NO COMMITS AHEAD | — |
| `fix/code-quality` | `ca19a10` | NO COMMITS AHEAD | — |
| `fix/docs-accuracy` | `ca19a10` | NO COMMITS AHEAD | — |
| `fix/error-shape` | `9754069` | NO COMMITS AHEAD | — |
| `fix/evidence-tooling` | `61d7df2` | NO COMMITS AHEAD | — |
| `fix/final-verify` | `0931ea4` | NO COMMITS AHEAD | — |
| `fix/gate-honesty` | `90fdf8b` | NO COMMITS AHEAD | — |
| `fix/installer-review` | `5861d1e` | NO COMMITS AHEAD | — |
| `fix/lib-modules` | `35eced7` | NO COMMITS AHEAD | — |
| `fix/memory` | `68ec1fb` | NO COMMITS AHEAD | — |
| `fix/ops-hardening` | `ccdbbef` | NO COMMITS AHEAD | — |
| `fix/packaging-review` | `5256fe1` | NO COMMITS AHEAD | — |
| `fix/release-notes` | `4446510` | NO COMMITS AHEAD | — |
| `fix/release-runbook` | `313f4e4` | NO COMMITS AHEAD | — |
| `fix/repo-polish` | `18ef483` | NO COMMITS AHEAD | — |
| `fix/reports-accuracy` | `e25edfb` | NO COMMITS AHEAD | — |
| `fix/rtl-i18n` | `1327c82` | NO COMMITS AHEAD | — |
| `fix/secrets-scan` | `ca19a10` | NO COMMITS AHEAD | — |
| `fix/security-docs` | `400186e` | NO COMMITS AHEAD | — |
| `fix/shell-perf` | `e0b35b8` | NO COMMITS AHEAD | — |
| `fix/system-overlay` | `aa399f1` | NO COMMITS AHEAD | — |
| `fix/test-audit` | `36b8dc6` | NO COMMITS AHEAD | — |
| `fix/ui-audit` | `d140f04` | NO COMMITS AHEAD | — |
| `fix/urdu-guide` | `23e0379` | NO COMMITS AHEAD | — |

`NO COMMITS AHEAD` means the branch head is already an ancestor of `1.1.1` at the snapshot (merged, or its worktree has not committed yet); there is nothing new to merge from it.

## Conflict details

### `fix/backup-review` (`e48aa29`) — `src/lib/lumina/backup.py` (17 hunks)

`1.1.1` already contains `fix/lib-modules` (`35eced7`, LUMI-89), which hardened
`src/lib/lumina/backup.py`; `fix/backup-review` also rewrites the same module.
The first hunk is `import stat as _st` (1.1.1) vs `import stat` (branch), and
the rest are overlapping edits in the backup/restore paths.
Suggested resolution: merge by hand keeping the `lib-modules` hardening plus
the backup-review changes, then run `tools/test-platform.py`.

### `fix/cross-review` (`13183df`) — 5 files

- `FINAL_SYSTEM_REPORT.md` (6 hunks) — 1.1.1 has newer test counts from
  `fix/reports-accuracy` (`e25edfb`) and `fix/final-verify`; the final 1.1.1
  tip is 1002 checks / 31 suites (`85ebdab`), and the branch carried older
  numbers (superseded).
- `docs/TECHNICAL-DELIVERABLES.md` (4 hunks) — 1.1.1 has `fix/arch-docs`
  (`67ff10b`) and `fix/reports-accuracy` updates; branch rewrites the same
  readiness/verification section.
- `release/evidence/README.md` (1 hunk) — 1.1.1 has `fix/evidence-tooling`
  (`61d7df2`) provenance section; branch rewrites the gate-evidence paragraph.
- `release/evidence/release-gate.json` (3 hunks) and `release-gate.md`
  (2 hunks) — generated files; both sides regenerated them (timestamps and
  HEAD SHA differ).

Suggested resolution: take 1.1.1's current numbers and fold in cross-review's
doc corrections, then regenerate the gate with
`python tools/release-gate.py --json release/evidence/release-gate.json --markdown release/evidence/release-gate.md`.

### `fix/infra-tail` (`76e916b`) — 2 files

- `packaging/build-packages.sh` (3 hunks) — 1.1.1 has `fix/packaging-review`
  (`5256fe1`), which rewrote `make_pkg`/`build_deb`; the branch hardens
  `build_deb` (atomic `.deb` temp file, `fakeroot` fallback, error capture).
- `tools/build-manifest.py` (1 hunk) — 1.1.1 writes the manifest with
  `open(args.out, "w")` and adds `pool`/`note` fields; the branch writes via
  `write_json_atomic(args.out, data)`.

Suggested resolution: keep `packaging-review`'s `make_pkg`/`build_deb`
structure and fold in the atomic build + `fakeroot` fallback; in
`build-manifest.py` keep the `pool`/`note` fields and write through
`write_json_atomic`.

### `fix/js-errors` (`5e550cd`) — 22 UI files

`1.1.1` already contains `fix/a11y` (`fe4a06f`) and `fix/ui-audit`
(`d140f04`), which rewrote the same UI pages; `fix/js-errors` adds
`try`/`catch` and error handling to the same handlers. Hunk counts:
`settings.html` 44, `taskmgr.html` 9, `maintenance.html` 7, `rescue.html` 7,
`files.html` 6, `overlay.html` 6, `store.html` 5, `notepad.html` 3,
`updates.html` 3, `welcome.html` 3, `ai-assistant.html` 2, `dock.html` 2,
`snip.html` 2, `topbar.html` 2, and 1 hunk each in `about.html`,
`calculator.html`, `compat.html`, `photos.html`, `security.html`,
`setup.html`, `desktop.html`, `taskview.html`.

Suggested resolution: rebase the branch onto `1.1.1` and re-apply the error
handling per page on top of the merged a11y/ui-audit code (do not drop the
a11y labels or ui-audit empty states).

### `fix/runtime-hardening` (`a15b9f5`) — `src/bin/lumina-shell` (2 hunks)

`1.1.1` already contains `fix/shell-perf` (`e0b35b8`), which changed API
startup to `_load_api()` followed by `_srv = api.serve(...)`; the branch uses
`self._api_srv = api.serve(...)`.
Suggested resolution: keep the lazy `_load_api()` from `shell-perf` and store
the server on `self._api_srv` (2-hunk manual merge).

### `fix/updates-review` (`d5325ff`) — 3 files

- `packaging/build-packages.sh` (1 hunk) — 1.1.1 has `fix/packaging-review`
  (`5256fe1`), which rewrote the `lumina-core` dependency list (adds `pkexec`,
  `xdg-utils`, `libglib2.0-bin`, `udisks2`); the branch installs
  `system/etc/apt/apt.conf.d/99lumina-security` and has the older dependency
  list.
- `src/lib/lumina/updates.py` (2 hunks) — 1.1.1 has `fix/lib-modules`
  (`35eced7`); the branch adds `--with-new-pkgs` to the `apt-get -s upgrade`
  simulation.
- `src/ui/apps/updates.html` (3 hunks) — 1.1.1 has `fix/ui-audit` (`d140f04`);
  the branch adds error handling around the install/backup flow.

Suggested resolution: keep `packaging-review`'s dependency list and add the
`99lumina-security` install lines; keep `lib-modules`' `updates.py` changes
plus `--with-new-pkgs`; merge `updates.html` error handling with the
`ui-audit` changes.

## Re-running the dry-run

```bash
cd E:/LuminaOS/Source/wt-merge-dryrun
git merge --ff-only 1.1.1
for b in $(git branch --format='%(refname:short)' | grep '^fix/' | grep -v '^fix/merge-dryrun$'); do
  if [ "$(git rev-list --count HEAD.."$b")" = "0" ]; then echo "NO COMMITS $b"; continue; fi
  if git merge --no-commit --no-ff "$b" >/dev/null 2>&1; then
    echo "CLEAN    $b $(git rev-parse --short "$b")"
  else
    echo "CONFLICT $b $(git rev-parse --short "$b"): $(git diff --name-only --diff-filter=U | tr '\n' ' ')"
  fi
  git merge --abort 2>/dev/null || git reset --hard HEAD >/dev/null
done
```

