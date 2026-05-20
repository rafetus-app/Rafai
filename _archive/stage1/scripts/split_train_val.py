#!/usr/bin/env python3
"""Chia JSONL (bất kỳ dòng JSON) thành train / val theo tỷ lệ, có seed."""

from __future__ import annotations

import argparse
import random
import sys


def main() -> int:
    p = argparse.ArgumentParser(description="Split JSONL into train and val shards")
    p.add_argument("--input", "-i", required=True)
    p.add_argument("--train", required=True, help="Output train JSONL path")
    p.add_argument("--val", required=True, help="Output val JSONL path")
    p.add_argument("--val-ratio", type=float, default=0.1, help="Fraction for val (default 0.1)")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    lines = [ln for ln in open(args.input, encoding="utf-8") if ln.strip()]
    n = len(lines)
    if n == 0:
        print("Input rỗng.", file=sys.stderr)
        return 1

    rng = random.Random(args.seed)
    rng.shuffle(lines)

    if n == 1:
        train_lines, val_lines = lines, []
    else:
        n_val = max(1, round(n * args.val_ratio)) if n >= 10 else max(1, n // 5)
        n_val = min(n_val, n - 1)
        val_lines = lines[:n_val]
        train_lines = lines[n_val:]

    if not train_lines and val_lines:
        train_lines, val_lines = val_lines[:-1], val_lines[-1:]

    with open(args.train, "w", encoding="utf-8") as ft:
        ft.writelines(ln if ln.endswith("\n") else ln + "\n" for ln in train_lines)
    with open(args.val, "w", encoding="utf-8") as fv:
        fv.writelines(ln if ln.endswith("\n") else ln + "\n" for ln in val_lines)

    print(
        f"Tổng {n} → train {len(train_lines)}, val {len(val_lines)}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
