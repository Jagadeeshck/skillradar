"""Structured understanding of one job posting: role families, level, must-have vs nice-to-have skills, years asked for, domains.

Pure functions over the job's title, description and skill rows. Skills named only in an intro or other prose count as
"mentioned" (tangential), never as must-have.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from app.services.career_taxonomy import Taxonomy, load_taxonomy
from app.services.context_common import TRACK_IC, TRACK_MGMT, detect_skills, domains_in, level_from_title
from app.services.job_role_index import _patterns, families_for

_NICE_HEADING = re.compile(
    r"nice[- ]to[- ]have|bonus|preferred|desirable|\bplus(?:es)?\b|good to have|would be great|extra credit|a plus", re.IGNORECASE)
_MUST_HEADING = re.compile(
    r"requirements?|must[- ]have|qualifications?|you have|what you(?:'|’)?ll bring|what you bring|what we(?:'|’)re looking for|"
    r"what we are looking for|you(?:'|’)?re|about you|skills? (?:and|&) experience|who you are|required|essential|minimum", re.IGNORECASE)
_OTHER_HEADING = re.compile(
    r"about (?:the )?(?:role|us|the team|company)|responsibilit|what you(?:'|’)?ll do|the role|overview|benefits|perks|what we offer|"
    r"our stack|how we work|why join|the team|day to day|your impact|life at", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[-*•·▪◦●■–—]|\d{1,2}[.)])\s+")
_YEARS = re.compile(r"(\d{1,2})\s*(?:\+|-\s*\d{1,2}|to\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)
_LEGACY_BAD_TITLE = re.compile(r"\b(?:qa|quality assurance|tester|test analyst|sales|marketing|account|recruit\w*|customer success|support|vp|director|head of|intern)\b", re.IGNORECASE)
_SENIORITY_TEXT = {
    "graduate": (1, TRACK_IC), "intern": (1, TRACK_IC), "junior": (2, TRACK_IC), "entry": (2, TRACK_IC), "mid": (3, TRACK_IC), "intermediate": (3, TRACK_IC),
    "senior": (4, TRACK_IC), "lead": (5, TRACK_IC), "principal": (6, TRACK_IC), "staff": (6, TRACK_IC), "manager": (5, TRACK_MGMT),
    "director": (6, TRACK_MGMT), "head": (6, TRACK_MGMT), "vp": (7, TRACK_MGMT), "executive": (7, TRACK_MGMT),
}


@dataclass(frozen=True)
class JobProfile:
    job_id: int | None
    title: str
    families: tuple[str, ...]
    level: int | None
    track: str
    must: tuple[str, ...]
    nice: tuple[str, ...]
    mentioned: tuple[str, ...]
    years_required: float | None
    skill_years: dict[str, float] = field(default_factory=dict)
    domains: tuple[str, ...] = ()
    work_mode: str | None = None
    country_code: str | None = None
    city: str | None = None
    has_sections: bool = False
    salary_min_annual: Any = None
    salary_max_annual: Any = None
    currency: str | None = None

    def __repr__(self) -> str:
        return f"JobProfile(id={self.job_id}, families={self.families}, level={self.level}, must={len(self.must)}, nice={len(self.nice)})"


@lru_cache(maxsize=1)
def _title_patterns() -> dict[str, re.Pattern[str]]:
    return _patterns(load_taxonomy())


def split_sections(description: str) -> dict[str, str]:
    """Split a description into 'must', 'nice' and 'other' text by its headings. Missing sections are simply absent."""
    sections: dict[str, list[str]] = {}
    current = "other"
    for raw in (description or "").replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            continue
        heading = _heading(line)
        if heading is not None:
            current = heading
            continue
        sections.setdefault(current, []).append(line)
    return {key: "\n".join(lines) for key, lines in sections.items()}


def _heading(line: str) -> str | None:
    if _BULLET.match(line) or len(line) > 70:
        return None
    stripped = line.rstrip(":").strip()
    if not (line.endswith(":") or len(stripped.split()) <= 6):
        return None
    if _NICE_HEADING.search(stripped):
        return "nice"
    if _OTHER_HEADING.search(stripped):
        return "other"
    if _MUST_HEADING.search(stripped):
        return "must"
    return None


def years_in(text: str) -> list[tuple[float, str]]:
    """(lower bound of the years asked for, the line it appears on) for each line that names a number of years."""
    out: list[tuple[float, str]] = []
    for line in text.split("\n"):
        match = _YEARS.search(line)
        if match and 0 < int(match.group(1)) <= 30:
            out.append((float(match.group(1)), line))
    return out


def job_families(title: str, legacy: str | None, taxonomy: Taxonomy) -> tuple[str, ...]:
    """Families named by the title. The legacy role family is only a fallback, and never for titles that name another discipline."""
    by_title = families_for(title or "", None, taxonomy, _title_patterns())
    if by_title:
        return by_title
    if _LEGACY_BAD_TITLE.search(title or ""):
        return ()
    return families_for("", legacy, taxonomy, _title_patterns())


def _level(title: str, seniority: str | None, years_required: float | None) -> tuple[int | None, str]:
    found = level_from_title(title)
    if found is not None:
        return found
    if seniority:
        lowered = seniority.strip().lower()
        for word, value in _SENIORITY_TEXT.items():
            if re.search(rf"\b{word}\b", lowered):
                return value
    if years_required is not None:
        return (2 if years_required <= 1 else 3 if years_required <= 4 else 4), TRACK_IC
    return None, TRACK_IC


def build_job_profile(job: Any, taxonomy: Taxonomy | None = None) -> JobProfile:
    """JobProfile from a Job (title, description, seniority, role_family, skills rows, work mode, location)."""
    taxonomy = taxonomy or load_taxonomy()
    title = job.title or ""
    description = job.description or ""
    sections = split_sections(description)
    rows = [(row.skill.name, bool(row.is_core), bool(row.is_required)) for row in job.skills if row.skill is not None]
    has_sections = "must" in sections or "nice" in sections
    must: list[str] = []
    nice: list[str] = []
    if has_sections:
        must = detect_skills(sections.get("must", ""), title)
        nice = [s for s in detect_skills(sections.get("nice", ""), title) if s not in must]
    else:
        flagged = [name for name, core, required in rows if core or required]
        must = flagged
        nice = [name for name, _, _ in rows if name not in must]
    other = sections.get("other", "")
    seen = set(must) | set(nice)
    mentioned = [s for s in dict.fromkeys([*detect_skills(f"{title}\n{other}", title), *(name for name, _, _ in rows)]) if s not in seen]
    asked = years_in(sections.get("must", "") if has_sections else description)
    skill_years: dict[str, float] = {}
    general: list[float] = []
    for value, line in asked:
        named = [s for s in must if s in detect_skills(line)]
        if named:
            for skill in named:
                skill_years[skill] = max(skill_years.get(skill, 0.0), value)
        elif not re.search(r"\b(?:lead|leading|managing|managers?)\b", line, re.IGNORECASE) or not general:
            general.append(value)
    years_required = general[0] if general else (max(skill_years.values()) if skill_years else None)
    level, track = _level(title, job.seniority, years_required)
    domain_text = f"{title}\n{sections.get('must', '')}\n{other}"
    return JobProfile(
        job_id=getattr(job, "id", None), title=title, families=job_families(title, job.role_family, taxonomy), level=level, track=track,
        must=tuple(must), nice=tuple(nice), mentioned=tuple(mentioned), years_required=years_required, skill_years=skill_years,
        domains=tuple(sorted(domains_in(domain_text, minimum=1))), work_mode=job.work_mode, country_code=job.country_code, city=job.city, has_sections=has_sections,
        salary_min_annual=getattr(job, "salary_min_annual", None), salary_max_annual=getattr(job, "salary_max_annual", None), currency=getattr(job, "currency", None),
    )
