#!/usr/bin/env python3
"""
Upsert Rafai claims_merged.csv (with claim-vi) into Supabase contribute_claims.

Requires env:
  SUPABASE_URL (or NEXT_PUBLIC_SUPABASE_URL)
  SUPABASE_SERVICE_ROLE_KEY

Does not touch GCP translation jobs.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

_REPO = Path(__file__).resolve().parents[2]
DEFAULT_CSV = _REPO / "data" / "claims_merged.csv"
DEFAULT_CHECKPOINT = _REPO / "data" / "claims_merged.vi_checkpoint.jsonl"
FIELD_VI = "claim-vi"
BATCH = 500


def load_dotenv() -> None:
    env_path = _REPO / ".env"
    if not env_path.is_file():
        return
    try:
        from dotenv import load_dotenv as _load

        _load(env_path, override=True)
    except ImportError:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            os.environ[k.strip()] = v.strip().strip('"').strip("'")


def supabase_config() -> tuple[str, str]:
    url = os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL", "")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key:
        raise SystemExit(
            "Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in .env"
        )
    return url.rstrip("/"), key


def load_vi_checkpoint(path: Path) -> dict[str, str]:
    """stt -> claim-vi from JSONL checkpoint (GCP translation progress)."""
    if not path.is_file():
        return {}
    out: dict[str, str] = {}
    import json

    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            stt = str(row.get("stt", "")).strip()
            vi = (row.get(FIELD_VI) or row.get("claim_vi") or "").strip()
            if stt and vi:
                out[stt] = vi
    return out


def read_rows(
    csv_path: Path,
    checkpoint_path: Path | None,
    min_complete: float,
) -> list[dict[str, str]]:
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    if not rows:
        return []

    vi_map = load_vi_checkpoint(checkpoint_path) if checkpoint_path else {}
    merged: list[dict[str, str]] = []
    for row in rows:
        stt = str(row.get("stt", "")).strip()
        vi = (row.get(FIELD_VI) or "").strip() or vi_map.get(stt, "")
        if not vi:
            continue
        merged.append({**row, FIELD_VI: vi})

    if not merged and not vi_map:
        raise SystemExit(f"No rows with {FIELD_VI}. Provide --checkpoint or wait for translation.")

    if not merged and vi_map:
        by_stt = {str(r.get("stt", "")).strip(): r for r in rows}
        for stt, vi in vi_map.items():
            base = by_stt.get(stt)
            if base:
                merged.append({**base, FIELD_VI: vi})

    ratio = len(merged) / len(rows) if rows else 0
    if min_complete > 0 and ratio < min_complete:
        raise SystemExit(
            f"Only {ratio:.1%} rows have {FIELD_VI}; need >= {min_complete:.0%}. "
            "Wait for translation or lower --min-complete."
        )
    return merged


def upsert_batch(url: str, key: str, records: List[Dict[str, Any]], dry_run: bool) -> None:
    if dry_run:
        print(f"  [dry-run] would upsert {len(records)} rows")
        return
    import urllib.request
    import json

    endpoint = f"{url}/rest/v1/contribute_claims?on_conflict=stt"
    body = json.dumps(records).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        if resp.status not in (200, 201):
            raise RuntimeError(f"upsert failed: {resp.status} {resp.read()}")


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Sync claims to Supabase contribute_claims")
    parser.add_argument("--input", type=Path, default=DEFAULT_CSV)
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=DEFAULT_CHECKPOINT,
        help="JSONL checkpoint with stt + claim-vi",
    )
    parser.add_argument("--no-checkpoint", action="store_true")
    parser.add_argument("--min-complete", type=float, default=0.0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"Missing {args.input}", file=sys.stderr)
        return 1

    url, key = supabase_config()
    ckpt = None if args.no_checkpoint else args.checkpoint
    rows = read_rows(args.input, ckpt, args.min_complete)
    if args.limit > 0:
        rows = rows[: args.limit]

    records = []
    for row in rows:
        stt = str(row.get("stt", "")).strip()
        claim_en = (row.get("claim") or "").strip()
        claim_vi = (row.get(FIELD_VI) or "").strip()
        if not stt or not claim_en or not claim_vi:
            continue
        records.append(
            {
                "stt": stt,
                "source": row.get("source") or None,
                "category": row.get("category") or None,
                "claim_en": claim_en,
                "claim_vi": claim_vi,
                "is_active": True,
            }
        )

    print(f"Upserting {len(records)} claims to contribute_claims …")
    for start in range(0, len(records), BATCH):
        upsert_batch(url, key, records[start : start + BATCH], args.dry_run)
        print(f"  {min(start + BATCH, len(records))}/{len(records)}")

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
