# Evidence records

Put schema-valid `lumina-evidence` JSON records here (one file per validation
run or measurement). The release gate reads every `*.json` file in this
directory, validates it, checks freshness against git and verifies artifact
hashes.

- Format and check IDs: [`../../EVIDENCE_SCHEMA.md`](../../EVIDENCE_SCHEMA.md)
- JSON Schema: [`../schema/lumina-evidence.schema.json`](../schema/lumina-evidence.schema.json)
- Build-time → current-history revision map: [`../COMMIT-MAP.md`](../COMMIT-MAP.md)
- Write a record: `python3 tools/evidence.py record --id <slug> --result "A-01=pass:detail" ...`
- Validate all records: `python3 tools/evidence.py validate` (warns when a
  recorded `gitRevision` is not reachable in the current history)
- Re-run the gate: `python3 tools/release-gate.py --json release/evidence/release-gate.json --markdown release/evidence/release-gate.md`

Keep `source.gitRevision` as the build-time hash (from the ISO manifest) and
add `source.gitRevisionCurrent` with the same tree's hash in the current
history when the build-time commit was rewritten out of history (see
`../COMMIT-MAP.md`). The gate's own output (`release-gate.json` /
`release-gate.md`) is not evidence and is rejected as an artifact.

Only record checks that were actually exercised. Use `inconclusive` when a run
cannot prove the requirement and `fail` when it did not hold.
