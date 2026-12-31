"""Screening-question answers drafted from the approved profile only (plan D3).

The approved profile is the user's base CV content plus the facts they saved in the agent settings. A fact that is
missing gives `answer: None, needs_input: True`; nothing is guessed. Answers built from CV or job data pass through
`check_generated` (job company and title allowed). Answers the user typed themselves are returned as typed and carry
`guardrail.checked = False`. Diversity, EEO, disability, veteran, criminal-record and clearance questions are listed
in the bank as `never_answer` and are never drafted.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.services.classifier import SKILL_CATALOG, match_skill
from app.services.guardrail import build_source_facts, check_generated, content_text_items, experience_years
from app.services.resume_structure import link_kind, normalise_link

BANK_PATH = Path(__file__).resolve().parent.parent / "data" / "screening_questions.json"
MAX_SKILLS = 6
SOURCES = ("cv", "profile", "preferences", "job")


@dataclass
class ScreeningContext:
    content: dict[str, Any]
    job_title: str
    company: str | None
    country_code: str | None
    job_skills: list[tuple[int, str]]  # (weight, name)
    profile: dict[str, Any]
    needs_sponsorship: bool
    salary_floor: int | None
    currency: str
    work_modes: list[str]


Result = tuple[str | None, bool]  # (answer, checked_by_guardrail)


@lru_cache(maxsize=1)
def load_bank() -> dict[str, Any]:
    return json.loads(BANK_PATH.read_text(encoding="utf-8"))


def never_answer_keys() -> list[str]:
    return [item["key"] for item in load_bank()["never_answer"]]


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _experience(ctx: ScreeningContext) -> list[dict[str, Any]]:
    return [e for e in ctx.content.get("experience") or [] if e.get("title") or e.get("employer")]


def _current(ctx: ScreeningContext) -> dict[str, Any] | None:
    entries = _experience(ctx)
    return next((e for e in entries if e.get("current")), entries[0] if entries else None)


def _cv_text(ctx: ScreeningContext) -> str:
    return "\n".join(text for path, text in content_text_items(ctx.content) if not path.startswith("contact."))


def _on_cv(ctx: ScreeningContext, name: str, have: dict[str, str], text: str) -> str | None:
    """The CV's own spelling of `name` when the skills list or the CV text evidences it, else None."""
    if name.lower() in have:
        return have[name.lower()]
    if name in SKILL_CATALOG and match_skill(name, text) is not None:
        return name
    return None


def _ranked_job_skills(ctx: ScreeningContext) -> list[tuple[int, str]]:
    return sorted(ctx.job_skills, key=lambda pair: (-pair[0], pair[1]))


def shared_skills(ctx: ScreeningContext) -> list[str]:
    """Skills the job asks for that the CV evidences (skills list or CV text), most important first."""
    have = {str(s).strip().lower(): str(s).strip() for s in ctx.content.get("skills") or [] if str(s).strip()}
    text = _cv_text(ctx)
    names: list[str] = []
    for _, name in _ranked_job_skills(ctx):
        found = _on_cv(ctx, name, have, text)
        if found and found not in names:
            names.append(found)
    return names[:MAX_SKILLS]


def missing_skills(ctx: ScreeningContext) -> list[str]:
    """Core or required job skills the CV does not evidence. Never claimed in an answer."""
    have = {str(s).strip().lower(): str(s).strip() for s in ctx.content.get("skills") or [] if str(s).strip()}
    text = _cv_text(ctx)
    names: list[str] = []
    for weight, name in _ranked_job_skills(ctx):
        if weight >= 2 and _on_cv(ctx, name, have, text) is None and name not in names:
            names.append(name)
    return names[:MAX_SKILLS]


def _typed(value: Any) -> Result:
    text = " ".join(str(value).split()) if value not in (None, "") else ""
    return (text or None), False


def _right_to_work(ctx: ScreeningContext) -> Result:
    answers = ctx.profile.get("right_to_work") or {}
    return _typed(answers.get((ctx.country_code or "").upper()))


def _requires_sponsorship(ctx: ScreeningContext) -> Result:
    return ("Yes" if ctx.needs_sponsorship else "No"), False


def _notice_period(ctx: ScreeningContext) -> Result:
    return _typed(ctx.profile.get("notice_period"))


def _earliest_start(ctx: ScreeningContext) -> Result:
    return _typed(ctx.profile.get("earliest_start"))


def _salary_expectation(ctx: ScreeningContext) -> Result:
    note = ctx.profile.get("salary_expectation_note")
    if note:
        return _typed(note)
    if ctx.salary_floor:
        return f"{ctx.currency} {ctx.salary_floor:,} minimum per year", False
    return None, False


def _relocation(ctx: ScreeningContext) -> Result:
    value = ctx.profile.get("willing_to_relocate")
    return (None, False) if value is None else (("Yes" if value else "No"), False)


def _work_mode(ctx: ScreeningContext) -> Result:
    return (", ".join(ctx.work_modes) or None), False


def _years(ctx: ScreeningContext) -> Result:
    years = int(experience_years(ctx.content))
    if years < 1:
        return None, True
    return f"{years} year{'s' if years != 1 else ''}", True


def _current_title(ctx: ScreeningContext) -> Result:
    entry = _current(ctx)
    return ((str(entry["title"]) if entry and entry.get("title") else None), True)


def _current_employer(ctx: ScreeningContext) -> Result:
    entry = _current(ctx)
    return ((str(entry["employer"]) if entry and entry.get("employer") else None), True)


def _key_skills(ctx: ScreeningContext) -> Result:
    skills = shared_skills(ctx)
    return (f"My relevant skills for this role are {_join(skills)}." if skills else None), True
def _why_this_role(ctx: ScreeningContext) -> Result:
    """A short draft from CV facts (title, employer, evidenced skills) and job facts (title, company). A suggestion only."""
    entry = _current(ctx)
    skills = shared_skills(ctx)[:3]
    if not entry or not entry.get("employer") or not skills:
        return None, True
    at = f" at {ctx.company}" if ctx.company else ""
    role = f" as {entry['title']}" if entry.get("title") else ""
    return (
        f"I am interested in the {ctx.job_title} role{at}. I currently work{role} at {entry['employer']}."
        f" The role asks for {_join(skills)}, which I have worked with."
    ), True
def _profile_link_items(ctx: ScreeningContext) -> list[dict[str, str]]:
    """Links saved in the agent settings first, then the CV contact links. Classified by host, tracking removed."""
    contact = ctx.content.get("contact") or {}
    raw = [*(ctx.profile.get("links") or []), *(contact.get("links") or [])]
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for value in raw:
        url = normalise_link(str(value))
        if url is None or url.lower() in seen:
            continue
        seen.add(url.lower())
        items.append({"kind": link_kind(url), "text": url})
    return items
def _profile_links(ctx: ScreeningContext) -> Result:
    return (", ".join(item["text"] for item in _profile_link_items(ctx)) or None), False
BUILDERS: dict[str, Callable[[ScreeningContext], Result]] = {
    "right_to_work": _right_to_work,
    "requires_sponsorship": _requires_sponsorship,
    "notice_period": _notice_period,
    "earliest_start": _earliest_start,
    "salary_expectation": _salary_expectation,
    "relocation": _relocation,
    "work_mode_preference": _work_mode,
    "years_experience": _years,
    "current_title": _current_title,
    "current_employer": _current_employer,
    "key_skills_for_role": _key_skills,
    "why_this_role": _why_this_role,
    "profile_links": _profile_links,
}


def _evidence_employer(ctx: ScreeningContext) -> dict[str, Any]:
    entry = _current(ctx)
    if not entry or not entry.get("employer"):
        return {}
    dates = " to ".join(str(v) for v in (entry.get("start"), "present" if entry.get("current") else entry.get("end")) if v)
    evidence = [{"kind": "employer", "text": str(entry["employer"])}]
    if entry.get("title"):
        evidence.append({"kind": "title", "text": str(entry["title"])})
    if dates:
        evidence.append({"kind": "dates", "text": dates})
    return {"evidence": evidence}
def _evidence_skills(ctx: ScreeningContext) -> dict[str, Any]:
    missing = missing_skills(ctx)
    evidence = [{"kind": "skill", "text": name} for name in shared_skills(ctx)]
    evidence += [{"kind": "not_on_cv", "text": f"{name} (not on your CV)"} for name in missing]
    return {"evidence": evidence, "missing": missing}
def _evidence_why(ctx: ScreeningContext) -> dict[str, Any]:
    return {**_evidence_employer(ctx), "suggested": True}
def _evidence_links(ctx: ScreeningContext) -> dict[str, Any]:
    return {"evidence": _profile_link_items(ctx)}
EXTRAS: dict[str, Callable[[ScreeningContext], dict[str, Any]]] = {
    "current_employer": _evidence_employer,
    "key_skills_for_role": _evidence_skills,
    "why_this_role": _evidence_why,
    "profile_links": _evidence_links,
}
def check_answer(text: str, ctx: ScreeningContext, known_names: frozenset[str] | None = None) -> dict[str, Any]:
    allow = [t for t in (ctx.company, ctx.job_title, "Hiring Team") if t]
    result = check_generated(text, build_source_facts(ctx.content), allow=allow, known_names=known_names)
    return {**result.as_dict(), "checked": True}


def draft_answers(ctx: ScreeningContext, known_names: frozenset[str] | None = None) -> list[dict[str, Any]]:
    """One entry per bank question. A guardrail failure empties the answer and sets needs_input."""
    answers: list[dict[str, Any]] = []
    for question in load_bank()["questions"]:
        text, checked = BUILDERS[question["builder"]](ctx)
        guardrail: dict[str, Any] = {"ok": True, "violations": [], "checked": False}
        if text is not None and checked:
            guardrail = check_answer(text, ctx, known_names)
            if not guardrail["ok"]:
                text = None
        extras = EXTRAS.get(question["builder"], lambda _ctx: {})(ctx) if (text is not None or question["builder"] == "key_skills_for_role") else {}
        answers.append(
            {
                "key": question["key"],
                "label": question["label"],
                "answer": text,
                "needs_input": text is None,
                "source": question["source"],
                "guardrail": guardrail,
                "edited": False,
                "evidence": list(extras.get("evidence", [])),
                "missing": list(extras.get("missing", [])),
                "suggested": bool(extras.get("suggested")) and text is not None,
                "approved": False,
            }
        )
    return answers
