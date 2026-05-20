#!/usr/bin/env python3
"""
Build multi-hop chains and needle-in-60 benchmarks from graph_edges_train.jsonl.

Reads:  data/contribute/graph_edges_train.jsonl
Writes: data/contribute/chains_train.jsonl
        data/contribute/needle_60_benchmark.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, DefaultDict, Dict, List

_REPO = Path(__file__).resolve().parents[2]
IN_PATH = _REPO / "data" / "contribute" / "graph_edges_train.jsonl"
CHAINS_OUT = _REPO / "data" / "contribute" / "chains_train.jsonl"
NEEDLE_OUT = _REPO / "data" / "contribute" / "needle_60_benchmark.jsonl"

# Simple composition hints (DKM §4.4 lite)
COMPOSE: Dict[str, Dict[str, str]] = {
    "supports": {"supports": "supports", "attacks": "attacks"},
    "attacks": {"supports": "attacks", "attacks": "attacks"},
    "depends_on": {"supports": "supports"},
    "expands_on": {"supports": "supports", "expands_on": "expands_on"},
}


def load_edges(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        raise SystemExit(f"Missing {path}; run validate_and_export.py first")
    out: List[Dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def build_chains(edges: List[Dict[str, Any]], max_chains: int) -> List[Dict[str, Any]]:
    by_seed: DefaultDict[str, List[Dict[str, Any]]] = defaultdict(list)
    for item in edges:
        sid = item.get("seed_claim_id") or ""
        if sid:
            by_seed[sid].append(item)

    chains: List[Dict[str, Any]] = []
    for seed_id, items in by_seed.items():
        if len(items) < 2:
            continue
        random.shuffle(items)
        for i in range(min(len(items) - 1, 3)):
            a, b = items[i], items[i + 1]
            rel_a = a["edges"][0]["relation"]
            rel_b = b["edges"][0]["relation"]
            composed = COMPOSE.get(rel_a, {}).get(rel_b)
            chains.append(
                {
                    "seed_claim_id": seed_id,
                    "hops": [
                        {
                            "proposition": a["nodes"][1]["concept"],
                            "relation_to_seed": rel_a,
                        },
                        {
                            "proposition": b["nodes"][1]["concept"],
                            "relation_to_seed": rel_b,
                        },
                    ],
                    "composed_relation": composed,
                }
            )
            if len(chains) >= max_chains:
                return chains
    return chains


def build_needles(
    edges: List[Dict[str, Any]], pool_size: int, needles: int
) -> List[Dict[str, Any]]:
    if len(edges) < pool_size:
        pool_size = len(edges)
    if pool_size < 10:
        return []

    benchmarks: List[Dict[str, Any]] = []
    for _ in range(needles):
        anchor = random.choice(edges)
        distractors = random.sample(
            [e for e in edges if e is not anchor],
            min(pool_size - 1, 59),
        )
        target_rel = anchor["edges"][0]["relation"]
        target_prop = anchor["nodes"][1]["concept"]
        pool = [
            {
                "id": f"d{i}",
                "text": d["nodes"][1]["concept"],
                "relation": d["edges"][0]["relation"],
            }
            for i, d in enumerate(distractors)
        ]
        pool.append(
            {
                "id": "target",
                "text": target_prop,
                "relation": target_rel,
            }
        )
        random.shuffle(pool)
        benchmarks.append(
            {
                "seed_claim_id": anchor.get("seed_claim_id"),
                "seed_claim_vi": anchor["nodes"][0]["concept"],
                "query_relation": target_rel,
                "target_proposition_vi": target_prop,
                "pool_size": len(pool),
                "candidates": pool,
            }
        )
    return benchmarks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=IN_PATH)
    parser.add_argument("--max-chains", type=int, default=5000)
    parser.add_argument("--needle-count", type=int, default=100)
    parser.add_argument("--needle-pool-size", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)
    edges = load_edges(args.input)
    chains = build_chains(edges, args.max_chains)
    needles = build_needles(edges, args.needle_pool_size, args.needle_count)

    CHAINS_OUT.parent.mkdir(parents=True, exist_ok=True)
    with CHAINS_OUT.open("w", encoding="utf-8") as handle:
        for c in chains:
            handle.write(json.dumps(c, ensure_ascii=False) + "\n")

    with NEEDLE_OUT.open("w", encoding="utf-8") as handle:
        for n in needles:
            handle.write(json.dumps(n, ensure_ascii=False) + "\n")

    print(f"edges={len(edges)} chains={len(chains)} needles={len(needles)}")
    print(f"Wrote {CHAINS_OUT} and {NEEDLE_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
