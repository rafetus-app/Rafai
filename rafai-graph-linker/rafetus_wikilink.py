"""Parse Rafetus native wiki-links: [[Title @relation:TYPE @lineage:ID]]."""

from __future__ import annotations

import re
from dataclasses import dataclass

RELATION_LABELS: tuple[str, ...] = (
    "supports",
    "contradicts",
    "expands_on",
    "illustrates",
    "depends_on",
    "questions",
)

# lineage: full UUID v4 OR Rafetus slug ids e.g. uuid-eu-act
LINEAGE_CAPTURE = (
    r"(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"|uuid-[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*)"
)

WIKILINK_PATTERN = re.compile(
    r"\[\[(?P<label>[^\[@\]]+?)\s+@relation:(?P<relation>" + "|".join(RELATION_LABELS) + r")"
    r"\s+@lineage:(?P<lineage>" + LINEAGE_CAPTURE + r")\]\]",
    re.UNICODE,
)

UUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)

UUID_SLUG_PATTERN = re.compile(r"^uuid-[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass(frozen=True)
class Wikilink:
    label: str
    relation: str
    lineage: str

    @property
    def lineage_normalized(self) -> str:
        return self.lineage.strip().lower()


def is_uuid(value: str) -> bool:
    return bool(UUID_PATTERN.match(value.strip()))


def is_lineage_id(value: str) -> bool:
    """True for DB UUID or Rafetus uuid-slug lineage ids."""
    cleaned = value.strip().lower()
    return bool(UUID_PATTERN.match(cleaned)) or bool(UUID_SLUG_PATTERN.match(cleaned))


def parse_wikilinks(text: str) -> list[Wikilink]:
    links: list[Wikilink] = []
    for match in WIKILINK_PATTERN.finditer(text):
        links.append(
            Wikilink(
                label=match.group("label").strip(),
                relation=match.group("relation"),
                lineage=match.group("lineage").strip().lower(),
            )
        )
    return links


def count_wikilinks(text: str) -> int:
    return len(parse_wikilinks(text))
