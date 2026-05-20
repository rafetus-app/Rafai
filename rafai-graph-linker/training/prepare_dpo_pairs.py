#!/usr/bin/env python3
"""
Build DPO JSONL from Rafetus user correction events (stub / offline prep).

Input events (JSONL), one object per line:
  {"note_text": "...", "model_output": "{...json...}", "user_output": "{...json...}"}

Output: HuggingFace-style preference rows with chosen / rejected assistant strings.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_LINKER_ROOT = Path(__file__).resolve().parents[1]
if str(_LINKER_ROOT) not in sys.path:
    sys.path.insert(0, str(_LINKER_ROOT))

from prompts import STUDENT_SYSTEM  # noqa: E402
from schema import Graph, parse_graph_json  # noqa: E402


def normalize_graph_json(raw: str, *, expect_rejection: bool = False) -> str:
    graph = parse_graph_json(raw.strip(), expect_rejection=expect_rejection)
    return graph.to_assistant_json()


def event_to_dpo_row(event: dict) -> dict | None:
    note = str(event.get("note_text", "")).strip()
    rejected_raw = str(event.get("model_output", "")).strip()
    chosen_raw = str(event.get("user_output", "")).strip()
    if not note or not rejected_raw or not chosen_raw:
        return None

    chosen_graph = Graph.model_validate_json(chosen_raw)
    rejected_graph = Graph.model_validate_json(rejected_raw)
    expect_rejection = chosen_graph.is_rejection

    chosen = normalize_graph_json(chosen_raw, expect_rejection=expect_rejection)
    rejected = normalize_graph_json(rejected_raw, expect_rejection=expect_rejection)

    if chosen == rejected:
        return None

    return {
        "messages": [
            {"role": "system", "content": STUDENT_SYSTEM},
            {"role": "user", "content": note},
        ],
        "chosen": chosen,
        "rejected": rejected,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare DPO pairs from correction events")
    parser.add_argument("--events", type=Path, required=True, help="JSONL correction events")
    parser.add_argument("--out", type=Path, required=True, help="Output DPO JSONL")
    args = parser.parse_args()

    if not args.events.is_file():
        print(f"Events file not found: {args.events}", file=sys.stderr)
        return 1

    rows: list[dict] = []
    with args.events.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                row = event_to_dpo_row(event)
                if row:
                    rows.append(row)
            except Exception as exc:
                print(f"Skip line {line_no}: {exc}", file=sys.stderr)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"Wrote {len(rows)} DPO pairs → {args.out}")
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
