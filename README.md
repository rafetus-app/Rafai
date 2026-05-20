# Rafai — Graph Linker (Model Distillation)

Rafai trains a compact **Student** model to extract **Personal Knowledge Graphs (PKG)** from living notes and reflections, distilling graph-reasoning behavior from a **Teacher** on [OpenRouter](https://openrouter.ai/).

- **Student:** `Qwen/Qwen2.5-7B-Instruct` (4-bit LoRA via [Unsloth](https://github.com/unslothai/unsloth))
- **Teacher:** e.g. `anthropic/claude-3.5-sonnet` via OpenAI-compatible API
- **Output:** strict JSON graph with six relation types and **hyper-relations** (one source → multiple targets with different relation labels)
- **Input (production):** Rafetus wiki-links `[[Title @relation:… @lineage:UUID]]` inside living notes — trained via `style: native` seeds

Methodology aligns with the Rafetus Method — see [docs/rafetus-protocol-for-training.md](docs/rafetus-protocol-for-training.md) and [docs/graph-linker-spec.md](docs/graph-linker-spec.md).

## Quick start

```bash
cp .env.example .env
# Edit .env — set OPENROUTER_API_KEY

make setup              # Mac: data pipeline only (pydantic, openai)
# On GPU server after clone: make setup-train   # Unsloth + torch (CUDA)

# 1) Smoke test — 5 canonical seeds (CoT + rejection), verify pipeline
make smoke-local          # Pydantic + seeds only (free)
make smoke                # + OpenRouter Teacher on 4 seeds (scalable N-ary)
make smoke-generate       # full smoke JSONL → synthetic_smoke_*.jsonl

# 2) Expand seeds — clones 4 master archetypes via skill_target (explicit / implicit / chaotic / N-ary)
make expand-seeds         # default 100 new seeds → seed_ideas.json (SEED_EXPAND_COUNT=100)

# 3) Production graph extraction (strong Teacher) + train
make generate             # uses seed_ideas.json (NOT just 3 clones)
make train                # GPU required (CUDA)
make eval
```

Recommended production data path: `make pipeline-data` (= `expand-seeds` + `generate`).

Full train chain: `make pipeline` (= `generate` + `train` + `eval`).

## Repository layout

```
Rafai/
├── docs/                    # Rafetus Method + graph-linker spec
├── rafai-graph-linker/       # Distillation package (data, training, evaluation)
├── _archive/stage1/         # Legacy Wikipedia / Alpaca / LLaMA-Factory pipeline
├── Makefile
└── .env.example
```

## Relation taxonomy (English, graph JSON)

| Relation | Role |
|----------|------|
| `supports` | Strengthens / backs another concept |
| `contradicts` | Opposes or tensions with another |
| `expands_on` | Elaborates or adds detail |
| `illustrates` | Example or instantiation |
| `depends_on` | Prerequisite for understanding target |
| `questions` | Raises doubt or critical inquiry |

Legacy Stage-1 Vietnamese enums (`ung_ho`, `phan_bien`, …) map to these labels — see [docs/graph-linker-spec.md](docs/graph-linker-spec.md).

## Requirements

- **Generate / expand (Mac):** Python 3.9+, `make setup` → `requirements.txt` only
- **Train / eval (GPU):** Python 3.10–3.12, `make setup-train` → `requirements-train.txt`, NVIDIA CUDA ~16GB+ VRAM for 7B 4-bit LoRA

## Archive

The previous Stage-1 pipeline (Wikipedia semantic diff, HF verify, Alpaca + LLaMA-Factory) lives under [`_archive/stage1/`](_archive/stage1/) for reference.
