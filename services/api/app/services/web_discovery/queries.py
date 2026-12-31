"""Search queries from closed-vocabulary signals only. Resume text, names, employers and contact details never reach this module."""
from __future__ import annotations
import logging
import re
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.ai.base import AIProviderError
from app.ai.factory import get_llm_provider
from app.ai.redact import redact_text
from app.models import AgentPreferences, ResumeProfile, Skill, User
from app.services.resume_parser import SENIORITY_LEVELS
from app.services.semantic_profile import _groups_for, clean_title, role_groups
logger = logging.getLogger(__name__)
MAX_QUERIES = 3
TEMPLATE_WORDS = {"jobs", "careers", "hiring", "roles", "open", "positions"}
_TOKEN = re.compile(r"[a-z0-9+#.]+")
_PLACE = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,39}$")
def tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.lower()))
def _place(value: str) -> str | None:
    value = (value or "").strip()
    if not _PLACE.match(value) or len(value.split()) > 3 or redact_text(value) != value:
        return None
    return value
def collect_signals(db: Session, user: User) -> dict[str, list[str]] | None:
    """Role labels, skills present in the skills table, one place and a seniority word. None without a resume."""
    resume = db.query(ResumeProfile).filter(ResumeProfile.owner_user_id == user.id).order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc()).first()
    if resume is None:
        return None
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    families = {family for group in role_groups() for family in group["families"]}
    labels = [label for label in [*(resume.target_roles or []), *(prefs.role_families if prefs else [])] if label in families]
    for raw in [*(resume.titles or []), *(prefs.titles if prefs else [])]:
        title = clean_title(raw)
        for role in _groups_for(title, None).values():
            if role:
                labels.append(role)
    roles = list(dict.fromkeys(label.lower() for label in labels))[:3]
    wanted = [skill for skill in dict.fromkeys(resume.extracted_skills or []) if skill]
    known = {row[0].lower(): row[0] for row in db.query(Skill.name).filter(func.lower(Skill.name).in_([s.lower() for s in wanted])).all()} if wanted else {}
    skills = [known[s.lower()].lower() for s in wanted if s.lower() in known][:3]
    place = next((p for p in (_place(v) for v in [*(prefs.cities if prefs else []), *(prefs.countries if prefs else [])]) if p), None)
    seniority = (resume.seniority or "") if (resume.seniority or "") in SENIORITY_LEVELS else ""
    return {"roles": roles, "skills": skills, "place": [place.lower()] if place else [], "seniority": [seniority.lower()] if seniority else []}
def template_queries(signals: dict[str, list[str]]) -> list[str]:
    roles, skills, place, seniority = signals["roles"], signals["skills"], signals["place"], signals["seniority"]
    queries: list[str] = []
    for role in roles[:2]:
        queries.append(" ".join([role, *seniority, "jobs", *place, "careers"]))
    if roles and skills:
        queries.append(" ".join([roles[0], *skills[:2], "jobs", *place]))
    elif skills:
        queries.append(" ".join([*skills[:2], "jobs", *place, "careers"]))
    return list(dict.fromkeys(queries))[:MAX_QUERIES]
def allowlist(signals: dict[str, list[str]]) -> set[str]:
    allowed = set(TEMPLATE_WORDS)
    for values in signals.values():
        for value in values:
            allowed |= tokens(value)
    return allowed
def _llm_queries(signals: dict[str, list[str]], allowed: set[str]) -> list[str] | None:
    provider = get_llm_provider()
    if provider is None:
        return None
    prompt = (
        f"Write up to {MAX_QUERIES} short web search queries that find company careers pages for a job seeker. "
        "Use only these words: " + ", ".join(sorted(allowed)) + ". Signals: "
        + "; ".join(f"{key}: {', '.join(values)}" for key, values in signals.items() if values)
    )
    schema = {"type": "object", "properties": {"queries": {"type": "array", "items": {"type": "string"}, "maxItems": MAX_QUERIES}}, "required": ["queries"]}
    try:
        raw = provider.complete_json(prompt, schema).get("queries")
    except AIProviderError:
        return None
    if not isinstance(raw, list) or not raw or len(raw) > MAX_QUERIES or not all(isinstance(q, str) and q.strip() for q in raw):
        return None
    if any(not tokens(q) <= allowed for q in raw):
        logger.info("web discovery: LLM phrasing rejected, using templates")
        return None
    return [" ".join(q.split()) for q in raw]
def build_queries(db: Session, user: User) -> list[str]:
    signals = collect_signals(db, user)
    if signals is None or not (signals["roles"] or signals["skills"]):
        return []
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    queries = template_queries(signals)
    if prefs is not None and prefs.use_ai:
        queries = _llm_queries(signals, allowlist(signals)) or queries
    cleaned = [redact_text(q) for q in queries]
    return list(dict.fromkeys(q for q in cleaned if q))[:MAX_QUERIES]
