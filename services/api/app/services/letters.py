"""Cover letters and recruiter emails for one job, built only from the user's own CV content.
The rules template is the baseline and the fallback. An AI answer is used only when it validates and passes the
guardrail. The prompt carries public job data, skill names, a number of years and the latest title; the user's name,
employers, contact details and CV text never leave the machine ({{NAME}} is filled in locally).
"""
from __future__ import annotations
import logging
import re
from typing import Any
from pydantic import BaseModel, Field
from app.ai.base import LLMProvider
from app.ai.redact import redact_text
from app.services.guardrail import GuardrailResult, build_source_facts, check_generated, experience_years
from app.services.rewrite import strip_name_tokens
logger = logging.getLogger("skillradar.ai")
KINDS = ("cover_letter", "recruiter_email")
MAX_LETTER_SKILLS = 3
MAX_LETTER_BULLET = 200
SALUTATION = "Dear Hiring Team,"
NAME_PLACEHOLDER = "{{NAME}}"
class LetterGuardrailError(Exception):
    """The rules template itself failed the guardrail. Carries violation kinds only, never text."""
    def __init__(self, kinds: list[str]) -> None:
        super().__init__("letter template failed the guardrail")
        self.kinds = kinds
class AILetter(BaseModel):
    subject: str = Field(default="", max_length=200)
    body: str = Field(min_length=40, max_length=3000)
def _recent_bullet(entry: dict[str, Any], skills: list[str]) -> str | None:
    """One verbatim bullet of the most recent role, preferring one that names a skill the job asks for. Cut at 200 characters."""
    bullets = [re.sub(r"\s+", " ", str(b)).strip() for b in entry.get("bullets") or [] if str(b).strip()]
    if not bullets:
        return None
    wanted = [re.compile(r"(?<![\w+#.])" + re.escape(s.lower()) + r"(?![\w+#])") for s in skills]
    chosen = next((b for b in bullets if any(w.search(b.lower()) for w in wanted)), bullets[0])
    if len(chosen) > MAX_LETTER_BULLET:
        chosen = chosen[:MAX_LETTER_BULLET].rsplit(" ", 1)[0].rstrip(" ,;:.-")
    return chosen.rstrip(".")


def letter_context(content: dict[str, Any], job: Any) -> dict[str, Any]:
    """Facts for a letter: job title, company, the job's skills the user has, years and the most recent title."""
    have = {str(s).strip().lower(): str(s).strip() for s in content.get("skills") or [] if str(s).strip()}
    ranked = sorted(
        ((3 if row.is_core else 2 if row.is_required else 1, row.skill.name) for row in job.skills or [] if row.skill),
        key=lambda pair: (-pair[0], pair[1]),
    )
    skills: list[str] = []
    for _, name in ranked:
        if name.lower() in have and have[name.lower()] not in skills:
            skills.append(have[name.lower()])
    experience = [e for e in content.get("experience") or [] if e.get("title")]
    current = next((e for e in experience if e.get("current")), experience[0] if experience else None)
    employer = str(current.get("employer") or "").strip() if current else ""
    years = int(experience_years(content))
    contact = content.get("contact") or {}
    return {
        "title": job.title,
        "company": job.company.name if job.company else None,
        "skills": skills[:MAX_LETTER_SKILLS],
        "years": years if years >= 1 else None,
        "recent_title": str(current["title"]) if current else None,
        "recent_employer": employer or None,
        "recent_bullet": _recent_bullet(current, skills) if current else None,
        "name": str(contact.get("name") or "").strip(),
    }
def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
def _at(ctx: dict[str, Any]) -> str:
    return f" at {ctx['company']}" if ctx["company"] else ""
def _strengths(ctx: dict[str, Any]) -> list[str]:
    sentences = []
    if ctx["recent_title"] and ctx.get("recent_employer"):
        sentences.append(f"Most recently I worked as {ctx['recent_title']} at {ctx['recent_employer']}.")
        if ctx.get("recent_bullet"):
            sentences.append(f"In that role: {ctx['recent_bullet']}.")
    elif ctx["recent_title"]:
        sentences.append(f"My most recent job title is {ctx['recent_title']}.")
    if ctx["years"]:
        sentences.append(f"I have {ctx['years']} year{'s' if ctx['years'] != 1 else ''} of dated work history.")
    if ctx["skills"]:
        sentences.append(f"I have hands-on experience with {_join(ctx['skills'])}, which the role asks for.")
    return sentences
def template_cover_letter(ctx: dict[str, Any]) -> tuple[str, str]:
    paragraphs = [SALUTATION, f"I am writing to apply for the {ctx['title']} role{_at(ctx)}."]
    strengths = _strengths(ctx)
    if strengths:
        paragraphs.append(" ".join(strengths))
    paragraphs.append("I would welcome the chance to discuss how I can contribute to your team. Thank you for considering my application.")
    paragraphs.append("Yours faithfully,\n" + (ctx["name"] or ""))
    return f"Application for {ctx['title']}", "\n\n".join(p.strip() for p in paragraphs)
def template_recruiter_email(ctx: dict[str, Any]) -> tuple[str, str]:
    paragraphs = [SALUTATION, f"I am applying for the {ctx['title']} role{_at(ctx)} and have attached my application documents."]
    if ctx["skills"]:
        paragraphs.append(f"My background includes {_join(ctx['skills'])}, which the role asks for.")
    paragraphs.append("Please let me know if you need anything else from me. I would be glad to talk at a time that suits you.")
    paragraphs.append("Kind regards,\n" + (ctx["name"] or ""))
    return f"Application for {ctx['title']}", "\n\n".join(p.strip() for p in paragraphs)
_TEMPLATES = {"cover_letter": template_cover_letter, "recruiter_email": template_recruiter_email}
def allowed_terms(ctx: dict[str, Any]) -> list[str]:
    return [t for t in (ctx["company"], ctx["title"], "Hiring Team") if t]
def check_letter(
    subject: str, body: str, content: dict[str, Any], ctx: dict[str, Any], known_names: frozenset[str] | None = None
) -> GuardrailResult:
    facts = build_source_facts(content)
    allow = allowed_terms(ctx)
    result = check_generated(f"{subject}\n{body}", facts, allow=allow, known_names=known_names)
    return result
def _prompt(kind: str, ctx: dict[str, Any], names: list[str]) -> str:
    what = "a cover letter" if kind == "cover_letter" else "a short email to a recruiter"
    lines = [
        f"Write {what} in British English for a job application. Keep it under 220 words.",
        "Use only the facts below. Do not add employers, tools, numbers, dates, degrees, qualifications or job titles that are not listed.",
        'Respond with JSON only: {"subject": "<subject line>", "body": "<text>"}.',
        f"Start the body with '{SALUTATION}' and end with a sign-off followed by {NAME_PLACEHOLDER} on its own line.",
        f"Job title: {ctx['title']}.",
    ]
    if ctx["company"]:
        lines.append(f"Company: {ctx['company']}.")
    if ctx["skills"]:
        lines.append(f"Skills the candidate has that the job asks for: {', '.join(ctx['skills'])}.")
    if ctx["years"]:
        lines.append(f"Years of work history: {ctx['years']}.")
    if ctx["recent_title"]:
        lines.append(f"Most recent job title: {ctx['recent_title']}.")
    return strip_name_tokens(redact_text("\n".join(lines)), names)
def _try_ai(
    providers: list[LLMProvider | None], prompt: str, content: dict[str, Any], ctx: dict[str, Any], known_names: frozenset[str] | None = None
) -> tuple[str, str] | None:
    for provider in providers:
        if provider is None:
            continue
        try:
            raw = provider.complete_json(prompt, AILetter.model_json_schema())
            parsed = AILetter.model_validate(raw)
            body = parsed.body.replace(NAME_PLACEHOLDER, ctx["name"]).strip()
            subject = re.sub(r"\s+", " ", parsed.subject).strip() or f"Application for {ctx['title']}"
            if NAME_PLACEHOLDER in body or not check_letter(subject, body, content, ctx, known_names).ok:
                logger.warning("ai letter rejected", extra={"parser": getattr(provider, "name", "unknown"), "error_class": "GuardrailOrPlaceholder"})
                continue
            return subject, body
        except Exception as exc:  # noqa: BLE001  (timeout, HTTP, invalid JSON or schema: use the template)
            logger.warning("ai letter degraded", extra={"parser": getattr(provider, "name", "unknown"), "error_class": type(exc).__name__})
    return None
def generate_letter(
    kind: str,
    content: dict[str, Any],
    job: Any,
    *,
    use_ai: bool = False,
    llm: LLMProvider | None = None,
    fallback: LLMProvider | None = None,
    names: list[str] | None = None,
    known_names: frozenset[str] | None = None,
) -> tuple[str, str, str, dict[str, Any]]:
    """Return (subject, body, mode, guardrail). Raises LetterGuardrailError if even the template fails the guardrail."""
    ctx = letter_context(content, job)
    if use_ai:
        ai = _try_ai([llm, fallback], _prompt(kind, ctx, [*(names or []), ctx["name"]]), content, ctx, known_names)
        if ai is not None:
            return ai[0], ai[1], "ai", check_letter(ai[0], ai[1], content, ctx, known_names).as_dict()
    subject, body = _TEMPLATES[kind](ctx)
    result = check_letter(subject, body, content, ctx, known_names)
    if not result.ok and ctx.get("recent_bullet"):
        # The verbatim bullet is the only new free text; drop it before giving up.
        ctx = {**ctx, "recent_bullet": None}
        subject, body = _TEMPLATES[kind](ctx)
        result = check_letter(subject, body, content, ctx, known_names)
    if not result.ok:
        raise LetterGuardrailError(sorted({v["kind"] for v in result.violations}))
    return subject, body, "rules", result.as_dict()
