"""Curated, versioned role-family taxonomy used by the career assessment. Loaded once and validated."""
from __future__ import annotations
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any
TAXONOMY_FILE = Path(__file__).resolve().parent.parent / "data" / "career_roles.json"
@dataclass(frozen=True)
class Term:
    name: str
    forms: tuple[str, ...]  # the name and its aliases
    pattern: re.Pattern[str]
@dataclass(frozen=True)
class Family:
    id: str
    label: str
    summary: str
    title_patterns: tuple[str, ...]
    core_terms: tuple[Term, ...]
    supporting_terms: tuple[Term, ...]
    adjacent_from: tuple[str, ...]
    job_title_patterns: tuple[str, ...]
    job_legacy_families: tuple[str, ...]
@dataclass(frozen=True)
class Taxonomy:
    version: int
    families: tuple[Family, ...]
    def get(self, family_id: str) -> Family | None:
        return next((f for f in self.families if f.id == family_id), None)
def boundary_pattern(forms: tuple[str, ...] | list[str]) -> re.Pattern[str]:
    """Case-insensitive match of any form, not inside a longer word (same rule as profile_overview._mentions)."""
    alternatives = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z0-9])(?:{alternatives})(?![A-Za-z0-9])", re.IGNORECASE)
def _term(raw: dict[str, Any]) -> Term:
    name = str(raw["name"]).strip()
    if not name:
        raise ValueError("career taxonomy term with an empty name")
    forms = (name, *[str(a).strip() for a in raw.get("aliases", []) if str(a).strip()])
    return Term(name=name, forms=forms, pattern=boundary_pattern(forms))
def parse(data: dict[str, Any]) -> Taxonomy:
    families: list[Family] = []
    for raw in data["families"]:
        core = tuple(_term(t) for t in raw["core_terms"])
        if not core:
            raise ValueError(f"career family {raw['id']} has no core terms")
        families.append(Family(
            id=raw["id"], label=raw["label"], summary=raw["summary"],
            title_patterns=tuple(p.lower() for p in raw["title_patterns"]),
            core_terms=core, supporting_terms=tuple(_term(t) for t in raw.get("supporting_terms", [])),
            adjacent_from=tuple(raw.get("adjacent_from", [])),
            job_title_patterns=tuple(p.lower() for p in raw.get("job_title_patterns", [])),
            job_legacy_families=tuple(raw.get("job_legacy_families", [])),
        ))
    ids = [f.id for f in families]
    if len(set(ids)) != len(ids):
        raise ValueError("career taxonomy family ids must be unique")
    for family in families:
        missing = [a for a in family.adjacent_from if a not in ids]
        if missing:
            raise ValueError(f"career family {family.id} lists unknown adjacent families: {missing}")
        if not family.title_patterns:
            raise ValueError(f"career family {family.id} has no title patterns")
    return Taxonomy(version=int(data["version"]), families=tuple(families))
@lru_cache(maxsize=1)
def load_taxonomy() -> Taxonomy:
    return parse(json.loads(TAXONOMY_FILE.read_text(encoding="utf-8")))
