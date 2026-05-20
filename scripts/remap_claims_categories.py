#!/usr/bin/env python3
"""Remap category column in claims_merged.csv from source → unified taxonomy (no re-download)."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT / "scripts" / "hf") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts" / "hf"))

from merge_claims_datasets import (  # noqa: E402
    CATEGORY_TAXONOMY,
    OUTPUT_FIELDS,
    category_for_source,
)

DEFAULT_CSV = _REPO_ROOT / "data" / "claims_merged.csv"
OPTIONAL_VI = "claim-vi"


def main() -> int:
    parser = argparse.ArgumentParser(description="Remap claims_merged.csv categories by source")
    parser.add_argument("--input", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--output", type=Path, default=None, help="Default: overwrite --input")
    args = parser.parse_args()

    out_path = args.output or args.input
    if not args.input.is_file():
        print(f"Not found: {args.input}", file=sys.stderr)
        return 1

    with args.input.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    if "source" not in fieldnames:
        print("Missing column: source", file=sys.stderr)
        return 1

    out_fields = ["stt", "source", "category", "claim"]
    if OPTIONAL_VI in fieldnames:
        out_fields.append(OPTIONAL_VI)

    unknown_sources: set[str] = set()
    by_category: dict[str, int] = {}

    for row in rows:
        src = str(row.get("source", "")).strip()
        try:
            row["category"] = category_for_source(src)
        except ValueError:
            unknown_sources.add(src)
        by_category[row["category"]] = by_category.get(row["category"], 0) + 1

    if unknown_sources:
        print(f"Unknown sources (skipped mapping): {sorted(unknown_sources)}", file=sys.stderr)
        return 1

    tmp = out_path.with_suffix(".csv.tmp")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=out_fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in out_fields})

    tmp.replace(out_path)
    print(f"Wrote {len(rows)} rows → {out_path}", file=sys.stderr)
    print("rows_per_category:", file=sys.stderr)
    for cat, n in sorted(by_category.items(), key=lambda x: -x[1]):
        print(f"  {cat}: {n}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
