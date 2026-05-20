#!/usr/bin/env python3
"""
Expand seed_ideas.json using a cheap OpenRouter model (Seed Expander).

Reads canonical smoke-test seeds as quality references, generates diverse living notes,
merges with canonical (never dropped), writes seed_ideas.json for `make generate`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

_LINKER_ROOT = Path(__file__).resolve().parents[1]
if str(_LINKER_ROOT) not in sys.path:
    sys.path.insert(0, str(_LINKER_ROOT))

from openrouter_util import build_openrouter_client, get_seed_expander_model  # noqa: E402
from prompts import SEED_EXPANDER_SYSTEM, SEED_EXPANDER_USER_TEMPLATE  # noqa: E402
from seed_schema import SeedIdea, validate_seeds_list  # noqa: E402

DEFAULT_CANONICAL = _LINKER_ROOT / "data" / "seed_ideas_canonical.json"
DEFAULT_OUT = _LINKER_ROOT / "data" / "seed_ideas.json"

DOMAIN_ROTATION = [
    "programming",
    "literature",
    "visual_arts",
    "psychology",
    "philosophy",
    "law",
    "medicine",
    "history",
    "physics",
    "business",
    "design",
    "linguistics",
    "sociology",
    "environmental_science",
    "mathematics",
    "music",
    "politics",
    "engineering",
    "biology",
    "chemistry",
    "architecture",
    "anthropology",
    "education_policy",
    "data_science",
    "ethics",
]


def strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    fence = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def load_json_array(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array")
    return data


def call_expander(
    client,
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
                    {"role": "system", "content": SEED_EXPANDER_SYSTEM},
                    {"role": "user", "content": user_content},
                ],
                temperature=temperature,
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("Empty completion from Seed Expander")
            return content.strip()
        except Exception as exc:
            last_error = exc
            wait = min(45.0, 2**attempt)
            print(
                f"Expander API attempt {attempt + 1}/{max_retries} failed: {exc}; retry in {wait:.1f}s",
                file=sys.stderr,
            )
            time.sleep(wait)
    raise RuntimeError(f"Seed Expander failed after {max_retries} retries") from last_error


def parse_seed_batch(raw: str) -> list[SeedIdea]:
    payload = json.loads(strip_json_fences(raw))
    if isinstance(payload, dict) and "seeds" in payload:
        payload = payload["seeds"]
    if not isinstance(payload, list):
        raise ValueError("Expander output must be a JSON array of seed objects")
    return validate_seeds_list(payload)


def domain_hints_for_batch(batch_index: int, batch_size: int) -> str:
    start = (batch_index * batch_size) % len(DOMAIN_ROTATION)
    chunk = DOMAIN_ROTATION[start : start + min(5, len(DOMAIN_ROTATION))]
    if len(chunk) < 3:
        chunk = DOMAIN_ROTATION[:5]
    return ", ".join(chunk)


def merge_seeds(canonical: list[SeedIdea], generated: list[SeedIdea]) -> list[dict]:
    by_id: dict[str, dict] = {}
    for seed in canonical:
        by_id[seed.id] = seed.model_dump()
    for seed in generated:
        if seed.id not in by_id:
            by_id[seed.id] = seed.model_dump()
    canonical_ids = {s.id for s in canonical}
    ordered: list[dict] = [by_id[sid] for sid in by_id if sid in canonical_ids]
    for sid, row in by_id.items():
        if sid not in canonical_ids:
            ordered.append(row)
    return ordered


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Expand seed_ideas.json with diverse living notes (cheap OpenRouter model)"
    )
    parser.add_argument("--canonical", type=Path, default=DEFAULT_CANONICAL)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--count",
        type=int,
        default=100,
        help="Number of NEW seeds to generate (excluding canonical)",
    )
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument(
        "--native-ratio",
        type=float,
        default=0.5,
        help="Target fraction of native (wiki-link) seeds among generated",
    )
    parser.add_argument("--implicit-ratio", type=float, default=0.25, help="Target implicit (prose-only) fraction")
    parser.add_argument("--dense-ratio", type=float, default=0.2, help="Target dense (multi cross-edge) seeds")
    parser.add_argument("--scale-medium-ratio", type=float, default=0.1, help="Target scale_medium seeds")
    parser.add_argument("--scale-large-ratio", type=float, default=0.05, help="Target scale_large stress seeds")
    parser.add_argument(
        "--noise-ratio",
        type=float,
        default=0.15,
        help="Target noise_rambling (Negative Rejection) fraction among generated",
    )
    parser.add_argument("--temperature", type=float, default=0.85)
    parser.add_argument("--api-retries", type=int, default=4)
    parser.add_argument("--sleep", type=float, default=0.3)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate canonical only, do not call API",
    )
    args = parser.parse_args()

    canonical_raw = load_json_array(args.canonical)
    canonical = validate_seeds_list(canonical_raw)
    print(f"Loaded {len(canonical)} canonical seeds from {args.canonical}")

    if args.dry_run:
        print("Dry run OK — canonical seeds valid.")
        return 0

    if args.count < 1:
        print("--count must be >= 1", file=sys.stderr)
        return 1

    try:
        client = build_openrouter_client()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    model = get_seed_expander_model()
    print(f"Seed Expander model: {model}")

    collected: list[SeedIdea] = []
    used_ids = {s.id for s in canonical}
    batch_index = 0

    while len(collected) < args.count:
        need = min(args.batch_size, args.count - len(collected))
        native_pct = int(args.native_ratio * 100)
        implicit_pct = int(args.implicit_ratio * 100)
        dense_pct = int(args.dense_ratio * 100)
        scale_med_pct = int(args.scale_medium_ratio * 100)
        scale_large_pct = int(args.scale_large_ratio * 100)
        noise_pct = int(args.noise_ratio * 100)
        user_prompt = SEED_EXPANDER_USER_TEMPLATE.format(
            canonical_json=json.dumps(
                [s.model_dump() for s in canonical],
                ensure_ascii=False,
                indent=2,
            ),
            used_ids=", ".join(sorted(used_ids)) or "(none)",
            batch_size=need,
            native_ratio_pct=native_pct,
            dense_ratio_pct=dense_pct,
            scale_medium_ratio_pct=scale_med_pct,
            scale_large_ratio_pct=scale_large_pct,
            implicit_ratio_pct=implicit_pct,
            noise_ratio_pct=noise_pct,
            domain_hints=domain_hints_for_batch(batch_index, need),
        )

        try:
            raw = call_expander(
                client,
                model=model,
                user_content=user_prompt,
                temperature=args.temperature,
                max_retries=args.api_retries,
            )
            batch = parse_seed_batch(raw)
        except Exception as exc:
            print(f"Batch {batch_index} parse failed: {exc}", file=sys.stderr)
            batch_index += 1
            time.sleep(1.0)
            continue

        added = 0
        for seed in batch:
            if seed.id in used_ids:
                print(f"Skip duplicate id: {seed.id}", file=sys.stderr)
                continue
            collected.append(seed)
            used_ids.add(seed.id)
            added += 1
            if len(collected) >= args.count:
                break

        print(
            f"Batch {batch_index}: received {len(batch)}, added {added}, "
            f"total new={len(collected)}/{args.count}"
        )
        batch_index += 1
        if args.sleep > 0:
            time.sleep(args.sleep)

    merged = merge_seeds(canonical, collected)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        json.dump(merged, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    dense_n = sum(1 for row in merged if row.get("complexity") in ("dense", "n_ary_boss"))
    scale_med_n = sum(1 for row in merged if row.get("complexity") == "scale_medium")
    scale_large_n = sum(1 for row in merged if row.get("complexity") == "scale_large")
    native_n = sum(1 for row in merged if row.get("style") == "native")
    explicit_n = sum(1 for row in merged if row.get("style") == "explicit")
    implicit_n = sum(1 for row in merged if row.get("style") == "implicit")
    domains = len({row.get("domain") for row in merged})
    wikilink_n = sum(1 for row in merged if "[[" in str(row.get("text", "")) and "@lineage:" in str(row.get("text", "")))
    noise_n = sum(1 for row in merged if row.get("style") == "noise_rambling")

    print(f"Wrote {len(merged)} seeds → {args.out}")
    print(
        f"Stats: canonical={len(canonical)}, generated={len(collected)}, "
        f"native={native_n}, dense={dense_n}, scale_medium={scale_med_n}, scale_large={scale_large_n}, "
        f"explicit={explicit_n}, implicit={implicit_n}, noise_rambling={noise_n}, "
        f"with_wikilinks={wikilink_n}, unique_domains={domains}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
