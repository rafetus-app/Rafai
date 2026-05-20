#!/usr/bin/env python3
"""
Trộn nhiều file JSONL theo tỷ lệ (weight), shuffle có seed.

Ví dụ:
  python3 scripts/merge_jsonl.py -o data/train_mix.jsonl \\
    --part data/wice.jsonl:0.2 --part data/scifact.jsonl:0.2 \\
    --part data/fever.jsonl:0.2 --part data/rafai_golden_dataset.jsonl:0.4 \\
    --total-limit 10000 --seed 42
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path


def read_all_lines(path: Path, max_lines: int) -> list[str]:
    out: list[str] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s:
                out.append(s)
            if len(out) >= max_lines:
                break
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="Merge JSONL with weights + shuffle")
    p.add_argument("--out", "-o", required=True)
    p.add_argument("--part", action="append", required=True, metavar="PATH:WEIGHT")
    p.add_argument("--total-limit", type=int, required=True, help="Tổng số dòng đầu ra")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--read-cap",
        type=int,
        default=500_000,
        help="Mỗi file đọc tối đa bấy nhiêu dòng (an toàn cho file lớn)",
    )
    args = p.parse_args()

    parsed: list[tuple[Path, float]] = []
    for spec in args.part:
        if ":" not in spec:
            print(f"Sai --part: {spec}", file=sys.stderr)
            return 2
        ps, ws = spec.rsplit(":", 1)
        parsed.append((Path(ps), float(ws)))
    s = sum(w for _, w in parsed)
    if s <= 0:
        return 2
    wnorm = [(p, w / s) for p, w in parsed]

    quotas = [max(0, int(args.total_limit * w)) for _, w in wnorm]
    gap = args.total_limit - sum(quotas)
    for i in range(abs(gap)):
        idx = i % len(quotas)
        if gap > 0:
            quotas[idx] += 1
        else:
            if quotas[idx] > 0:
                quotas[idx] -= 1

    picked: list[str] = []
    for (path, _), q in zip(wnorm, quotas):
        if q == 0:
            continue
        if not path.is_file():
            print(f"Thiếu file: {path}", file=sys.stderr)
            return 1
        pool = read_all_lines(path, max(args.read_cap, q))
        if len(pool) < q:
            print(
                f"Cảnh báo: {path} chỉ có {len(pool)} dòng, cần {q}",
                file=sys.stderr,
            )
        rng = random.Random(args.seed + hash(str(path)) % 997)
        if len(pool) <= q:
            chosen = pool[:]
        else:
            chosen = rng.sample(pool, q)
        picked.extend(chosen)

    rng = random.Random(args.seed)
    rng.shuffle(picked)
    if len(picked) > args.total_limit:
        picked = picked[: args.total_limit]

    outp = Path(args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    with outp.open("w", encoding="utf-8") as f:
        for ln in picked:
            f.write(ln + "\n")

    print(f"Ghi {len(picked)} dòng → {outp}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
