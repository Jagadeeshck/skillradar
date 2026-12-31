"""Shared pure helpers for the context-aware matcher: skill detection, seniority from titles, month arithmetic and domain rules.
Everything here works on strings in memory; nothing is stored or logged."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from app.services.career_taxonomy import boundary_pattern
from app.services.classifier import SKILL_CATALOG, match_skill

DOMAINS_FILE = Path(__file__).resolve().parent.parent / "data" / "domains.json"

# Seniority ranks share one scale for resumes and jobs. Managers sit on their own track at comparable ranks.
LEVEL_LABELS = {1: "graduate", 2: "junior", 3: "mid", 4: "senior", 5: "lead", 6: "principal", 7: "executive"}
TRACK_IC, TRACK_MGMT = "ic", "mgmt"
_LEVEL_RULES: tuple[tuple[re.Pattern[str], int, str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), rank, track)
    for pattern, rank, track in (
        (r"\b(?:vp|vice president|chief|cto|svp|evp)\b", 7, TRACK_MGMT),
        (r"\b(?:director|head of)\b", 6, TRACK_MGMT),
        (r"\bmanagers?\b", 5, TRACK_MGMT),
        (r"\b(?:principal|staff|distinguished|fellow)\b", 6, TRACK_IC),
        (r"\b(?:lead|tech lead|team lead)\b", 5, TRACK_IC),
        (r"\b(?:senior|sr)\b\.?", 4, TRACK_IC),
        (r"\b(?:mid|mid-level|intermediate)\b", 3, TRACK_IC),
        (r"\b(?:junior|jr|associate|entry[- ]level)\b\.?", 2, TRACK_IC),
        (r"\b(?:intern|internship|graduate|trainee|apprentice|placement)\b", 1, TRACK_IC),
    )
)
_TEAM_OF = re.compile(
    r"\b(?:team|group|squad)s? of (\d{1,3})\b|\b(?:led|managed|mentored|supervised)\b[^.\n]{0,40}\b(\d{1,3})\s+(?:engineers|developers|people|reports|staff)\b",
    re.IGNORECASE,
)
_SCOPE_VERBS = re.compile(r"\b(?:architected|owned the architecture|set technical direction|led the design)\b", re.IGNORECASE)


def level_from_title(title: str | None) -> tuple[int, str] | None:
    """(rank, track) from the words of a title; the highest-ranking marker wins. None when the title carries no level word."""
    if not title:
        return None
    for pattern, rank, track in _LEVEL_RULES:
        if pattern.search(title):
            return rank, track
    return None


def scope_cues(text: str) -> tuple[bool, bool]:
    """(leads a team of three or more, architected or set direction), from bullet text."""
    team = any(int(next(g for g in m.groups() if g)) >= 3 for m in _TEAM_OF.finditer(text))
    return team, bool(_SCOPE_VERBS.search(text))


def level_label(rank: int | None, track: str = TRACK_IC) -> str | None:
    if rank is None:
        return None
    if track == TRACK_MGMT:
        return "manager" if rank <= 5 else LEVEL_LABELS.get(rank, "executive")
    return LEVEL_LABELS.get(rank)


_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}
_DATE_TEXT = re.compile(r"(?:(?P<m>[A-Za-z]{3})[a-z]*\.?\s+)?(?P<y>(?:19|20)\d{2})")


def month_index(text: str | None, today: date, end: bool = False) -> int | None:
    """Month number since year 0 for 'Oct 2019', '2019' or 'Present'. A bare year is January when starting and December when ending."""
    if not text:
        return None
    if text.strip().lower() in {"present", "current", "now"}:
        return today.year * 12 + today.month - 1
    found = _DATE_TEXT.search(text)
    if not found:
        return None
    month = _MONTHS.get((found.group("m") or "").lower()[:3])
    if month is None:
        month = 11 if end else 0
    return int(found.group("y")) * 12 + month


def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def merge_months(spans: list[tuple[int, int]]) -> int:
    """Months covered by the union of (start, end) month-index spans; overlap is counted once."""
    return sum(end - start for start, end in _merge(spans))


def recency_weight(age_years: float) -> float:
    """1.0 within two years, then a half-life of four years, never below 0.25."""
    if age_years <= 2.0:
        return 1.0
    return max(0.25, 0.5 ** ((age_years - 2.0) / 4.0))


def detect_skills(text: str, title: str = "") -> list[str]:
    """Canonical catalogue skill names really mentioned in `text` (same ambiguity rules as the job classifier)."""
    if not text:
        return []
    return [name for name in SKILL_CATALOG if match_skill(name, text, title) is not None]


@dataclass(frozen=True)
class Domain:
    id: str
    label: str
    pattern: re.Pattern[str]


@lru_cache(maxsize=1)
def load_domains() -> tuple[Domain, ...]:
    data = json.loads(DOMAINS_FILE.read_text(encoding="utf-8"))
    return tuple(Domain(d["id"], d["label"], boundary_pattern(d["terms"])) for d in data["domains"])


def domains_in(text: str, minimum: int = 1) -> dict[str, int]:
    """Domain id -> number of distinct domain terms found in `text` (only those with at least `minimum`)."""
    found: dict[str, int] = {}
    for domain in load_domains():
        hits = {m.group(0).lower() for m in domain.pattern.finditer(text or "")}
        if len(hits) >= minimum:
            found[domain.id] = len(hits)
    return found


def domain_label(domain_id: str) -> str:
    return next((d.label for d in load_domains() if d.id == domain_id), domain_id)
