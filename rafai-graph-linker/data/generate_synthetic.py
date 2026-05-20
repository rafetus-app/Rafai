#!/usr/bin/env python3
"""
Generate synthetic ChatML training data via OpenRouter (Teacher model).

Reads seed living notes, calls Teacher, validates with Pydantic Graph schema,
writes Hugging Face messages JSONL for distillation.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

from openai import OpenAI

# Parent package: rafai-graph-linker/
_LINKER_ROOT = Path(__file__).resolve().parents[1]
if str(_LINKER_ROOT) not in sys.path:
    sys.path.insert(0, str(_LINKER_ROOT))

from openrouter_util import build_openrouter_client, get_teacher_model  # noqa: E402
from prompts import (  # noqa: E402
    STUDENT_SYSTEM,
    TEACHER_SYSTEM,
    TEACHER_USER_TEMPLATE,
    skill_hint_for_target,
)
from graph_budget import budget_prompt_line, compute_budget  # noqa: E402
from schema import Graph, parse_graph_json  # noqa: E402

DEFAULT_SEEDS = _LINKER_ROOT / "data" / "seed_ideas.json"
DEFAULT_CANONICAL_SEEDS = _LINKER_ROOT / "data" / "seed_ideas_canonical.json"
DEFAULT_TRAIN_OUT = _LINKER_ROOT / "data" / "synthetic_train.jsonl"
DEFAULT_EVAL_OUT = _LINKER_ROOT / "data" / "synthetic_eval.jsonl"


def strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    fence = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def call_teacher(
    client: OpenAI,
    *,
    model: str,
    user_content: str,
    temperature: float,
    max_retries: int,
) -> str:
    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": TEACHER_SYSTEM},
                    {"role": "user", "content": user_content},
                ],
                temperature=temperature,
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("Empty completion from Teacher")
            return content.strip()
        except Exception as exc:
            last_error = exc
            wait = min(60.0, 2**attempt)
            print(
                f"Teacher API attempt {attempt + 1}/{max_retries} failed: {exc}; retry in {wait:.1f}s",
                file=sys.stderr,
            )
            time.sleep(wait)
    raise RuntimeError(f"Teacher API failed after {max_retries} retries") from last_error


def build_chatml_record(*, user_text: str, graph: Graph) -> dict:
    return {
        "messages": [
            {"role": "system", "content": STUDENT_SYSTEM},
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": graph.to_assistant_json()},
        ]
    }


def process_seed(
    client: OpenAI,
    seed: dict,
    *,
    model: str,
    temperature: float,
    max_retries: int,
    api_retries: int,
) -> dict | None:
    seed_id = str(seed.get("id", "unknown"))
    domain = str(seed.get("domain", "general"))
    text = str(seed.get("text", "")).strip()
    if not text:
        print(f"Skip seed {seed_id}: empty text", file=sys.stderr)
        return None

    note_lineage = seed.get("note_lineage")
    if note_lineage:
        note_lineage_hint = f", note_lineage={note_lineage} (use as anchor node id for edges from this note)"
    else:
        note_lineage_hint = ""

    complexity = str(seed.get("complexity", "standard"))
    skill_target = str(seed.get("skill_target", "General graph extraction"))
    expect_rejection = bool(seed.get("expect_rejection", False))
    skill_hint = skill_hint_for_target(skill_target)
    if expect_rejection:
        budget_line = "(rejection note — return empty nodes and edges after _thinking_process)"
    else:
        budget = compute_budget(text, complexity)
        budget_line = budget_prompt_line(budget)

    user_prompt = TEACHER_USER_TEMPLATE.format(
        seed_id=seed_id,
        domain=domain,
        complexity=complexity,
        skill_target=skill_target,
        skill_hint=skill_hint,
        budget_line=budget_line,
        expect_rejection=str(expect_rejection).lower(),
        text=text,
        note_lineage_hint=note_lineage_hint,
    )

    for attempt in range(max_retries):
        raw = call_teacher(
            client,
            model=model,
            user_content=user_prompt,
            temperature=temperature,
            max_retries=api_retries,
        )
        try:
            graph = parse_graph_json(
                strip_json_fences(raw),
                source_text=text,
                complexity=complexity,
                auto_prune=not expect_rejection,
                expect_rejection=expect_rejection,
            )
            record = build_chatml_record(user_text=text, graph=graph)
            meta: dict = {
                "seed_id": seed_id,
                "domain": domain,
                "complexity": complexity,
                "expect_rejection": expect_rejection,
                "graph_nodes": len(graph.nodes),
                "graph_edges": len(graph.edges),
            }
            if not expect_rejection:
                meta["budget_target_nodes"] = budget.target_nodes
            record["_meta"] = meta
            return record
        except Exception as exc:
            print(
                f"Seed {seed_id} validation attempt {attempt + 1}/{max_retries} failed: {exc}",
                file=sys.stderr,
            )
            time.sleep(0.5)

    print(f"Dropped seed {seed_id}: could not produce valid graph", file=sys.stderr)
    return None


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for rec in records:
            out = {k: v for k, v in rec.items() if not k.startswith("_")}
            handle.write(json.dumps(out, ensure_ascii=False) + "\n")


def load_seeds(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise ValueError("seed_ideas.json must be a JSON array")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic PKG ChatML JSONL via OpenRouter")
    parser.add_argument(
        "--seeds",
        type=Path,
        default=DEFAULT_SEEDS,
        help="Seed file (default seed_ideas.json; use seed_ideas_canonical.json for smoke)",
    )
    parser.add_argument("--train-out", type=Path, default=DEFAULT_TRAIN_OUT)
    parser.add_argument("--eval-out", type=Path, default=DEFAULT_EVAL_OUT)
    parser.add_argument(
        "--eval-seed-id",
        default="ai_tech_monopoly_boss_001",
        help="Seed id held out for evaluation JSONL",
    )
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--validation-retries", type=int, default=3)
    parser.add_argument("--api-retries", type=int, default=4)
    parser.add_argument("--sleep", type=float, default=0.5, help="Pause between seeds (seconds)")
    args = parser.parse_args()

    try:
        client = build_openrouter_client()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    model = get_teacher_model()

    seeds = load_seeds(args.seeds)
    train_records: list[dict] = []
    eval_records: list[dict] = []

    for seed in seeds:
        seed_id = str(seed.get("id", ""))
        record = process_seed(
            client,
            seed,
            model=model,
            temperature=args.temperature,
            max_retries=args.validation_retries,
            api_retries=args.api_retries,
        )
        if record is None:
            continue
        if seed_id == args.eval_seed_id:
            eval_records.append(record)
        else:
            train_records.append(record)
        if args.sleep > 0:
            time.sleep(args.sleep)

    if not train_records:
        print("No training records produced.", file=sys.stderr)
        return 1

    write_jsonl(args.train_out, train_records)
    print(f"Wrote {len(train_records)} training samples → {args.train_out}")

    if eval_records:
        write_jsonl(args.eval_out, eval_records)
        print(f"Wrote {len(eval_records)} eval samples → {args.eval_out}")
    else:
        print(
            f"Warning: no eval sample for seed_id={args.eval_seed_id!r}; eval file not written.",
            file=sys.stderr,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
