# ADR-008-settings-management — Atomic settings with reversible revisions

Status: Accepted (2026-12-23)

## Original problem
Corrupt or overwritten `settings.json` could leave the desktop unusable with no
recovery path, and the UI could not distinguish saved from effective values.

## Options considered
1. Plain overwrite and manual file editing.
2. Atomic writes with fsync, corrupt-file backup, a 20-entry reversible
   revision history, plus requested/saved/effective state reporting.

## Decision
Option 2. `write_json()` writes atomically (0600, fsync, os.replace);
`get_settings()` moves a corrupt file aside to `.corrupt-<ts>` (rename) and
returns defaults; `set_settings()` records a reversible revision in
`settings-revisions.json`; `/api/settings/state` reports requested/saved/effective
values.

## Reasons
Master Plan section 51 stage 3 and section 34.2: distinguish requested, saved
and effective values, never fake success.

## Disadvantages
Small extra disk writes per setting change (bounded to 20 revisions).

## Evidence
`src/lib/lumina/api.py`, `src/ui/apps/settings.html` (Backup → Settings
history), `tools/test-stage3.py`, `tools/test-performance.py`.

## Reconsider when
A transactional settings service (e.g. dconf with versioned snapshots) is
adopted and tested for rollback.
