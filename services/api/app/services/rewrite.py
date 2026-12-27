"""CV rewrite suggestions: deterministic rules first, optional AI refinement, guardrail on everything.

Rules only reuse the user's own words, so they cannot invent facts. An AI answer is accepted only when it validates
against the schema and passes the guardrail; otherwise the rules suggestion for that item is used. Only one bullet or
the summary plus public job data ever leaves the machine, after email, phone, URL, street and name redaction.
"""
from __future__ import annotations

import copy
import logging
import re
from typing import Any

from pydantic import BaseModel, Field

from app.ai.base import LLMProvider
from app.ai.redact import redact_text
from app.models import ResumeProfile
from app.services.guardrail import SourceFacts, build_source_facts, check_generated, experience_years
from app.services.resume_structure import parse_resume_structure
from app.services.spellcheck import _match_case, classify_variant

logger = logging.getLogger("skillradar.ai")

MAX_BULLETS = 60
MAX_AI_ITEMS = 8
MAX_TIPS = 5
MAX_SUMMARY_SKILLS = 5

# base, third person, gerund, past
_VERBS: tuple[tuple[str, str, str, str], ...] = (
    ("manage", "manages", "managing", "managed"), ("lead", "leads", "leading", "led"), ("build", "builds", "building", "built"),
    ("develop", "develops", "developing", "developed"), ("design", "designs", "designing", "designed"),
    ("deliver", "delivers", "delivering", "delivered"), ("create", "creates", "creating", "created"),
    ("implement", "implements", "implementing", "implemented"), ("maintain", "maintains", "maintaining", "maintained"),
    ("drive", "drives", "driving", "drove"), ("run", "runs", "running", "ran"), ("write", "writes", "writing", "wrote"),
    ("work", "works", "working", "worked"), ("support", "supports", "supporting", "supported"),
    ("improve", "improves", "improving", "improved"), ("reduce", "reduces", "reducing", "reduced"),
    ("increase", "increases", "increasing", "increased"), ("analyse", "analyses", "analysing", "analysed"),
    ("analyze", "analyzes", "analyzing", "analyzed"), ("coordinate", "coordinates", "coordinating", "coordinated"),
    ("own", "owns", "owning", "owned"), ("migrate", "migrates", "migrating", "migrated"),
    ("automate", "automates", "automating", "automated"), ("monitor", "monitors", "monitoring", "monitored"),
    ("mentor", "mentors", "mentoring", "mentored"), ("train", "trains", "training", "trained"),
    ("collaborate", "collaborates", "collaborating", "collaborated"), ("optimise", "optimises", "optimising", "optimised"),
    ("optimize", "optimizes", "optimizing", "optimized"), ("deploy", "deploys", "deploying", "deployed"),
    ("test", "tests", "testing", "tested"), ("review", "reviews", "reviewing", "reviewed"), ("plan", "plans", "planning", "planned"),
    ("establish", "establishes", "establishing", "established"), ("launch", "launches", "launching", "launched"),
    ("define", "defines", "defining", "defined"), ("provide", "provides", "providing", "provided"),
    ("ensure", "ensures", "ensuring", "ensured"), ("oversee", "oversees", "overseeing", "oversaw"),
    ("handle", "handles", "handling", "handled"), ("perform", "performs", "performing", "performed"),
    ("resolve", "resolves", "resolving", "resolved"), ("configure", "configures", "configuring", "configured"),
    ("integrate", "integrates", "integrating", "integrated"), ("administer", "administers", "administering", "administered"),
    ("operate", "operates", "operating", "operated"), ("organise", "organises", "organising", "organised"),
    ("organize", "organizes", "organizing", "organized"), ("produce", "produces", "producing", "produced"),
)
_GERUND_TO_PAST = {ing: past for _, _, ing, past in _VERBS}
_PRESENT_TO_PAST = {**{base: past for base, _, _, past in _VERBS}, **{third: past for _, third, _, past in _VERBS}}
_PAST_WORDS = frozenset(past for *_, past in _VERBS)
_FILLER = re.compile(r"\b(?:basically|really|very|just|actually|literally|simply|quite)\s+", re.IGNORECASE)
_RESPONSIBLE = re.compile(r"^(?:i\s+(?:was|am)\s+|was\s+|were\s+)?responsible\s+for\s+([A-Za-z]+ing)\b(.*)$", re.IGNORECASE | re.DOTALL)
_FIRST_PERSON = re.compile(r"^[Ii]\s+([A-Za-z]+)\b(.*)$", re.DOTALL)
_WORD_TOKEN = re.compile(r"[A-Za-z]+")


class AIText(BaseModel):
    text: str = Field(min_length=1, max_length=600)


# ------------------------------------------------------------------- content
def content_from_profile(profile: ResumeProfile) -> dict[str, Any]:
    """Structured CV content from the stored resume text. Strings only, no extra data."""
    structure = parse_resume_structure(profile.extracted_text or "")
    contact = structure.get("contact") or {}
    skills = list(structure.get("skills") or []) or [str(s) for s in (profile.extracted_skills or [])]
    return {
        "contact": {k: contact.get(k) for k in ("name", "email", "phone", "location")} | {"links": list(contact.get("links") or [])},
        "summary": structure.get("summary") or "",
        "experience": [
            {
                "title": e.get("title"), "employer": e.get("employer"), "location": e.get("location"),
                "start": e.get("start"), "end": e.get("end"), "current": bool(e.get("current")), "bullets": list(e.get("bullets") or []),
            }
            for e in structure.get("experience") or []
        ],
        "education": [{"text": e["text"], "has_degree": bool(e.get("has_degree"))} for e in structure.get("education") or []],
        "skills": skills[:80],
        "certifications": list(structure.get("certifications") or []),
        "projects": list(structure.get("projects") or []),
    }


def get_at_path(content: dict[str, Any], path: str) -> str | None:
    """Current text at a suggestion path. 'skills' is the comma-joined skills list."""
    try:
        if path == "summary":
            return str(content.get("summary") or "")
        if path == "skills":
            return ", ".join(content.get("skills") or [])
        match = re.fullmatch(r"experience\.(\d+)\.bullets\.(\d+)", path)
        if match:
            return str(content["experience"][int(match.group(1))]["bullets"][int(match.group(2))])
    except (IndexError, KeyError, TypeError):
        return None
    return None


def apply_at_path(content: dict[str, Any], path: str, text: str) -> dict[str, Any]:
    """Return a copy of content with text written at path. Raises ValueError for an unknown path."""
    updated = copy.deepcopy(content)
    if path == "summary":
        updated["summary"] = text
    elif path == "skills":
        updated["skills"] = [s.strip() for s in text.split(",") if s.strip()]
    else:
        match = re.fullmatch(r"experience\.(\d+)\.bullets\.(\d+)", path)
        if not match:
            raise ValueError("unknown path")
        try:
            updated["experience"][int(match.group(1))]["bullets"][int(match.group(2))] = text
        except (IndexError, KeyError, TypeError) as exc:
            raise ValueError("unknown path") from exc
    return updated


def order_skills(skills: list[str], target: dict[str, Any] | None) -> list[str]:
    """Skills the user already has that the target asks for come first. Nothing is added or removed."""
    if not target:
        return list(skills)
    wanted = {k["name"].lower(): k["weight"] for k in target.get("keywords", [])}
    return sorted(skills, key=lambda s: -wanted.get(s.lower(), 0)) if any(s.lower() in wanted for s in skills) else list(skills)


# --------------------------------------------------------------------- rules
def _capitalise(text: str) -> str:
    return text[:1].upper() + text[1:]


def rules_bullet(text: str, ended: bool, variant: str) -> tuple[str, list[str]]:
    """Deterministic clean-up of one bullet using only the user's own words."""
    result = text.strip()
    reasons: list[str] = []
    match = _RESPONSIBLE.match(result)
    if match and match.group(1).lower() in _GERUND_TO_PAST:
        result = _capitalise(_GERUND_TO_PAST[match.group(1).lower()] + match.group(2))
        reasons.append("Starts with the action instead of 'responsible for'.")
    else:
        match = _FIRST_PERSON.match(result)
        if match and (match.group(1).lower() in _PAST_WORDS or match.group(1).lower().endswith("ed")):
            result = _capitalise(match.group(1) + match.group(2))
            reasons.append("Removed the first-person 'I'.")
    stripped = _FILLER.sub("", result)
    if stripped != result:
        result = stripped
        reasons.append("Removed filler words.")
    result, variant_changed = _normalise_variant(result, variant)
    if variant_changed:
        reasons.append(f"Spelling set to {variant}.")
    first = _WORD_TOKEN.match(result)
    if ended and first and first.group(0).lower() in _PRESENT_TO_PAST and first.group(0).lower() not in _PAST_WORDS:
        result = _match_case(first.group(0), _PRESENT_TO_PAST[first.group(0).lower()]) + result[first.end():]
        reasons.append("This role has ended, so past tense reads correctly.")
    result = _capitalise(re.sub(r"\s{2,}", " ", result).strip()) if text.strip()[:1].isupper() else re.sub(r"\s{2,}", " ", result).strip()
    return result, reasons if result != text.strip() else []


def _normalise_variant(text: str, variant: str) -> tuple[str, bool]:
    wanted_side = "uk" if variant == "en-GB" else "us"
    changed = False

    def swap(match: re.Match[str]) -> str:
        nonlocal changed
        word = match.group(0)
        if word[:1].isupper() and match.start() > 0:  # keep proper nouns as typed
            return word
        found = classify_variant(word)
        if found is None or found[0] == wanted_side or found[1] == word.lower():
            return word
        changed = True
        return _match_case(word, found[1])

    return _WORD_TOKEN.sub(swap, text), changed


def rules_summary(content: dict[str, Any], target: dict[str, Any] | None) -> tuple[str, str] | None:
    """A short profile rebuilt only from facts in the content: latest title, years of dated work, skills."""
    entries = content.get("experience") or []
    title = next((e["title"] for e in entries if e.get("title")), None)
    years = int(experience_years(content))
    skills = order_skills([s for s in content.get("skills") or [] if s], target)[:MAX_SUMMARY_SKILLS]
    if not title and not years and not skills:
        return None
    text = title or "Professional"
    if years >= 1:
        text += f" with {years} year{'s' if years != 1 else ''} of experience"
    if skills:
        listed = skills[0] if len(skills) == 1 else ", ".join(skills[:-1]) + " and " + skills[-1]
        text += (", skilled in " if years >= 1 else " skilled in ") + listed
    reason = "Rebuilt from your latest job title, dated work history and skills only."
    if target and any(s.lower() in {k["name"].lower() for k in target.get("keywords", [])} for s in skills):
        reason += " Skills the target asks for and you already list come first."
    return text + ".", reason


# ----------------------------------------------------------------------- AI
def strip_name_tokens(text: str, names: list[str]) -> str:
    """Remove every token of the user's own names (contact name, display name) from text."""
    tokens = {t for name in names for t in re.findall(r"[^\W\d_]{2,}", name or "", re.UNICODE)}
    for token in sorted(tokens, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(token)}(?!\w)", "", text, flags=re.IGNORECASE)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _prompt(task: str, text: str, names: list[str], job: dict[str, Any] | None) -> str:
    lines = [
        task,
        "Keep every fact exactly. Do not add tools, employers, numbers, dates, job titles, degrees or qualifications that are not in the text.",
        'Respond with JSON only: {"text": "<rewritten text>"}.',
    ]
    if job:
        lines.append(f"Target job title: {job['title']}. Public skills asked for: {', '.join(job['skills'])}. Mention one of them only if the text already does.")
    lines.append("TEXT: " + strip_name_tokens(redact_text(text), names))  # redact first so an email is removed whole, not left as ".@."
    return redact_text("\n".join(lines))


def _try_ai(providers: list[LLMProvider | None], prompt: str, facts: SourceFacts, known_names: frozenset[str] | None = None) -> str | None:
    for provider in providers:
        if provider is None:
            continue
        try:
            raw = provider.complete_json(prompt, AIText.model_json_schema())
            text = re.sub(r"\s+", " ", AIText.model_validate(raw).text).strip()
            if not text or not check_generated(text, facts, known_names=known_names).ok:
                logger.warning("ai rewrite rejected", extra={"parser": getattr(provider, "name", "unknown"), "error_class": "GuardrailOrEmpty"})
                continue
            return text
        except Exception as exc:  # noqa: BLE001  (timeout, HTTP, invalid JSON or schema: use rules)
            logger.warning("ai rewrite degraded", extra={"parser": getattr(provider, "name", "unknown"), "error_class": type(exc).__name__})
    return None


# --------------------------------------------------------------- generation
def _suggestion(
    path: str, section: str, before: str, after: str, reasons: list[str], mode: str, facts: SourceFacts, known_names: frozenset[str] | None = None
) -> dict[str, Any]:
    result = check_generated(after, facts, known_names=known_names)
    return {
        "path": path, "section": section, "before": before, "after": after, "reason": " ".join(reasons) or "Reworded.",
        "mode": mode, "status": "pending" if result.ok else "blocked", "guardrail": result.as_dict(),
    }


def generate_suggestions(
    content: dict[str, Any],
    *,
    variant: str,
    target: dict[str, Any] | None = None,
    job: dict[str, Any] | None = None,
    use_ai: bool = False,
    llm: LLMProvider | None = None,
    fallback: LLMProvider | None = None,
    names: list[str] | None = None,
    known_names: frozenset[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Return (suggestions, tips). Tips are advice and never rewritten text."""
    names = names or []
    facts = build_source_facts(content)
    providers = [llm, fallback] if use_ai else []
    ai_budget = MAX_AI_ITEMS
    suggestions: list[dict[str, Any]] = []
    tips: list[dict[str, str]] = []

    summary_before = str(content.get("summary") or "")
    summary_after, summary_reason, summary_mode = None, [], "rules"
    if providers and summary_before.strip() and ai_budget > 0:
        ai_budget -= 1
        ai_text = _try_ai(providers, _prompt("Rewrite this CV personal profile in two or three plain sentences, in UK English.", summary_before, names, job), facts, known_names)
        if ai_text:
            summary_after, summary_reason, summary_mode = ai_text, ["Tightened by the AI model and checked against your CV facts."], "ai"
    if summary_after is None:
        rebuilt = rules_summary(content, target)
        if rebuilt:
            summary_after, summary_reason = rebuilt[0], [rebuilt[1]]
    if summary_after and summary_after.strip() != summary_before.strip():
        suggestions.append(_suggestion("summary", "summary", summary_before, summary_after, summary_reason, summary_mode, facts, known_names))

    seen = 0
    for i, entry in enumerate(content.get("experience") or []):
        for j, bullet in enumerate(entry.get("bullets") or []):
            if not str(bullet).strip() or seen >= MAX_BULLETS:
                continue
            seen += 1
            path = f"experience.{i}.bullets.{j}"
            before = str(bullet)
            if providers and ai_budget > 0:
                ai_budget -= 1
                ai_text = _try_ai(providers, _prompt("Rewrite this CV bullet to start with a past-tense action verb and be concise, in UK English.", before, names, job), facts, known_names)
                if ai_text and ai_text != before.strip():
                    suggestions.append(_suggestion(path, "experience", before, ai_text, ["Reworded by the AI model and checked against your CV facts."], "ai", facts, known_names))
                    continue
            after, reasons = rules_bullet(before, not entry.get("current"), variant)
            if after != before.strip():
                suggestions.append(_suggestion(path, "experience", before, after, reasons, "rules", facts, known_names))
            if not re.search(r"\d", before) and len(tips) < MAX_TIPS:
                tips.append({"path": path, "tip": "Add a number if you have one, such as team size, time saved, users or volume. Only use figures you can support."})

    skills = [s for s in content.get("skills") or [] if s]
    ordered = order_skills(skills, target)
    if ordered != skills:
        suggestions.append(
            _suggestion("skills", "skills", ", ".join(skills), ", ".join(ordered), ["Skills the target asks for and you already list now come first."], "rules", facts, known_names)
        )
    return suggestions, tips
