# rafai-graph-linker

Model distillation pipeline: Teacher (OpenRouter) → synthetic PKG JSON → Student (Qwen2.5-7B + Unsloth LoRA).

## Layout

- `schema.py` / `prompts.py` — shared graph schema and prompts
- `data/seed_ideas.json` — seed living notes (Vietnamese, hyper-relation stress tests)
- `data/generate_synthetic.py` — Teacher data generation → `synthetic_train.jsonl` / `synthetic_eval.jsonl`
- `training/train_unsloth.py` — SFT with masked loss on assistant JSON only
- `evaluation/evaluate_model.py` — JSON validity + edge F1
- `models/rafai-graph-linker-adapter/` — LoRA output (gitignored)

## Quick start

From repo root (with `.env` containing `OPENROUTER_API_KEY`):

```bash
make setup                    # data deps (Mac OK)
# make setup-train            # GPU only: Unsloth + torch
make smoke-local              # pipeline wiring (free)
make smoke                      # + Teacher on 3 canonical seeds
make expand-seeds               # diversify seed_ideas.json (cheap model)
make generate                   # Teacher graphs (strong model)
make train                      # requires CUDA GPU
make eval
```

| Script | Role |
|--------|------|
| `data/seed_ideas_canonical.json` | 3 smoke / reference seeds |
| `data/expand_seeds.py` | Seed Expander → `seed_ideas.json` |
| `data/smoke_test.py` | Leak test (Pydantic + optional API) |
| `data/generate_synthetic.py` | Teacher → ChatML JSONL |

See [docs/graph-linker-spec.md](../docs/graph-linker-spec.md) and [docs/rafetus-protocol-for-training.md](../docs/rafetus-protocol-for-training.md).
