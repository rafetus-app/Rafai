"""
Scalable graph size budgets — notes may yield 4 nodes or 40+; never fixed at 6.

Budget scales with text length and wiki-link count; hard caps from env prevent runaway JSON.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from rafetus_wikilink import count_wikilinks


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def global_max_nodes() -> int:
    return _env_int("GRAPH_MAX_NODES", 64)


def global_max_edges() -> int:
    return _env_int("GRAPH_MAX_EDGES", 128)


def global_hard_max_nodes() -> int:
    return _env_int("GRAPH_HARD_MAX_NODES", 100)


def global_hard_max_edges() -> int:
    return _env_int("GRAPH_HARD_MAX_EDGES", 200)


@dataclass(frozen=True)
class GraphBudget:
    """Recommended extraction budget for one living note."""

    min_nodes: int
    min_edges: int
    target_nodes: int
    target_edges: int
    max_nodes: int
    max_edges: int
    min_distinct_sources: int
    min_cross_edges: int

    def __str__(self) -> str:
        return (
            f"nodes {self.min_nodes}-{self.max_nodes} (target ~{self.target_nodes}), "
            f"edges {self.min_edges}-{self.max_edges} (target ~{self.target_edges})"
        )


def _complexity_multiplier(complexity: str) -> float:
    c = (complexity or "standard").strip().lower()
    if c in ("dense", "n_ary_boss", "dense_network"):
        return 1.35
    if c in ("scale", "scale_large", "xlarge"):
        return 2.0
    if c in ("scale_medium", "medium"):
        return 1.6
    if c in ("scale_small", "small"):
        return 1.1
    return 1.0


def compute_budget(text: str, complexity: str = "standard") -> GraphBudget:
    """
    Derive per-note limits from evidence in the text (not a fixed node count).

    Heuristic: each wiki-link ≈ 1–2 concepts + cross-links from prose add more nodes/edges.
    """
    words = max(1, len(text.split()))
    link_count = count_wikilinks(text)
    mult = _complexity_multiplier(complexity)

    # Grounded estimate: don't require more structure than the note can support
    estimated_nodes = int((3 + link_count * 1.5 + words / 45) * mult)
    estimated_edges = int((2 + link_count * 1.2 + words / 35) * mult)

    target_nodes = min(global_max_nodes(), max(4, estimated_nodes))
    target_edges = min(global_max_edges(), max(3, estimated_edges, target_nodes))

    max_nodes = min(global_hard_max_nodes(), max(target_nodes, int(target_nodes * 1.5)))
    max_edges = min(global_hard_max_edges(), max(target_edges, int(target_edges * 1.8)))

    min_nodes = max(2, min(4, link_count + 1))
    min_edges = max(2, min(3, link_count))

    # Scale structural requirements with graph size (not a fixed "6 node boss")
    min_sources = max(2, min(target_nodes // 3, 8))
    min_cross = 1 if target_nodes < 5 else max(2, min(target_edges // 4, 12))

    return GraphBudget(
        min_nodes=min_nodes,
        min_edges=min_edges,
        target_nodes=target_nodes,
        target_edges=target_edges,
        max_nodes=max_nodes,
        max_edges=max_edges,
        min_distinct_sources=min_sources,
        min_cross_edges=min_cross,
    )


def budget_prompt_line(budget: GraphBudget) -> str:
    return (
        f"Graph size budget for this note: {budget}. "
        f"Extract as many grounded nodes/edges as the text supports up to max; "
        f"do not pad with invented nodes. If the note is sparse, stay near min; if dense, approach target."
    )
