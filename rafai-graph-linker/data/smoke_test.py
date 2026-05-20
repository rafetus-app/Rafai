#!/usr/bin/env python3
"""
Smoke test: verify pipeline wiring without a full production dataset run.

Checks:
  1) Canonical seeds JSON + SeedIdea validation
  2) Pydantic Graph schema (valid + intentional failures, CoT + rejection)
  3) Optional OpenRouter Teacher call on canonical seeds (live API)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_LINKER_ROOT = Path(__file__).resolve().parents[1]
if str(_LINKER_ROOT) not in sys.path:
    sys.path.insert(0, str(_LINKER_ROOT))

from openrouter_util import build_openrouter_client, get_teacher_model  # noqa: E402
from rafetus_wikilink import parse_wikilinks  # noqa: E402
from graph_budget import compute_budget  # noqa: E402
from schema import Graph, parse_graph_json  # noqa: E402
from seed_schema import validate_seeds_list  # noqa: E402

DEFAULT_CANONICAL = _LINKER_ROOT / "data" / "seed_ideas_canonical.json"
BOSS_GOLD = _LINKER_ROOT / "data" / "gold" / "tech_monopoly_6node.json"
REJECTION_GOLD = _LINKER_ROOT / "data" / "gold" / "rejection_empty.json"

_THINKING = (
    "Văn bản có hai luận điểm đối lập; cần ít nhất hai node và hai cạnh có căn cứ trong prose."
)


def test_graph_schema() -> list[str]:
    errors: list[str] = []
    valid = f"""
    {{"_thinking_process":"{_THINKING}","nodes":[
      {{"id":"a","concept":"AI edu","type":"theme"}},
      {{"id":"b","concept":"access","type":"claim"}},
      {{"id":"c","concept":"critical think","type":"claim"}}
    ],"edges":[
      {{"source":"a","target":"b","relation":"supports"}},
      {{"source":"a","target":"c","relation":"contradicts"}}
    ]}}
    """
    try:
        g = parse_graph_json(valid)
        if len(g.edges) < 2:
            errors.append("valid graph should have >= 2 edges")
        if not g.thinking_process.strip():
            errors.append("valid graph must include _thinking_process")
    except Exception as exc:
        errors.append(f"valid graph rejected: {exc}")

    rejection = """
    {"_thinking_process":"Chỉ là nhật ký thời tiết và đồ ăn, không có luận điểm tri thức nào đáng trích xuất graph.","nodes":[],"edges":[]}
    """
    try:
        g = parse_graph_json(rejection, expect_rejection=True)
        if not g.is_rejection:
            errors.append("rejection graph should be empty")
    except Exception as exc:
        errors.append(f"rejection graph rejected: {exc}")

    hallucinated_on_noise = f"""
    {{"_thinking_process":"{_THINKING}","nodes":[
      {{"id":"rain","concept":"rain","type":"mood"}},
      {{"id":"chicken","concept":"chicken rice","type":"food"}}
    ],"edges":[{{"source":"rain","target":"chicken","relation":"contradicts"}}]}}
    """
    try:
        parse_graph_json(hallucinated_on_noise, expect_rejection=True)
        errors.append("expected hallucinated graph on rejection note to fail")
    except Exception:
        pass

    missing_cot = """
    {"nodes":[
      {"id":"a","concept":"x","type":"theme"},
      {"id":"b","concept":"y","type":"claim"},
      {"id":"c","concept":"z","type":"claim"}
    ],"edges":[
      {"source":"a","target":"b","relation":"supports"},
      {"source":"a","target":"c","relation":"contradicts"}
    ]}
    """
    try:
        parse_graph_json(missing_cot)
        errors.append("expected missing _thinking_process to fail")
    except Exception:
        pass

    invalid_no_hyper = f"""
    {{"_thinking_process":"{_THINKING}","nodes":[
      {{"id":"a","concept":"x","type":"theme"}},
      {{"id":"b","concept":"y","type":"claim"}}
    ],"edges":[{{"source":"a","target":"b","relation":"supports"}}]}}
    """
    try:
        parse_graph_json(invalid_no_hyper)
        errors.append("expected hyper-relation validation to fail")
    except Exception:
        pass

    invalid_relation = f"""
    {{"_thinking_process":"{_THINKING}","nodes":[
      {{"id":"a","concept":"x","type":"theme"}},
      {{"id":"b","concept":"y","type":"claim"}},
      {{"id":"c","concept":"z","type":"claim"}}
    ],"edges":[
      {{"source":"a","target":"b","relation":"supports"}},
      {{"source":"a","target":"c","relation":"ung_ho"}}
    ]}}
    """
    try:
        parse_graph_json(invalid_relation)
        errors.append("expected invalid relation label to fail")
    except Exception:
        pass

    uuid_graph = f"""
    {{"_thinking_process":"{_THINKING}","nodes":[
      {{"id":"b1c2d3e4-f5a6-4789-b012-3456789abcde","concept":"Rate hike policy","type":"note"}},
      {{"id":"feec4413-01cf-47e6-9533-1743f9d3bd76","concept":"SME growth","type":"claim"}},
      {{"id":"a11b22c3-44de-4f5a-b6c7-d8e9f0a1b2c3","concept":"Taylor rule","type":"theme"}},
      {{"id":"99999999-8888-4777-9666-555555555555","concept":"CPI literacy","type":"skill"}}
    ],"edges":[
      {{"source":"b1c2d3e4-f5a6-4789-b012-3456789abcde","target":"feec4413-01cf-47e6-9533-1743f9d3bd76","relation":"contradicts"}},
      {{"source":"b1c2d3e4-f5a6-4789-b012-3456789abcde","target":"a11b22c3-44de-4f5a-b6c7-d8e9f0a1b2c3","relation":"illustrates"}},
      {{"source":"b1c2d3e4-f5a6-4789-b012-3456789abcde","target":"99999999-8888-4777-9666-555555555555","relation":"depends_on"}}
    ]}}
    """
    try:
        parse_graph_json(uuid_graph)
    except Exception as exc:
        errors.append(f"UUID node graph rejected: {exc}")

    return errors


def test_gold_graph(path: Path, *, min_nodes: int = 4) -> list[str]:
    errors: list[str] = []
    if not path.is_file():
        return [f"gold file missing: {path}"]
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    graph_json = json.dumps(payload["graph"], ensure_ascii=False)
    try:
        graph = Graph.model_validate_json(graph_json)
        if not graph.thinking_process.strip():
            errors.append(f"{path.name}: missing _thinking_process")
        if graph.is_rejection:
            return errors
        if len(graph.nodes) < min_nodes:
            errors.append(f"reference gold too small: {len(graph.nodes)} nodes")
        if not all(e.rationale for e in graph.edges):
            errors.append(f"{path.name}: edges must include rationale")
    except Exception as exc:
        errors.append(f"gold graph invalid ({path.name}): {exc}")
    return errors


def test_wikilink_parser(seeds: list) -> list[str]:
    errors: list[str] = []
    for seed in seeds:
        if seed.style != "native":
            continue
        links = parse_wikilinks(seed.text)
        if not links:
            errors.append(f"native seed {seed.id}: no wiki-links parsed")
        for link in links:
            if link.relation not in (
                "supports",
                "contradicts",
                "expands_on",
                "illustrates",
                "depends_on",
                "questions",
            ):
                errors.append(f"seed {seed.id}: bad relation {link.relation}")
    return errors


def test_scalable_budget() -> list[str]:
    errors: list[str] = []
    short = "Tôi [[A @relation:supports @lineage:uuid-a]] và [[B @relation:contradicts @lineage:uuid-b]] trong đoạn ngắn."
    long_budget = compute_budget(short * 40, "scale_large")
    if long_budget.max_nodes < 10:
        errors.append("scale_large budget should allow many nodes for long dense text")
    if long_budget.target_nodes <= compute_budget(short, "standard").target_nodes:
        errors.append("longer/denser text should increase target node budget")
    return errors


def test_canonical_seeds(path: Path) -> tuple[list, list[str]]:
    errors: list[str] = []
    with path.open(encoding="utf-8") as handle:
        raw = json.load(handle)
    try:
        seeds = validate_seeds_list(raw)
    except Exception as exc:
        return [], [f"canonical seeds invalid: {exc}"]
    if len(seeds) < 5:
        errors.append(f"expected at least 5 canonical seeds (incl. noise rejection), got {len(seeds)}")
    required_styles = {"native", "implicit_sarcasm", "chaotic_genz", "noise_rambling"}
    found_styles = {s.style for s in seeds}
    missing_styles = required_styles - found_styles
    if missing_styles:
        errors.append(f"missing canonical styles: {sorted(missing_styles)}")

    if not any(s.complexity == "scale_large" for s in seeds):
        errors.append("missing scale_large (N-ary master) seed in canonical set")

    if not any(s.expect_rejection for s in seeds):
        errors.append("missing expect_rejection seed (noise_rambling)")

    for s in seeds:
        if not getattr(s, "skill_target", "").strip():
            errors.append(f"seed {s.id} missing skill_target")

    return seeds, errors


def test_openrouter_teacher(seeds: list, *, limit: int) -> list[str]:
    errors: list[str] = []
    try:
        client = build_openrouter_client()
    except RuntimeError as exc:
        return [f"OpenRouter skipped: {exc}"]

    _data_dir = Path(__file__).resolve().parent
    if str(_data_dir) not in sys.path:
        sys.path.insert(0, str(_data_dir))
    import generate_synthetic as gen  # noqa: WPS433

    process_seed = gen.process_seed
    strip_json_fences = gen.strip_json_fences

    model = get_teacher_model()
    print(f"Live Teacher smoke ({limit} seed(s)) model={model}")

    for seed in seeds[:limit]:
        record = process_seed(
            client,
            seed.model_dump(),
            model=model,
            temperature=0.2,
            max_retries=2,
            api_retries=3,
        )
        if record is None:
            errors.append(f"Teacher failed for seed id={seed.id}")
            continue
        assistant = next(m["content"] for m in record["messages"] if m["role"] == "assistant")
        try:
            graph = parse_graph_json(
                strip_json_fences(assistant),
                source_text=seed.text,
                complexity=seed.complexity,
                expect_rejection=seed.expect_rejection,
            )
            label = "rejection" if graph.is_rejection else "graph"
            print(
                f"  OK seed={seed.id} ({label}) "
                f"nodes={len(graph.nodes)} edges={len(graph.edges)}"
            )
        except Exception as exc:
            errors.append(f"Teacher output invalid for seed={seed.id}: {exc}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Rafai Graph Linker pipeline smoke test")
    parser.add_argument("--canonical", type=Path, default=DEFAULT_CANONICAL)
    parser.add_argument(
        "--skip-api",
        action="store_true",
        help="Only local checks (seeds + Pydantic), no OpenRouter",
    )
    parser.add_argument(
        "--api-limit",
        type=int,
        default=5,
        help="Max canonical seeds to call Teacher on (default: all 5)",
    )
    args = parser.parse_args()

    report: dict = {"steps": {}, "ok": True}

    schema_errors = test_graph_schema()
    report["steps"]["graph_schema"] = "pass" if not schema_errors else schema_errors
    if schema_errors:
        report["ok"] = False

    budget_errors = test_scalable_budget()
    report["steps"]["scalable_budget"] = "pass" if not budget_errors else budget_errors
    if budget_errors:
        report["ok"] = False

    gold_errors = test_gold_graph(BOSS_GOLD) + test_gold_graph(REJECTION_GOLD, min_nodes=0)
    report["steps"]["reference_gold_graphs"] = "pass" if not gold_errors else gold_errors
    if gold_errors:
        report["ok"] = False

    seeds, seed_errors = test_canonical_seeds(args.canonical)
    report["steps"]["canonical_seeds"] = "pass" if not seed_errors else seed_errors
    if seed_errors:
        report["ok"] = False
    else:
        report["canonical_count"] = len(seeds)
        styles = {s.style for s in seeds}
        domains = {s.domain for s in seeds}
        report["canonical_styles"] = sorted(styles)
        report["canonical_domains"] = sorted(domains)
        wikilink_errors = test_wikilink_parser(seeds)
        report["steps"]["wikilink_parser"] = "pass" if not wikilink_errors else wikilink_errors
        if wikilink_errors:
            report["ok"] = False
        report["wikilink_counts"] = {s.id: len(parse_wikilinks(s.text)) for s in seeds}
        report["skill_targets"] = {s.id: s.skill_target for s in seeds}
        report["styles"] = {s.id: s.style for s in seeds}

    if not args.skip_api and seeds:
        api_errors = test_openrouter_teacher(seeds, limit=max(1, args.api_limit))
        report["steps"]["openrouter_teacher"] = "pass" if not api_errors else api_errors
        if api_errors:
            report["ok"] = False
    else:
        report["steps"]["openrouter_teacher"] = "skipped"

    print(json.dumps(report, indent=2, ensure_ascii=False))
    if report["ok"]:
        print("SMOKE TEST PASSED")
        return 0
    print("SMOKE TEST FAILED", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
