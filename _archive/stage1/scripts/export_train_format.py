#!/usr/bin/env python3
"""
Map JSONL Rafai sang định dạng Alpaca-like cho fine-tune:
mỗi dòng: {"instruction", "input", "output"}

Ưu tiên output: --output-field nếu có trong record, rồi output_rafetus,
output_gold (verify stage1), output, output_logic.
"""

from __future__ import annotations

import argparse
import json
import sys


def pick_output(record: dict, preferred: str) -> str:
    if preferred and preferred in record and record[preferred]:
        return str(record[preferred])
    for key in ("output_rafetus", "output_gold", "output", "output_logic"):
        v = record.get(key)
        if v:
            return str(v)
    return ""


def main() -> int:
    p = argparse.ArgumentParser(description="Export Alpaca-like JSONL for training")
    p.add_argument("--input", "-i", required=True)
    p.add_argument("--output", "-o", required=True)
    p.add_argument(
        "--output-field",
        default="",
        help="Tên trường ưu tiên làm nhãn (mặc định rỗng = thứ tự fallback)",
    )
    args = p.parse_args()

    n = 0
    with open(args.input, encoding="utf-8") as inp, open(
        args.output, "w", encoding="utf-8"
    ) as out:
        for line in inp:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            label = pick_output(rec, args.output_field)
            row = {
                "instruction": rec.get("instruction", ""),
                "input": rec.get("input", ""),
                "output": label,
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1

    print(f"Đã xuất {n} mẫu → {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
