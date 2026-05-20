"""
Post-process oversized graphs: keep highest-value nodes/edges under budget (production-safe).
"""

from __future__ import annotations

from graph_budget import GraphBudget
from rafetus_wikilink import parse_wikilinks
from schema import Edge, Graph, Node


def _node_degree(graph: Graph) -> dict[str, int]:
    deg: dict[str, int] = {n.id: 0 for n in graph.nodes}
    for e in graph.edges:
        deg[e.source] = deg.get(e.source, 0) + 1
        deg[e.target] = deg.get(e.target, 0) + 1
    return deg


def prune_graph(graph: Graph, budget: GraphBudget, source_text: str = "") -> Graph:
    """Trim graph to max_nodes / max_edges while preserving wiki-link nodes and high-degree hubs."""
    if len(graph.nodes) <= budget.max_nodes and len(graph.edges) <= budget.max_edges:
        return graph

    protected: set[str] = set()
    for link in parse_wikilinks(source_text):
        protected.add(link.lineage_normalized)

    for node in graph.nodes:
        if node.type in ("reflection", "linked_note", "note"):
            protected.add(node.id)

    deg = _node_degree(graph)
    ranked_nodes = sorted(
        graph.nodes,
        key=lambda n: (n.id in protected, deg.get(n.id, 0), len(n.concept)),
        reverse=True,
    )
    kept_nodes = ranked_nodes[: budget.max_nodes]
    kept_ids = {n.id for n in kept_nodes}

    def edge_score(e: Edge) -> tuple:
        has_rat = 1 if (e.rationale and e.rationale.strip()) else 0
        touches_protected = 1 if (e.source in protected or e.target in protected) else 0
        return (touches_protected, has_rat, deg.get(e.source, 0) + deg.get(e.target, 0))

    valid_edges = [
        e
        for e in graph.edges
        if e.source in kept_ids and e.target in kept_ids and e.source != e.target
    ]
    valid_edges.sort(key=edge_score, reverse=True)
    kept_edges = valid_edges[: budget.max_edges]

    return Graph(nodes=kept_nodes, edges=kept_edges)
