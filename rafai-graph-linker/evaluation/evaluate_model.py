#!/usr/bin/env python3
"""
Evaluate Rafai Graph Linker student model: JSON validity rate and edge F1 vs gold.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

_LINKER_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _LINKER_ROOT.parent
if str(_LINKER_ROOT) not in sys.path:
    sys.path.insert(0, str(_LINKER_ROOT))

from prompts import STUDENT_SYSTEM  # noqa: E402
from schema import Graph, parse_graph_json  # noqa: E402

DEFAULT_EVAL_FILE = _LINKER_ROOT / "data" / "synthetic_eval.jsonl"
DEFAULT_ADAPTER_DIR = _LINKER_ROOT / "models" / "rafai-graph-linker-adapter"


def load_env() -> None:
    for env_path in (_REPO_ROOT / ".env", _LINKER_ROOT / ".env"):
        if env_path.is_file():
            load_dotenv(env_path)
            return
    load_dotenv()


def strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    fence = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def load_eval_jsonl(path: Path) -> list[dict]:
    records: list[dict] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def messages_to_gold_graph(messages: list[dict]) -> Graph:
    for msg in reversed(messages):
        if msg.get("role") == "assistant":
            return parse_graph_json(strip_json_fences(str(msg["content"])))
    raise ValueError("No assistant message in gold record")


def user_content_from_messages(messages: list[dict]) -> str:
    for msg in messages:
        if msg.get("role") == "user":
            return str(msg["content"])
    raise ValueError("No user message in record")


def edges_to_multiset(graph: Graph) -> list[tuple[str, str, str]]:
    return [(e.source, e.target, e.relation) for e in graph.edges]


def exact_edge_f1(
    gold_edges: list[tuple[str, str, str]],
    pred_edges: list[tuple[str, str, str]],
) -> dict[str, float]:
    gold_set = set(gold_edges)
    pred_set = set(pred_edges)
    if not gold_set and not pred_set:
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    tp = len(gold_set & pred_set)
    precision = tp / len(pred_set) if pred_set else 0.0
    recall = tp / len(gold_set) if gold_set else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def run_inference(model, tokenizer, user_text: str, max_new_tokens: int) -> str:
    messages = [
        {"role": "system", "content": STUDENT_SYSTEM},
        {"role": "user", "content": user_text},
    ]
    prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )
    inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
    outputs = model.generate(
        **inputs,
        max_new_tokens=max_new_tokens,
        temperature=0.1,
        do_sample=False,
        pad_token_id=tokenizer.eos_token_id,
    )
    generated = tokenizer.decode(outputs[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True)
    return generated.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Rafai Graph Linker")
    parser.add_argument("--eval-file", type=Path, default=DEFAULT_EVAL_FILE)
    parser.add_argument("--adapter-dir", type=Path, default=DEFAULT_ADAPTER_DIR)
    parser.add_argument("--max-new-tokens", type=int, default=2048)
    parser.add_argument("--report-out", type=Path, default=None)
    args = parser.parse_args()

    load_env()

    if not args.eval_file.is_file():
        print(f"Eval file not found: {args.eval_file}", file=sys.stderr)
        return 1

    model_id = os.getenv("STUDENT_MODEL_ID", "Qwen/Qwen2.5-7B-Instruct").strip()

    try:
        from unsloth import FastLanguageModel
    except ImportError as exc:
        print(f"Missing dependency: {exc}", file=sys.stderr)
        return 1

    print(f"Loading model {model_id} with adapter {args.adapter_dir}")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=model_id,
        max_seq_length=4096,
        load_in_4bit=True,
        dtype=None,
    )

    if args.adapter_dir.is_dir():
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, str(args.adapter_dir))
    else:
        print(f"Warning: adapter not found at {args.adapter_dir}; evaluating base model only.", file=sys.stderr)

    FastLanguageModel.for_inference(model)

    records = load_eval_jsonl(args.eval_file)
    valid_json = 0
    valid_graph = 0
    exact_f1_scores: list[float] = []
    rejection_gold = 0
    rejection_correct = 0
    per_sample: list[dict] = []

    for idx, record in enumerate(records):
        messages = record["messages"]
        user_text = user_content_from_messages(messages)
        gold = messages_to_gold_graph(messages)
        gold_edges = edges_to_multiset(gold)
        gold_is_rejection = gold.is_rejection
        if gold_is_rejection:
            rejection_gold += 1

        raw = run_inference(model, tokenizer, user_text, args.max_new_tokens)
        sample_report: dict = {
            "index": idx,
            "raw_preview": raw[:500],
            "gold_is_rejection": gold_is_rejection,
        }

        try:
            json.loads(strip_json_fences(raw))
            valid_json += 1
            pred = parse_graph_json(
                strip_json_fences(raw),
                expect_rejection=gold_is_rejection,
            )
            valid_graph += 1
            sample_report["pred_is_rejection"] = pred.is_rejection
            if gold_is_rejection:
                if pred.is_rejection:
                    rejection_correct += 1
                sample_report["rejection_ok"] = pred.is_rejection
            else:
                pred_edges = edges_to_multiset(pred)
                edge_metrics = exact_edge_f1(gold_edges, pred_edges)
                exact_f1_scores.append(edge_metrics["f1"])
                sample_report["edge_metrics"] = edge_metrics
                sample_report["gold_edge_count"] = len(gold_edges)
                sample_report["pred_edge_count"] = len(pred_edges)
        except Exception as exc:
            sample_report["error"] = str(exc)

        per_sample.append(sample_report)

    n = len(records)
    report = {
        "n_samples": n,
        "json_validity_rate": valid_json / n if n else 0.0,
        "graph_validity_rate": valid_graph / n if n else 0.0,
        "edge_f1_mean": sum(exact_f1_scores) / len(exact_f1_scores) if exact_f1_scores else 0.0,
        "edge_f1_scores": exact_f1_scores,
        "rejection_accuracy": (
            rejection_correct / rejection_gold if rejection_gold else None
        ),
        "rejection_gold_count": rejection_gold,
        "per_sample": per_sample,
        "pilot_warning": "Eval set is small (typically 1 held-out seed); treat metrics as pilot only.",
    }

    print(json.dumps(report, indent=2, ensure_ascii=False))

    if args.report_out:
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Report written to {args.report_out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
