"""Role-family assessment: which roles a resume supports, with evidence, tiers and gaps. Rules only.
`assess` is pure (plain dataclasses in, plain dataclasses out) so a recruiter feature can reuse it later.
Resume text is scanned in memory and never stored, logged or embedded."""
from __future__ import annotations
import logging
import math
import re
from dataclasses import dataclass, field
from typing import Any
from sqlalchemy.orm import Session
from app.ai.redact import redact_text
from app.models import AgentPreferences, ResumeProfile
from app.services.career_taxonomy import Family, Taxonomy, Term, boundary_pattern
from app.services.classifier import SKILL_CATALOG
from app.services.fit_scale import to_percent
from app.services.guardrail import check_generated, build_source_facts
from app.services.job_role_index import JobRoleIndex
from app.services.profile_overview import _resources
from app.services.semantic_profile import build_semantic_profile, clean_title
logger = logging.getLogger(__name__)
STRONG_MIN = 60
STRETCH_MIN = 35
MIN_EVIDENCE = 2
MIN_STRONG_CORE = 3
TITLE_WEIGHT, CORE_WEIGHT, SUPPORT_WEIGHT = 0.35, 0.45, 0.20
ADJACENCY_BONUS = 0.05
ONE_MENTION, REPEATED_MENTION = 0.7, 1.0
MAX_ACHIEVEMENTS = 2
ACHIEVEMENT_CHARS = 160
MAX_GAPS = 5
COVERAGE_CAP = 5  # a long term list must not make a family unreachable
TIER_NOTES = {
    "strong": "Strong match: your resume has direct evidence.",
    "stretch": "Stretch role: partly evidenced, here is what is missing.",
    "pick": "Your pick: not enough evidence in your resume yet, here is what is missing.",
    "none": "Not enough evidence yet.",
}
_BULLET = re.compile(r"^[\s\-\u2022\u00b7\u25aa\*\u2013\u2014>]+")
KNOWN_SKILLS = frozenset({n.lower() for n in SKILL_CATALOG} | {a.strip().lower() for _, (_, aliases) in SKILL_CATALOG.items() for a in aliases})
@dataclass(frozen=True)
class ResumeFacts:
    titles: tuple[str, ...]  # most recent first
    text: str
    skills: tuple[str, ...] = ()
@dataclass
class Evidence:
    titles: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    achievements: list[str] = field(default_factory=list)
@dataclass
class Gap:
    term: str
    jobs_asking: int | None
@dataclass
class RoleAssessment:
    family: Family
    score: int
    tier: str  # strong | stretch | none
    evidence: Evidence
    why: str
    gaps: list[Gap]
    confidence_note: str
    core_found: int
    title_match: str | None  # latest | earlier | None
def facts_from_resume(resume: ResumeProfile, prefs: AgentPreferences | None = None) -> ResumeFacts:
    """Titles come from the resume only (agent-preference titles are intent, not evidence)."""
    titles: list[str] = []
    for raw in resume.titles or []:
        title = clean_title(raw)
        if title and title.lower() not in {t.lower() for t in titles}:
            titles.append(title)
    return ResumeFacts(titles=tuple(titles[:8]), text=resume.extracted_text or "", skills=tuple(s for s in resume.extracted_skills or [] if s))
def _found_forms(term: Term, text: str) -> list[str]:
    return [m.group(0) for m in term.pattern.finditer(text)]
def _coverage(terms: tuple[Term, ...], text: str) -> tuple[float, list[str]]:
    if not terms:
        return 0.0, []
    total, found = 0.0, []
    for term in terms:
        hits = _found_forms(term, text)
        if hits:
            total += REPEATED_MENTION if len(hits) >= 2 else ONE_MENTION
            found.append(next((f for f in term.forms if f.lower() == hits[0].lower()), term.name))
    return min(1.0, total / min(len(terms), COVERAGE_CAP)), found
def _title_pattern(family: Family) -> re.Pattern[str]:
    return boundary_pattern(family.title_patterns)
def _title_signal(family: Family, titles: tuple[str, ...], text: str) -> tuple[float, str | None, list[str]]:
    pattern = _title_pattern(family)
    lowered = text.lower()
    matched = [(i, t) for i, t in enumerate(titles) if t.lower() in lowered and pattern.search(t)]
    if not matched:
        return 0.0, None, []
    latest = matched[0][0] == 0
    return (1.0, "latest", [t for _, t in matched]) if latest else (0.6, "earlier", [t for _, t in matched])
def _achievements(family: Family, text: str) -> list[str]:
    found: list[str] = []
    for raw in re.split(r"[\r\n]+", text):
        line = _BULLET.sub("", raw).strip()
        if len(line) < 20 or not any(term.pattern.search(line) for term in family.core_terms):
            continue
        clean = redact_text(line[:ACHIEVEMENT_CHARS]).strip()
        if clean and clean not in found:
            found.append(clean)
        if len(found) >= MAX_ACHIEVEMENTS:
            break
    return found
def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
def _why(label: str, title_match: str | None, titles: list[str], skills: list[str]) -> str:
    parts: list[str] = []
    if title_match == "latest":
        parts.append(f"Your latest title, {titles[0]}, matches this role.")
    elif title_match == "earlier":
        parts.append(f"An earlier title, {titles[0]}, matches this role.")
    if skills:
        parts.append(f"You list {_join(skills[:5])}, which this role asks for.")
    return " ".join(parts) or f"Your resume has little direct evidence for {label.lower()} yet."
def _gaps(family: Family, text: str, index: JobRoleIndex) -> list[Gap]:
    missing = [t for t in family.core_terms if not t.pattern.search(text)]
    gaps = [Gap(t.name, index.jobs_asking(t.name, family.id) if t.name.lower() in KNOWN_SKILLS else None) for t in missing]
    return gaps[:MAX_GAPS]
def assess(facts: ResumeFacts, taxonomy: Taxonomy, job_index: JobRoleIndex) -> list[RoleAssessment]:
    base: dict[str, tuple[float, float, Evidence, str | None, int]] = {}
    for family in taxonomy.families:
        title_signal, title_match, titles = _title_signal(family, facts.titles, facts.text)
        core_cov, core_found = _coverage(family.core_terms, facts.text)
        supp_cov, supp_found = _coverage(family.supporting_terms, facts.text)
        raw = TITLE_WEIGHT * title_signal + CORE_WEIGHT * core_cov + SUPPORT_WEIGHT * supp_cov
        evidence = Evidence(titles=titles, skills=[*core_found, *supp_found], achievements=_achievements(family, facts.text) if core_found else [])
        base[family.id] = (raw, raw, evidence, title_match, len(core_found))
    def qualifies_strong(raw: float, evidence: Evidence, title_match: str | None, core: int) -> bool:
        return to_percent(raw) >= STRONG_MIN and len(evidence.titles) + len(evidence.skills) >= MIN_EVIDENCE and (title_match is not None or core >= MIN_STRONG_CORE)
    strong_ids = {fid for fid, (raw, _, ev, tm, core) in base.items() if qualifies_strong(raw, ev, tm, core)}
    results: list[RoleAssessment] = []
    for family in taxonomy.families:
        raw, _, evidence, title_match, core = base[family.id]
        bonus = ADJACENCY_BONUS if any(a in strong_ids for a in family.adjacent_from) else 0.0
        score = to_percent(min(1.0, raw + bonus))
        count = len(evidence.titles) + len(evidence.skills)
        if family.id in strong_ids:
            tier = "strong"  # decided on the score without the bonus, so adjacency never lifts a family to strong
        elif score >= STRETCH_MIN and count >= MIN_EVIDENCE:
            tier = "stretch"
        else:
            tier = "none"
        results.append(RoleAssessment(
            family=family, score=score, tier=tier, evidence=evidence,
            why=_why(family.label, title_match, evidence.titles, evidence.skills), gaps=_gaps(family, facts.text, job_index),
            confidence_note=TIER_NOTES[tier], core_found=core, title_match=title_match,
        ))
    return results
# ---------------------------------------------------------------- optional LLM phrasing
MAX_PHRASED = 6
MAX_WHY_CHARS = 240
def phrase_why(llm: Any, label: str, matched: list[str]) -> str | None:
    """Rephrase the skills sentence. The model sees only the family label and matched term names, never resume text.
    Anything that fails the guardrail (an invented skill, employer, number) or errors out returns None: keep the template."""
    if llm is None or not matched:
        return None
    prompt = (
        f"Write one plain sentence, at most 30 words, telling a job seeker why their resume suits the role '{label}'. "
        f"Use only these skills they list: {', '.join(matched[:5])}. Do not add other skills, employers, numbers or claims. "
        'Reply as JSON: {"why": "..."}'
    )
    try:
        text = str(llm.complete_json(prompt, {"type": "object", "properties": {"why": {"type": "string"}}, "required": ["why"]}).get("why", "")).strip()
        facts = build_source_facts({"summary": label, "skills": matched})
        if not text or len(text) > MAX_WHY_CHARS or not check_generated(text, facts).ok:
            return None
        return text
    except Exception as exc:  # noqa: BLE001  (timeout, HTTP, invalid JSON: use the template)
        logger.warning("career why phrasing degraded: %s", type(exc).__name__)
        return None
def _apply_phrasing(llm: Any, shown: list[tuple[str, RoleAssessment]]) -> None:
    for tier, a in shown[:MAX_PHRASED]:
        if tier not in ("strong", "stretch"):
            continue
        sentence = phrase_why(llm, a.family.label, a.evidence.skills)
        if sentence:
            head = "" if a.why.startswith("You list") else a.why.split(" You list")[0].strip() + " "
            a.why = head + sentence
# ---------------------------------------------------------------- orchestration (database side)
TIER_RANK = {"strong": 0, "stretch": 1, "pick": 2, "none": 3}
STEPS = [
    {"id": "resume", "label": "Upload your resume so roles can be matched to what you have done", "href": "/resume"},
    {"id": "ats", "label": "Check your resume's ATS score", "href": "/resume"},
    {"id": "preferences", "label": "Set your job preferences", "href": "/agent"},
]
def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
def _similarities(embedder: Any, facts: ResumeFacts, families: list[Family]) -> dict[str, float] | None:
    """Skill names and titles only; any failure leaves the order unchanged."""
    try:
        vectors = embedder.embed([", ".join([*facts.skills, *facts.titles]), *[", ".join([f.label, *[t.name for t in f.core_terms]]) for f in families]])
        return {f.id: _cosine(vectors[0], vectors[i + 1]) for i, f in enumerate(families)}
    except Exception as exc:
        logger.warning("career role embeddings unavailable: %s", type(exc).__name__)
        return None
def _item(a: RoleAssessment | None, family: Family, index: JobRoleIndex, tier: str, pinned: bool, hidden: bool, resources: dict[str, list[Any]], needs_resume: bool = False) -> dict[str, Any]:
    gaps = a.gaps if a else [Gap(t.name, index.jobs_asking(t.name, family.id) if t.name.lower() in KNOWN_SKILLS else None) for t in family.core_terms][:MAX_GAPS]
    return {
        "id": family.id, "label": family.label, "summary": family.summary, "tier": tier,
        "score": a.score if a and not needs_resume else None, "pinned": pinned, "hidden": hidden,
        "why": a.why if a and not needs_resume else "Add a resume to see how well you fit this role.",
        "confidence_note": TIER_NOTES.get(tier, "Explore this role. Add a resume to see your fit.") if not needs_resume else "Your pick: add a resume to see your fit.",
        "evidence": {"titles": a.evidence.titles, "skills": a.evidence.skills, "achievements": a.evidence.achievements} if a and not needs_resume else {"titles": [], "skills": [], "achievements": []},
        "gaps": [{"term": g.term, "jobs_asking": g.jobs_asking, "resources": [
            {"title": r.title, "url": r.url, "provider": r.provider, "type": r.type, "is_free": r.is_free, "est_hours": r.est_hours}
            for r in resources.get(g.term.lower(), [])[:3]]} for g in gaps],
        "open_jobs": index.open_count(family.id), "salary": index.salary(family.id),
    }
def build_career_roles(db: Session, resume: ResumeProfile | None, prefs: AgentPreferences | None, states: dict[str, str], taxonomy: Taxonomy, index: JobRoleIndex, embedder: Any = None, llm: Any = None) -> dict[str, Any]:
    base = {"taxonomy_version": taxonomy.version, "mode": "rules", "open_jobs_total": len({j.id for j in index.jobs})}
    if resume is None:
        explore = sorted((f for f in taxonomy.families if states.get(f.id) != "hidden"), key=lambda f: (-index.open_count(f.id), f.label))
        resources = _resources(db, [t.name for f in explore for t in f.core_terms[:MAX_GAPS]])
        return {
            **base, "needs_resume": True, "steps": STEPS,
            "items": [_item(None, f, index, "pick", True, False, resources, True) for f in explore if states.get(f.id) == "pinned"],
            "explore": [_item(None, f, index, "explore", False, False, resources, True) for f in explore if states.get(f.id) != "pinned"],
            "hidden": [_item(None, f, index, "none", False, True, {}, True) for f in taxonomy.families if states.get(f.id) == "hidden"],
            "not_enough_evidence": [],
        }
    facts = facts_from_resume(resume, prefs)
    assessed = {a.family.id: a for a in assess(facts, taxonomy, index)}
    shown: list[tuple[str, RoleAssessment]] = []
    hidden: list[RoleAssessment] = []
    unclaimed: list[RoleAssessment] = []
    for family in taxonomy.families:
        a = assessed[family.id]
        state = states.get(family.id)
        if state == "hidden":
            hidden.append(a)
        elif a.tier in ("strong", "stretch"):
            shown.append((a.tier, a))
        elif state == "pinned":
            shown.append(("pick", a))
        else:
            unclaimed.append(a)
    sims = _similarities(embedder, facts, [a.family for _, a in shown]) if embedder and len(shown) > 1 else None
    shown.sort(key=lambda ta: (TIER_RANK[ta[0]], -ta[1].score, -(sims or {}).get(ta[1].family.id, 0.0), ta[1].family.label))
    unclaimed.sort(key=lambda a: (-a.score, a.family.label))
    if llm is not None:
        _apply_phrasing(llm, shown)
    terms = [g.term for _, a in shown for g in a.gaps]
    resources = _resources(db, terms)
    return {
        **base, "mode": "rules+embeddings" if sims is not None else "rules", "needs_resume": False, "steps": [],
        "items": [_item(a, a.family, index, tier, states.get(a.family.id) == "pinned", False, resources) for tier, a in shown],
        "hidden": [_item(a, a.family, index, a.tier, False, True, {}) for a in hidden],
        "not_enough_evidence": [_item(a, a.family, index, "none", False, False, {}) for a in unclaimed],
        "explore": [],
    }
