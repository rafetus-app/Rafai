# DPO Roadmap — Rafai Graph Linker (Stage 2)

Stage 1 trains the Student (Qwen2.5-7B) with **SFT** on Teacher-approved graphs, including **Embedded CoT** (`_thinking_process`) and **Negative Rejection** (empty `nodes` / `edges`).

Stage 2 adds **Direct Preference Optimization (DPO)** when Rafetus users correct the model in production.

## Signal sources in Rafetus

| User action | Preference label |
|-------------|------------------|
| Delete a wrong edge (❌) | Rejected graph vs corrected graph |
| Change relation color (e.g. 🔴 → 🔵) | Rejected edge label vs user label |
| Accept graph as-is | Positive only (no pair yet) |

## Pair format (JSONL)

Each row is one living note with two assistant completions:

```json
{
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "<living note text>"}
  ],
  "chosen": "{\"_thinking_process\":\"...\",\"nodes\":[...],\"edges\":[...]}",
  "rejected": "{\"_thinking_process\":\"...\",\"nodes\":[...],\"edges\":[...]}"
}
```

- **chosen**: user-edited or validated graph (ground truth).
- **rejected**: model output before correction (same note).
- Both must validate via `schema.parse_graph_json` (rejection pairs use `expect_rejection` when applicable).

## Pipeline (planned)

1. Export corrections from Rafetus API / local event log → `data/feedback/raw/`
2. `training/prepare_dpo_pairs.py` → `data/dpo_train.jsonl`
3. TRL `DPOTrainer` (or ORPO) on top of SFT adapter `models/rafai-graph-linker-adapter`
4. Eval: `rejection_accuracy` + edge F1 on held-out seeds

## Why after SFT

SFT teaches *what* a good graph looks like. DPO teaches *preference*: which mistakes users actually reject, and why the chosen graph is better — critical for reducing hallucinated edges on noisy notes.
