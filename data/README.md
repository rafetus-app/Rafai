# Claims dataset (merged + Vietnamese)

| File | Description |
|------|-------------|
| `claims_merged.csv` | 144,146 rows: `stt`, `source`, `category`, `claim`, `claim-vi` |
| `claims_merged_manifest.json` | Source provenance for the merge |

Regenerate English-only merge: `make claims-merge` (see root `Makefile`).

Checkpoint for incremental translation (not in git): `claims_merged.vi_checkpoint.jsonl`.
