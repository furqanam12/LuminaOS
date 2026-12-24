# Evidence records

Put schema-valid `lumina-evidence` JSON records here (one file per validation
run or measurement). The release gate reads every `*.json` file in this
directory, validates it, checks freshness against git and verifies artifact
hashes.

- Format and check IDs: [`../../EVIDENCE_SCHEMA.md`](../../EVIDENCE_SCHEMA.md)
- JSON Schema: [`../schema/lumina-evidence.schema.json`](../schema/lumina-evidence.schema.json)
- Write a record: `python3 tools/evidence.py record --id <slug> --result "A-01=pass:detail" ...`
- Validate all records: `python3 tools/evidence.py validate`
- Re-run the gate: `python3 tools/release-gate.py --json release/evidence/release-gate.json --markdown release/evidence/release-gate.md`

Only record checks that were actually exercised. Use `inconclusive` when a run
cannot prove the requirement and `fail` when it did not hold.
