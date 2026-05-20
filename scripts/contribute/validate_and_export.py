#!/usr/bin/env python3
"""
Fetch contribute submissions from Supabase, run rule validation, export JSONL for Rafai training.

Optional: set OPENROUTER_API_KEY for LLM relation judge on pending rows.

Outputs (under data/contribute/):
  submissions_export.jsonl
  graph_edges_train.jsonl
  fail_claims.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

_REPO = Path(__file__).resolve().parents[2]
OUT_DIR = _REPO / "data" / "contribute"

RELATION_TO_GRAPH = {
    "attacks": "contradicts",
    "prerequisite_of": "depends_on",
    "elaborates": "expands_on",
    "instantiates": "illustrates",
    "instance_of": "illustrates",
}


def load_dotenv() -> None:
    env_path = _REPO / ".env"
    if not env_path.is_file():
        return
    try:
        from dotenv import load_dotenv as _load

        _load(env_path, override=False)
    except ImportError:
        pass


def supabase_get(table: str, select: str, key: str, url: str) -> List[Dict[str, Any]]:
    import urllib.parse

    q = urllib.parse.urlencode({"select": select})
    endpoint = f"{url.rstrip('/')}/rest/v1/{table}?{q}"
    req = urllib.request.Request(
        endpoint,
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def patch_validation(
    url: str, key: str, submission_id: str, status: str, reason: str
) -> None:
    endpoint = f"{url.rstrip('/')}/rest/v1/contribute_submissions?id=eq.{submission_id}"
    body = json.dumps(
        {"validation_status": status, "validation_reason": reason}
    ).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        method="PATCH",
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
    )
    with urllib.request.urlopen(req, timeout=60):
        pass


def rule_validate(seed_vi: str, proposition: str) -> tuple[str, str]:
    prop = proposition.strip()
    if len(prop) < 20:
        return "fail", "too_short"
    if prop.lower() == seed_vi.strip().lower():
        return "fail", "copies_seed"
    if re.sub(r"\s+", "", prop.lower()) == re.sub(r"\s+", "", seed_vi.strip().lower()):
        return "fail", "copies_seed_normalized"
    return "pass", "rule_check_ok"


def llm_validate(
    seed_vi: str, proposition: str, relation: str, api_key: str
) -> tuple[str, str]:
    try:
        from openai import OpenAI
    except ImportError:
        return "pending", "openai_not_installed"

    client = OpenAI(
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        api_key=api_key,
    )
    model = os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")
    prompt = (
        f"Seed claim (VI): {seed_vi}\n"
        f"Relation: {relation}\n"
        f"User proposition (VI): {proposition}\n\n"
        "Does the proposition correctly instantiate this relation toward the seed? "
        'Reply JSON only: {"pass": true|false, "reason": "..."}'
    )
    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    data = json.loads(raw)
    ok = bool(data.get("pass"))
    return ("pass" if ok else "fail"), str(data.get("reason", "llm_judge"))


def graph_relation(key: str) -> str:
    return RELATION_TO_GRAPH.get(key, key if key != "custom" else "questions")


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--use-llm", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    url = os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL", "")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key:
        print("Missing Supabase env", file=sys.stderr)
        return 1

    select = (
        "id,chosen_relation,custom_relation_label,user_proposition_vi,rationale_vi,"
        "validation_status,validation_reason,created_at,"
        "contribute_claims(stt,claim_en,claim_vi,category,source)"
    )
    rows = supabase_get("contribute_submissions", select, key, url)
    if args.limit > 0:
        rows = rows[: args.limit]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    export_path = OUT_DIR / "submissions_export.jsonl"
    graph_path = OUT_DIR / "graph_edges_train.jsonl"
    fail_path = OUT_DIR / "fail_claims.jsonl"

    or_key = os.getenv("OPENROUTER_API_KEY", "").strip()

    with (
        export_path.open("w", encoding="utf-8") as export_f,
        graph_path.open("w", encoding="utf-8") as graph_f,
        fail_path.open("w", encoding="utf-8") as fail_f,
    ):
        for row in rows:
            claim = row.get("contribute_claims") or {}
            seed_vi = claim.get("claim_vi") or ""
            prop = row.get("user_proposition_vi") or ""
            status = row.get("validation_status") or "pending"
            reason = row.get("validation_reason") or ""

            if status == "pending":
                status, reason = rule_validate(seed_vi, prop)
                if status == "pass" and args.use_llm and or_key:
                    status, reason = llm_validate(
                        seed_vi, prop, row.get("chosen_relation", ""), or_key
                    )
                patch_validation(url, key, row["id"], status, reason)
                row["validation_status"] = status
                row["validation_reason"] = reason

            export_f.write(json.dumps(row, ensure_ascii=False) + "\n")

            rel = graph_relation(row.get("chosen_relation", ""))
            if status == "fail":
                fail_f.write(
                    json.dumps(
                        {
                            "submission_id": row["id"],
                            "stt": claim.get("stt"),
                            "seed_claim_vi": seed_vi,
                            "user_proposition_vi": prop,
                            "relation": rel,
                            "reason": reason,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                continue

            if status != "pass":
                continue

            user_id = f"user_{str(row['id']).replace('-', '')[:12]}"
            graph_f.write(
                json.dumps(
                    {
                        "seed_claim_id": claim.get("stt"),
                        "seed_claim_en": claim.get("claim_en"),
                        "seed_claim_vi": seed_vi,
                        "category": claim.get("category"),
                        "source": claim.get("source"),
                        "nodes": [
                            {"id": "seed", "concept": seed_vi},
                            {"id": user_id, "concept": prop},
                        ],
                        "edges": [
                            {
                                "source": user_id,
                                "target": "seed",
                                "relation": rel,
                                "rationale": row.get("rationale_vi")
                                or row.get("custom_relation_label"),
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    print(f"Wrote {export_path}, {graph_path}, {fail_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
