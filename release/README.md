# LuminaOS 1.1 release kit

This directory contains the release-readiness material for LuminaOS 1.1 “Aurora”.

| File | Purpose |
|---|---|
| `RELEASE_NOTES.md` | User-facing summary of changes and known limitations |
| `RELEASE_CHECKLIST.md` | Go/no-go checklist, including guest-only acceptance items |
| `QA_MATRIX.md` | Test-case matrix with current source/guest status |
| `BUILD_AND_ACCEPTANCE.md` | Linux build, checksum, VM and in-guest validation commands |
| `RELEASE_STATUS.md` | Current release status and environment blockers |
| `ARTIFACT_MANIFEST.md` | Expected build artifacts and recorded source-package checksums |
| `SIGNOFF_TEMPLATE.md` | Final release approval record |
| `EVIDENCE_SCHEMA.md` | Evidence record format, check IDs and how the release gate reads evidence |
| `evidence/schema/lumina-evidence.schema.json` | JSON Schema for evidence records |
| `evidence/records/` | Validated evidence records consumed by `tools/release-gate.py` |

## Current status

Source implementation and automated validation are complete (648 checks across 23 suites; 6 versioned `.deb` packages built on Debian 13). The ISO build and all guest acceptance items are still pending: no ISO has been built or booted from this tree yet. See `RELEASE_STATUS.md` for the current status and required next steps.

The release gate (`tools/release-gate.py`) reads evidence records from `release/evidence/records/` (format documented in `EVIDENCE_SCHEMA.md`). Record evidence with `python3 tools/evidence.py record ...`, validate with `python3 tools/evidence.py validate`, then re-run the gate. Do not mark the release complete until `RELEASE_CHECKLIST.md` is finished and `SIGNOFF_TEMPLATE.md` is approved.
