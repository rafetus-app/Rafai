"""Pydantic schema for Personal Knowledge Graph extraction (Rafai Graph Linker)."""

from __future__ import annotations

from typing import Literal, Optional

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from graph_budget import GraphBudget, compute_budget
from rafetus_wikilink import is_lineage_id

_SNAKE_ID = re.compile(r"^[a-z][a-z0-9_]*$")

Relation = Literal[
    "supports",
    "contradicts",
    "expands_on",
    "illustrates",
    "depends_on",
    "questions",
]


class Node(BaseModel):
    """id: @lineage UUID/slug from wiki-links, or snake_case for extracted concepts."""

    id: str = Field(min_length=1)
    concept: str = Field(min_length=1)
    type: str = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def validate_node_id(cls, value: str) -> str:
        cleaned = value.strip()
        if is_lineage_id(cleaned):
            return cleaned.lower()
        if _SNAKE_ID.fullmatch(cleaned):
            return cleaned
        raise ValueError("node id must be a lineage UUID/slug (@lineage) or snake_case identifier")


class Edge(BaseModel):
    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    relation: Relation
    rationale: Optional[str] = Field(
        default=None,
        description="Short justification grounded in the source text",
    )


class Graph(BaseModel):
    """
    PKG output with embedded chain-of-thought (_thinking_process) before structure.

    Rejection (noise) notes: nodes=[], edges=[] with thinking explaining why.
    """

    model_config = ConfigDict(populate_by_name=True)

    thinking_process: str = Field(
        alias="_thinking_process",
        min_length=30,
        description="1–2 sentences: analyze tone, entities, and relation logic before JSON structure",
    )
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)

    @property
    def is_rejection(self) -> bool:
        return len(self.nodes) == 0 and len(self.edges) == 0

    def to_assistant_json(self) -> str:
        """Serialize for ChatML assistant turn (preserves _thinking_process key)."""
        return self.model_dump_json(by_alias=True, exclude_none=True)

    @model_validator(mode="after")
    def validate_thinking_and_structure(self) -> Graph:
        if not self.thinking_process.strip():
            raise ValueError("_thinking_process must not be empty")

        if self.is_rejection:
            return self

        if len(self.nodes) < 2:
            raise ValueError("Non-rejection graph must contain at least 2 nodes")
        if len(self.edges) < 2:
            raise ValueError("Non-rejection graph must contain at least 2 edges")

        node_ids = {n.id for n in self.nodes}
        for edge in self.edges:
            if edge.source not in node_ids or edge.target not in node_ids:
                raise ValueError("Edge endpoints must exist in nodes")
            if edge.source == edge.target:
                raise ValueError(f"Self-loop not allowed: {edge.source}")
        return self

    def validate_with_budget(
        self,
        budget: GraphBudget,
        *,
        strict_max: bool = True,
    ) -> Graph:
        """Integrity + scalable N-ary checks (skipped for rejection graphs)."""
        if self.is_rejection:
            return self

        if len(self.nodes) < budget.min_nodes:
            raise ValueError(f"Too few nodes: {len(self.nodes)} < min {budget.min_nodes}")
        if len(self.edges) < budget.min_edges:
            raise ValueError(f"Too few edges: {len(self.edges)} < min {budget.min_edges}")
        if strict_max and len(self.nodes) > budget.max_nodes:
            raise ValueError(f"Too many nodes: {len(self.nodes)} > max {budget.max_nodes}")
        if strict_max and len(self.edges) > budget.max_edges:
            raise ValueError(f"Too many edges: {len(self.edges)} > max {budget.max_edges}")

        node_ids = {n.id for n in self.nodes}
        for edge in self.edges:
            if edge.source not in node_ids:
                raise ValueError(f"Edge source '{edge.source}' not in nodes")
            if edge.target not in node_ids:
                raise ValueError(f"Edge target '{edge.target}' not in nodes")

        source_counts: dict[str, int] = {}
        for edge in self.edges:
            source_counts[edge.source] = source_counts.get(edge.source, 0) + 1
        if not any(c >= 2 for c in source_counts.values()):
            raise ValueError("Hyper-relation required: one source must have >= 2 outgoing edges")

        if len(self.nodes) >= 5:
            distinct_sources = len({e.source for e in self.edges})
            if distinct_sources < budget.min_distinct_sources:
                raise ValueError(
                    f"N-ary network: need >= {budget.min_distinct_sources} distinct edge sources"
                )
            network_types = {"linked_note", "extracted_concept"}
            network_ids = {n.id for n in self.nodes if n.type in network_types}
            cross_edges = [
                e
                for e in self.edges
                if e.source in network_ids
                and e.target in network_ids
                and e.source != e.target
            ]
            if len(cross_edges) < budget.min_cross_edges:
                raise ValueError(
                    f"N-ary network: need >= {budget.min_cross_edges} cross-edges "
                    f"between linked_note/extracted_concept"
                )
        return self


def parse_graph_json(
    raw: str,
    *,
    source_text: str = "",
    complexity: str = "standard",
    auto_prune: bool = True,
    expect_rejection: bool = False,
) -> Graph:
    """
    Parse JSON, optionally prune to budget, then validate.

    expect_rejection=True requires nodes=[], edges=[] (noise / rambling notes).
    """
    graph = Graph.model_validate_json(raw.strip())

    if expect_rejection and not graph.is_rejection:
        raise ValueError("Expected rejection graph with empty nodes and edges")

    if graph.is_rejection:
        if not expect_rejection:
            raise ValueError("Unexpected empty graph for a non-rejection note")
        return graph

    if not source_text:
        return graph

    budget = compute_budget(source_text, complexity)
    if auto_prune and (
        len(graph.nodes) > budget.max_nodes or len(graph.edges) > budget.max_edges
    ):
        from graph_prune import prune_graph

        graph = prune_graph(graph, budget, source_text)

    graph.validate_with_budget(budget, strict_max=True)
    return graph
