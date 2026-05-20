# Rafai Graph Linker — Specification

Distillation target for **Personal Knowledge Graph (PKG)** extraction from living notes and reflections (Rafetus Learning OS / Rafai).

## Relation taxonomy

Six system relations (JSON `edge.relation` values):

| English (graph JSON) | Rafetus `Quan_he_T` | Meaning |
|----------------------|---------------------|---------|
| `supports` | `ung_ho` | Strengthens or backs another concept |
| `contradicts` | `phan_bien` | Opposes, weakens, or tensions |
| `expands_on` | `bo_sung` | Elaboration / extension |
| `illustrates` | `minh_hoa` | Example or instantiation |
| `depends_on` | `phu_thuoc` | Prerequisite dependency |
| `questions` | `nghi_van` | Critical doubt or inquiry |

See also [rafetus-protocol-for-training.md](rafetus-protocol-for-training.md) for the original six-field prose label format used in Stage 1.

## Scalable N-ary networks (variable size — NOT fixed at 6 nodes)

Graph size **scales with note density**: a short note may yield ~4 nodes; a seminar note 20–40+; hard caps via env prevent runaway JSON.

| Mechanism | Role |
|-----------|------|
| [`graph_budget.py`](../rafai-graph-linker/graph_budget.py) | Computes min/target/max nodes & edges from word count + wiki-link count |
| [`graph_prune.py`](../rafai-graph-linker/graph_prune.py) | If Teacher overshoots, keeps wiki-link nodes + highest-degree edges under cap |
| `SCALABLE_N_ARY_RULE` in [`prompts.py`](../rafai-graph-linker/prompts.py) | Cross-edges between **any** node pair; no pure star; no invented filler |

Seed `complexity` tiers: `standard` | `dense` | `scale_medium` | `scale_large` (more links + longer text → larger budget).

Env caps (defaults): `GRAPH_MAX_NODES=64`, `GRAPH_MAX_EDGES=128`, hard max 100/200.

Reference example (6 nodes only): [`data/gold/tech_monopoly_6node.json`](../rafai-graph-linker/data/gold/tech_monopoly_6node.json) — illustrative, not a global target.

## Hyper-relation

In one annotation context, a **single source node** may emit **multiple edges** to **different targets** with **different relation types** (e.g. `supports` + `contradicts` + `depends_on` from the same concept).

Representation: normal `edges[]` list — no special edge type. Validation requires at least one `source` with ≥2 outgoing edges.

Example (AI in education):

```
ai_in_education --supports--> faster_information_access
ai_in_education --contradicts--> critical_thinking_atrophy
ai_in_education --depends_on--> student_self_directed_learning
```

## Rafetus native wiki-links (app parity)

Living notes in Rafetus Learning OS may contain:

```text
[[Node Title @relation:contradicts @lineage:feec4413-01cf-47e6-9533-1743f9d3bd76]]
```

Training seeds **must** include this syntax (`style: native`) so the Student model (Qwen) is not surprised at production inference.

| Mechanism | Behavior |
|-----------|----------|
| **UUID mapping** | `@lineage` UUID becomes `node.id` verbatim — backend maps to DB without alias resolution |
| **Explicit edges** | `@relation` becomes `edge.relation` for that target node |
| **Implicit mining** | Surrounding prose still yields extra hyper-relations not yet tagged |
| **Note anchor** | Optional seed field `note_lineage` = UUID of the host note (edge `source`) |

Parser: [`rafai-graph-linker/rafetus_wikilink.py`](../rafai-graph-linker/rafetus_wikilink.py). Prompt rules: [`prompts.py`](../rafai-graph-linker/prompts.py) (`RAFETUS_WIKILINK_RULES`).

## JSON schema

```json
{
  "nodes": [{"id": "uuid-or-snake_case", "concept": "label", "type": "claim|note|..."}],
  "edges": [{"source": "id", "target": "id", "relation": "supports|...", "rationale": "..."}]
}
```

- `id`: **lineage UUID or `uuid-slug`** when from `@lineage`; `snake_case` for `extracted_concept` / `reflection`.
- `type`: `reflection`, `linked_note`, `extracted_concept`, …

Implemented in [`rafai-graph-linker/schema.py`](../rafai-graph-linker/schema.py) (Pydantic v2).

## Training format (ChatML)

Each JSONL line:

```json
{
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "<living note text>"},
    {"role": "assistant", "content": "<Graph JSON string, no markdown>"}
  ]
}
```

SFT uses **masked loss** on the assistant turn only (`DataCollatorForCompletionOnlyLM`, Qwen response template `` <|im_start|>assistant\n ``).

## Seed files

| File | Purpose |
|------|---------|
| `data/seed_ideas_canonical.json` | 3 **native** (wiki-link) pilot seeds — **smoke test** |
| `data/seed_ideas.json` | Working set: canonical + expanded seeds for `make generate` |

Each seed: `id`, `domain`, `style`, `text`, optional `note_lineage` (host note UUID).

**Styles:**

| `style` | Content |
|---------|---------|
| `native` | Wiki-links + prose; may use explicit stance words (scholar tone) |
| `implicit_sarcasm` | Wiki-links + irony/sarcasm; **no** explicit stance keywords in prose |
| `chaotic_genz` | Wiki-links inside messy, jumpy student voice |
| `explicit` | Prose with stance keywords, **no** wiki-links |
| `implicit` | Prose only, relations inferred, **no** wiki-links |

**`skill_target`:** meta-tag on each seed so `make expand-seeds` clones the right cognitive skill (explicit / implicit / robustness / N-ary).

**Do not** run `make generate` at scale on only the 3 canonical seeds — **data monoculture**. Run `make expand-seeds` first.

## Diversity matrix (Seed Expander)

1. **Domain diversity** — programming, literature, arts, psychology, law, medicine, …
2. **Style diversity** — `native` (wiki-links) + `explicit` + `implicit` prose

Cheap model (`OPENROUTER_SEED_MODEL`, e.g. `openai/gpt-4o-mini`) writes raw notes; strong Teacher (`OPENROUTER_MODEL`, e.g. Claude 3.5 Sonnet) extracts graphs.

## Environment variables

| Variable | Purpose |
|----------|---------|
| `OPENROUTER_API_KEY` | OpenRouter API key |
| `OPENROUTER_MODEL` | **Teacher** — graph extraction (`make generate`) |
| `OPENROUTER_SEED_MODEL` | **Seed Expander** — `make expand-seeds` (default `openai/gpt-4o-mini`) |
| `OPENROUTER_BASE_URL` | Default `https://openrouter.ai/api/v1` |
| `STUDENT_MODEL_ID` | Default `Qwen/Qwen2.5-7B-Instruct` |

Makefile: `SEED_EXPAND_COUNT`, `SEED_EXPAND_BATCH`, `SEED_EXPAND_NATIVE_RATIO`, `SEED_EXPAND_IMPLICIT_RATIO`.

## Makefile targets

| Target | Action |
|--------|--------|
| `make setup` | Install dependencies |
| `make smoke-local` | Pydantic + canonical seeds (no API) |
| `make smoke` | + Teacher API on 3 canonical seeds |
| `make smoke-generate` | Teacher → `synthetic_smoke_*.jsonl` |
| `make expand-seeds-dry` | Validate canonical seeds only |
| `make expand-seeds` | Cheap model → `seed_ideas.json` |
| `make seeds-reset-canonical` | Reset `seed_ideas.json` to 3 canonical |
| `make generate` | Teacher graphs from `seed_ideas.json` |
| `make pipeline-data` | `expand-seeds` → `generate` |
| `make train` / `make eval` | Unsloth SFT / metrics |
| `make pipeline` | generate → train → eval |

## Evaluation metrics

- **JSON validity rate:** parseable JSON / total eval samples
- **Graph validity rate:** passes Pydantic `Graph` + hyper-relation rules
- **Edge F1:** exact set match on `(source, target, relation)` tuples vs gold

Pilot eval uses one held-out seed (`cong_nghe_ai_giao_duc_001` by default); expand `seed_ideas.json` before trusting aggregate scores.
