"""Pydantic schema for seed living-note records in seed_ideas.json."""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from rafetus_wikilink import count_wikilinks, is_lineage_id

SeedStyle = Literal[
    "native",
    "explicit",
    "implicit",
    "implicit_sarcasm",
    "chaotic_genz",
    "noise_rambling",
]
SeedComplexity = Literal["standard", "dense", "scale_medium", "scale_large"]

_COMPLEXITY_ALIASES = {"n_ary_boss": "dense", "dense_network": "dense", "scale": "scale_medium"}

EXPLICIT_STANCE_MARKERS = (
    "tôi ủng hộ",
    "tôi phản biện",
    "tôi đồng ý",
    "tôi không tin",
    "ủng hộ",
    "phản biện",
    "bổ sung",
    "minh họa",
    "phụ thuộc",
    "nghi vấn",
)

_WIKILINK_STYLES = frozenset({"native", "implicit_sarcasm", "chaotic_genz"})


class SeedIdea(BaseModel):
    id: str = Field(min_length=3, max_length=80)
    domain: str = Field(min_length=2, max_length=64)
    style: SeedStyle
    text: str = Field(min_length=80)
    complexity: SeedComplexity = "standard"
    note_lineage: Optional[str] = None
    gold_graph_path: Optional[str] = None
    expect_rejection: bool = False
    skill_target: str = Field(
        min_length=8,
        description="Meta-tag for expand-seeds: which cognitive skill clones should train",
    )

    @field_validator("complexity", mode="before")
    @classmethod
    def normalize_complexity(cls, value: object) -> str:
        if value is None:
            return "standard"
        key = str(value).strip().lower()
        return _COMPLEXITY_ALIASES.get(key, key)

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]*", normalized):
            raise ValueError("id must be snake_case starting with a letter")
        return normalized

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, value: str) -> str:
        normalized = value.strip().lower().replace(" ", "_")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", normalized):
            raise ValueError("domain must be a short english slug")
        return normalized

    @field_validator("note_lineage")
    @classmethod
    def validate_note_lineage(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        cleaned = value.strip().lower()
        if is_lineage_id(cleaned) or re.fullmatch(r"[a-z][a-z0-9_]*", cleaned):
            return cleaned
        raise ValueError("note_lineage must be UUID, uuid-slug, or snake_case anchor id")

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 80:
            raise ValueError("text too short for a living note seed")
        return cleaned

    @staticmethod
    def _prose_without_wikilinks(text: str) -> str:
        return re.sub(r"\[\[[^\]]+\]\]", " ", text).lower()

    @model_validator(mode="after")
    def validate_style_vs_content(self) -> SeedIdea:
        link_count = count_wikilinks(self.text)
        prose = self._prose_without_wikilinks(self.text)

        if self.style == "noise_rambling":
            if link_count > 0:
                raise ValueError("noise_rambling seeds must not contain wiki-links")
            if not self.expect_rejection:
                raise ValueError("noise_rambling seeds must set expect_rejection=true")
            return self

        if self.expect_rejection:
            raise ValueError("expect_rejection=true is only valid for noise_rambling style")

        if self.style in _WIKILINK_STYLES and link_count < 1:
            raise ValueError(f"{self.style} seeds must contain at least one Rafetus wiki-link")

        if self.style in ("explicit", "implicit") and link_count > 0:
            raise ValueError(f"{self.style} style seeds must not contain wiki-links")

        if self.style == "implicit_sarcasm":
            for marker in EXPLICIT_STANCE_MARKERS:
                if marker in prose:
                    raise ValueError(
                        f"implicit_sarcasm must not use explicit stance marker '{marker}' in prose"
                    )

        if self.style == "chaotic_genz":
            for marker in ("tôi ủng hộ", "tôi phản biện"):
                if marker in prose:
                    raise ValueError(f"chaotic_genz should avoid formal stance markers like '{marker}'")

        if self.complexity == "dense":
            if self.style not in _WIKILINK_STYLES or link_count < 3:
                raise ValueError("dense complexity requires wiki-link style with >=3 links")
            if len(self.text) < 120:
                raise ValueError("dense seeds need >=120 characters")

        if self.complexity == "scale_medium":
            min_links = 4 if self.style == "chaotic_genz" else 6
            if self.style not in _WIKILINK_STYLES or link_count < min_links:
                raise ValueError(
                    f"scale_medium requires >= {min_links} wiki-links for style {self.style}"
                )
            if len(self.text) < 180:
                raise ValueError("scale_medium seeds need >=180 characters")

        if self.complexity == "scale_large":
            if self.style not in _WIKILINK_STYLES or link_count < 4:
                raise ValueError("scale_large requires wiki-link style with >=4 links")
            if len(self.text) < 280:
                raise ValueError("scale_large seeds need >=280 characters")

        return self


def validate_seeds_list(raw: list) -> list[SeedIdea]:
    if not isinstance(raw, list):
        raise ValueError("Seeds file must be a JSON array")
    return [SeedIdea.model_validate(item) for item in raw]
