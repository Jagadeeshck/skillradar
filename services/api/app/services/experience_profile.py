"""Structured understanding of a resume's work history: dated roles, years per skill with recency, role families, seniority, domains.

Computed in memory from the resume text each time it is needed. Nothing here is stored, logged or embedded, and the
profile's repr carries counts only. Rules only: no LLM and no embedding model.
Every field points at its evidence by role index (never by copying resume text), except `achievements`, which are
short redacted bullets meant to be shown back to the owner.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.ai.redact import redact_text
from app.models import ResumeProfile
from app.services.career_taxonomy import Family, Taxonomy, boundary_pattern, load_taxonomy
from app.services.context_common import (
    TRACK_IC,
    TRACK_MGMT,
    detect_skills,
    domains_in,
    level_from_title,
    merge_months,
    month_index,
    recency_weight,
    scope_cues,
)
from app.services.resume_structure import parse_resume_structure

MAX_ACHIEVEMENTS = 3
ACHIEVEMENT_CHARS = 160
SECONDARY_SHARE = 0.35  # a family needs this share of the primary family's evidence to count as secondary
MAX_SECONDARY = 3
_TITLE_FAMILY_WEIGHT, _CORE_HIT_WEIGHT, _CORE_HIT_CAP = 1.0, 0.2, 4
_ACHIEVEMENT = re.compile(r"^(?:[A-Z][a-z]+(?:ed|t)\b|Led\b|Cut\b|Built\b|Ran\b|Won\b|Grew\b)")


@dataclass(frozen=True)
class RoleEntry:
    index: int
    title: str
    start: int | None  # month index
    end: int | None
    months: int
    current: bool
    family_ids: tuple[str, ...]
    level: int | None
    track: str
    skills: tuple[str, ...]


@dataclass(frozen=True)
class SkillEvidence:
    name: str
    years: float  # distinct calendar years across the roles that mention it
    weighted_years: float  # recency weighted, never above `years`
    last_used: int | None  # month index of the end of the latest role that mentions it
    in_current_role: bool
    roles: tuple[int, ...]  # role indexes that mention the skill


@dataclass
class ExperienceProfile:
    roles: list[RoleEntry] = field(default_factory=list)
    total_years: float | None = None
    relevant_years: float | None = None
    skills: dict[str, SkillEvidence] = field(default_factory=dict)
    listed: frozenset[str] = frozenset()  # skills named anywhere on the resume, with or without role evidence
    family_weight: dict[str, float] = field(default_factory=dict)  # recency weighted months of evidence per family
    family_years: dict[str, float] = field(default_factory=dict)  # distinct years of roles per family
    primary_family: str | None = None
    secondary_families: tuple[str, ...] = ()
    level: int | None = None
    track: str = TRACK_IC
    level_basis: str | None = None  # title | years | scope | None
    confidence: str = "low"  # high needs dated roles with titles
    domains: dict[str, float] = field(default_factory=dict)
    achievements: tuple[str, ...] = ()
    today: date = field(default_factory=date.today)

    def __repr__(self) -> str:  # counts only, so a stray log line cannot leak resume content
        return f"ExperienceProfile(roles={len(self.roles)}, skills={len(self.skills)}, listed={len(self.listed)}, confidence={self.confidence!r})"

    @property
    def today_index(self) -> int:
        return self.today.year * 12 + self.today.month - 1

    def has_role_evidence(self, skill: str) -> bool:
        return skill in self.skills

    def families(self) -> tuple[str, ...]:
        return ((self.primary_family,) if self.primary_family else ()) + self.secondary_families


def _family_title_patterns(family: Family) -> re.Pattern[str]:
    return boundary_pattern([*family.title_patterns, *family.job_title_patterns])


_title_pattern_cache: dict[str, re.Pattern[str]] = {}


def title_family_ids(title: str, taxonomy: Taxonomy) -> tuple[str, ...]:
    out = []
    for family in taxonomy.families:
        pattern = _title_pattern_cache.setdefault(family.id, _family_title_patterns(family))
        if pattern.search(title or ""):
            out.append(family.id)
    return tuple(out)


def _core_hits(family: Family, text: str) -> int:
    return sum(1 for term in family.core_terms if term.pattern.search(text))


def _role_text(entry: dict[str, Any]) -> str:
    return "\n".join([entry.get("title") or "", *entry.get("bullets", [])])


def _achievements(roles: list[dict[str, Any]]) -> tuple[str, ...]:
    found: list[str] = []
    for entry in roles:
        for bullet in entry.get("bullets", []):
            line = bullet.strip()
            if len(line) >= 25 and re.search(r"\d", line) and _ACHIEVEMENT.match(line):
                clean = redact_text(line[:ACHIEVEMENT_CHARS]).strip()
                if clean and clean not in found:
                    found.append(clean)
            if len(found) >= MAX_ACHIEVEMENTS:
                return tuple(found)
    return tuple(found)


def _level(roles: list[RoleEntry], raw_roles: list[dict[str, Any]], relevant_years: float | None) -> tuple[int | None, str, str | None]:
    """(rank, track, basis). The latest title wins over years; a resume without dated roles gets no level at all."""
    dated = [r for r in roles if r.end is not None]
    if not dated:
        return None, TRACK_IC, None
    latest = max(dated, key=lambda r: (r.end or 0, r.start or 0))
    from_title = level_from_title(latest.title)
    if from_title is not None:
        return from_title[0], from_title[1], "title"
    if relevant_years is None:
        return None, TRACK_IC, None
    rank = 2 if relevant_years < 2.5 else 3 if relevant_years < 5.5 else 4
    if relevant_years < 1:
        rank = 1
    team, architect = scope_cues("\n".join(raw_roles[latest.index].get("bullets", [])))
    if rank == 4 and (team or architect) and relevant_years >= 7:
        return 5, TRACK_IC, "scope"
    return rank, TRACK_IC, "years"


def build_experience_profile(
    source: str | ResumeProfile,
    today: date | None = None,
    taxonomy: Taxonomy | None = None,
    listed_skills: list[str] | None = None,
) -> ExperienceProfile:
    """Experience profile from resume text (or a ResumeProfile row). Never raises on odd input."""
    today = today or date.today()
    taxonomy = taxonomy or load_taxonomy()
    if isinstance(source, str):
        text, listed, fallback_titles = source, list(listed_skills or []), []
    else:
        text, listed, fallback_titles = source.extracted_text or "", list(listed_skills or source.extracted_skills or []), list(source.titles or [])
    structure = parse_resume_structure(text)
    raw_roles: list[dict[str, Any]] = structure["experience"]
    now = today.year * 12 + today.month - 1
    roles: list[RoleEntry] = []
    for index, raw in enumerate(raw_roles):
        title = (raw.get("title") or "").strip()
        start, end = month_index(raw.get("start"), today), month_index(raw.get("end"), today, end=True)
        if raw.get("current"):
            end = now
        valid = start is not None and end is not None and end >= start
        body = _role_text(raw)
        families = set(title_family_ids(title, taxonomy))
        families |= {f.id for f in taxonomy.families if _core_hits(f, body) >= 2}
        level = level_from_title(title)
        roles.append(RoleEntry(
            index=index, title=title, start=start if valid else None, end=end if valid else None,
            months=(end - start) if valid else 0, current=bool(raw.get("current")), family_ids=tuple(sorted(families)),
            level=level[0] if level else None, track=level[1] if level else TRACK_IC, skills=tuple(detect_skills(body, title)),
        ))
    spans = [(r.start, r.end) for r in roles if r.start is not None and r.end is not None]
    total_years = round(merge_months(spans) / 12, 1) if spans else None
    relevant_spans = [(r.start, r.end) for r in roles if r.start is not None and r.end is not None and (r.family_ids or r.skills)]
    relevant_years = round(merge_months(relevant_spans) / 12, 1) if relevant_spans else None

    skills: dict[str, SkillEvidence] = {}
    names = {name for r in roles for name in r.skills}
    for name in names:
        holders = [r for r in roles if name in r.skills]
        held = [(r.start, r.end) for r in holders if r.start is not None and r.end is not None]
        years = merge_months(held) / 12
        weighted = sum(r.months * recency_weight((now - (r.end or now)) / 12) for r in holders if r.end is not None) / 12
        ends = [r.end for r in holders if r.end is not None]
        skills[name] = SkillEvidence(name, round(years, 2), round(min(weighted, years), 2), max(ends) if ends else None, any(r.current for r in holders), tuple(r.index for r in holders))

    family_weight: dict[str, float] = {}
    family_spans: dict[str, list[tuple[int, int]]] = {}
    for role, raw in zip(roles, raw_roles, strict=True):
        body = _role_text(raw)
        weight = recency_weight((now - role.end) / 12) if role.end is not None else 0.25
        months = max(role.months, 1)
        for family in taxonomy.families:
            title_hit = family.id in title_family_ids(role.title, taxonomy)
            hits = _core_hits(family, body)
            if not title_hit and hits < 2:
                continue
            evidence = (_TITLE_FAMILY_WEIGHT if title_hit else 0.0) + _CORE_HIT_WEIGHT * min(hits, _CORE_HIT_CAP)
            family_weight[family.id] = family_weight.get(family.id, 0.0) + months * weight * evidence
            if role.start is not None and role.end is not None:
                family_spans.setdefault(family.id, []).append((role.start, role.end))
    if not roles:  # no dated work history: titles and core terms from the whole text give a weak, low-confidence signal
        titles = [t for t in fallback_titles if t]
        for family in taxonomy.families:
            title_hit = any(family.id in title_family_ids(t, taxonomy) for t in titles)
            hits = _core_hits(family, text)
            if title_hit or hits >= 2:
                family_weight[family.id] = 12.0 * ((_TITLE_FAMILY_WEIGHT if title_hit else 0.0) + _CORE_HIT_WEIGHT * min(hits, _CORE_HIT_CAP))
    ranked = sorted(family_weight, key=lambda f: (-family_weight[f], f))
    primary = ranked[0] if ranked else None
    secondary = tuple(f for f in ranked[1:] if family_weight[f] >= SECONDARY_SHARE * family_weight[ranked[0]])[:MAX_SECONDARY] if ranked else ()

    level, track, basis = _level(roles, raw_roles, relevant_years)
    domain_weight: dict[str, float] = {}
    for role, raw in zip(roles, raw_roles, strict=True):
        weight = recency_weight((now - role.end) / 12) if role.end is not None else 0.25
        for domain in domains_in(_role_text(raw)):
            domain_weight[domain] = domain_weight.get(domain, 0.0) + weight
    for domain in domains_in(structure["summary"]):
        domain_weight[domain] = domain_weight.get(domain, 0.0) + 0.5
    if not roles:
        for domain in domains_in(text, minimum=2):
            domain_weight[domain] = 0.5

    detected_listed = set(listed) | set(detect_skills("\n".join(structure["skills"]))) | names
    if not listed:  # plain text without a skills block: anything the text names counts as listed, never as role evidence
        detected_listed |= set(detect_skills(text))
    return ExperienceProfile(
        roles=roles, total_years=total_years, relevant_years=relevant_years, skills=skills, listed=frozenset(s for s in detected_listed if s),
        family_weight=family_weight, family_years={f: round(merge_months(s) / 12, 1) for f, s in family_spans.items()},
        primary_family=primary, secondary_families=secondary, level=level, track=track, level_basis=basis,
        confidence="high" if spans and level is not None and any(r.title for r in roles) else "low",
        domains=dict(sorted(domain_weight.items(), key=lambda kv: (-kv[1], kv[0]))), achievements=_achievements(raw_roles), today=today,
    )


__all__ = ["ExperienceProfile", "RoleEntry", "SkillEvidence", "build_experience_profile", "title_family_ids", "TRACK_MGMT"]
