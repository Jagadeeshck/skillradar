"""Resume score and ATS-readiness score for a stored resume. Deterministic, rule based, explainable.

Both scores are estimates from SkillRadar's own checks, never a vendor ATS result. The ATS score reuses `run_ats_check`
so there is one implementation of the formatting, heading, contact, date and length rules. File-only checks need the
facts stored at upload (`ResumeProfile.file_checks`); when those are missing they are `not_assessed`, dropped from the
score and the remaining weights renormalised. Fixes are fixed rule strings tied to the check, so no model is needed and
nothing can be invented. Resume text is PII and is never logged here.
"""
from __future__ import annotations
import hashlib
import json
import logging
import math
import threading
import time
from collections import OrderedDict
from typing import Any
from sqlalchemy.orm import Session, selectinload
from app.models import AgentPreferences, AgentShortlistItem, Job, JobApplication, JobSkill, ResumeProfile, Skill, User
from app.services import ats
from app.services.completeness import ITEMS as COMPLETENESS_ITEMS, profile_completeness
from app.services.fit_scale import to_percent
from app.services.resume_inspect import FileFacts
from app.services.resume_structure import parse_resume_structure
from app.services.spellcheck import check_text
logger = logging.getLogger("skillradar.resume_scoring")
DISCLAIMER = "Estimate from SkillRadar's own rule-based checks. It is not a score from a real ATS vendor."
# Resume score weights, 100 in total. Documented in docs/resume-tools.md.
WEIGHTS: dict[str, int] = {
    "sections": 15,
    "contact": 10,
    "quantified_achievements": 20,
    "skills_coverage": 20,
    "keyword_coverage": 15,
    "length": 5,
    "date_consistency": 5,
    "parseability": 10,
}
LABELS = {
    "sections": "Sections present",
    "contact": "Contact information",
    "quantified_achievements": "Quantified achievements",
    "skills_coverage": "Skills for your target role",
    "keyword_coverage": "Keywords from your chosen jobs",
    "length": "Length",
    "date_consistency": "Date consistency",
    "parseability": "Readable by software",
}
SECTION_ITEMS = ("summary", "experience", "achievements", "education", "skills", "target_roles")
NOT_ASSESSED_FILE = "Not assessed. Upload the file again to check this."
NO_TARGET_JOBS = "Not assessed. Save or track a job, or let the agent shortlist some, to check keywords."
NO_TARGET_ROLE = "Not assessed. No target role family or open jobs with skills were found."
MAX_TARGET_JOBS = 10
MAX_ROLE_FAMILIES = 2
FALLBACK_FIX = "Review this part of your CV against the detail above."
def _credit(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, number)) if math.isfinite(number) else 0.0
def _item(check_id: str, credit: Any, detail: str, fixes: list[str] | None = None, weights: dict[str, int] = WEIGHTS, labels: dict[str, str] = LABELS) -> dict[str, Any]:
    value = _credit(credit)
    if value is None:
        return {"id": check_id, "label": labels[check_id], "weight": weights[check_id], "credit": None, "status": "not_assessed", "detail": detail, "fix": None}
    status = ats.status_for(value)
    fix = " ".join((fixes or [])[:2]) or (None if status == "pass" else FALLBACK_FIX)
    return {"id": check_id, "label": labels[check_id], "weight": weights[check_id], "credit": round(value, 2), "status": status, "detail": detail, "fix": fix}
def _from_ats(check: dict[str, Any]) -> dict[str, Any]:
    if check["status"] == "not_assessed":
        return _item(check["id"], None, check["message"], None, ats.WEIGHTS, ats.LABELS)
    return _item(check["id"], check["credit"], check["message"], check["fixes"], ats.WEIGHTS, ats.LABELS)
def finish(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """Weighted score of the assessed checks, renormalised over their weights, as an int in 0..100."""
    assessed = [c for c in checks if c["status"] != "not_assessed" and c["credit"] is not None]
    weight = sum(c["weight"] for c in assessed)
    fraction = sum(_credit(c["credit"]) * c["weight"] for c in assessed) / weight if weight else 0.0  # type: ignore[operator]
    score = to_percent(fraction)
    return {"score": score, "band": ats.band_for(score), "checks": checks, "not_assessed": [c["id"] for c in checks if c["status"] == "not_assessed"], "disclaimer": DISCLAIMER}
def facts_from_file_checks(checks: dict[str, Any] | None, text: str) -> FileFacts | None:
    """Rebuild just enough FileFacts for the shared ATS rules from the stored booleans and counts."""
    if not checks:
        return None
    pages = max(1, int(checks.get("page_count") or 1))
    fonts = max(0, int(checks.get("nonstandard_font_count") or 0))
    return FileFacts(
        kind=str(checks.get("file_type") or "txt"),
        pages=pages,
        chars_per_page=[len(text) // pages] * pages,
        tables=1 if checks.get("has_tables") else 0,
        columns=2 if checks.get("has_columns") else 1,
        images=1 if checks.get("has_images") else 0,
        text_boxes=1 if checks.get("has_text_boxes") else 0,
        header_footer_text=["header or footer"] if checks.get("has_header_footer") else [],
        nonstandard_fonts=[f"font {i + 1}" for i in range(fonts)],
    )
# ------------------------------------------------------------- targets
def target_jobs(db: Session, user: User) -> list[Job]:
    """The jobs the user chose: saved or tracked applications, else the agent's shortlist (not dismissed)."""
    options = selectinload(Job.skills).selectinload(JobSkill.skill)
    jobs = (
        db.query(Job).options(options).join(JobApplication, JobApplication.job_id == Job.id)
        .filter(JobApplication.user_id == user.id).order_by(JobApplication.created_at.desc(), JobApplication.id.desc()).limit(MAX_TARGET_JOBS).all()
    )
    if jobs:
        return jobs
    return (
        db.query(Job).options(options).join(AgentShortlistItem, AgentShortlistItem.job_id == Job.id)
        .filter(AgentShortlistItem.user_id == user.id, AgentShortlistItem.status != "dismissed")
        .order_by(AgentShortlistItem.run_date.desc(), AgentShortlistItem.rank, AgentShortlistItem.id).limit(MAX_TARGET_JOBS).all()
    )
def _merge(targets: list[dict[str, Any]], label: str, kind: str) -> dict[str, Any]:
    best: dict[str, int] = {}
    for target in targets:
        for keyword in target["keywords"]:
            best[keyword["name"]] = max(best.get(keyword["name"], 0), keyword["weight"])
    return {"kind": kind, "label": label, "keywords": [{"name": n, "weight": w} for n, w in sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))]}
def _families(db: Session, resume: ResumeProfile, user: User, memo: dict[str, Any]) -> list[str]:
    from app.services.profile_overview import target_families  # late import: profile_overview calls this module
    from app.services.semantic_profile import build_semantic_profile
    if "prefs" not in memo:
        memo["prefs"] = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    prefs = memo["prefs"]
    return target_families(build_semantic_profile(resume, prefs), resume, prefs, [])[:MAX_ROLE_FAMILIES]
# --------------------------------------------------------------- checks
def _sections(profile: ResumeProfile, structure: dict[str, Any]) -> dict[str, Any]:
    result = profile_completeness(profile, structure)
    hints = {key: hint for key, _, hint in COMPLETENESS_ITEMS}
    states = {item["id"]: item["done"] for item in result["items"]}
    missing = [key for key in SECTION_ITEMS if not states.get(key)]
    credit = (len(SECTION_ITEMS) - len(missing)) / len(SECTION_ITEMS)
    detail = f"{len(SECTION_ITEMS) - len(missing)} of {len(SECTION_ITEMS)} expected sections are present."
    return _item("sections", credit, detail, [hints[key] for key in missing])
def _quantified(structure: dict[str, Any], text: str) -> dict[str, Any]:
    check = ats._quantified_check(structure, text)
    bullets = [b for e in structure.get("experience", []) for b in e.get("bullets", [])]
    fixes = list(check["fixes"])
    if bullets and check["credit"] < 0.9:
        counted = sum(1 for b in bullets if ats._NUMBER.search(b))
        need = max(1, math.ceil(0.4 * len(bullets)) - counted)
        fixes = [f"Add a number to {need} bullet{'s' if need != 1 else ''} where you have a real figure, such as time saved, volume, cost or team size. Do not estimate numbers you cannot support."]
    return _item("quantified_achievements", check["credit"], check["message"], fixes)
def _skills_coverage(db: Session, resume: ResumeProfile, user: User, text: str, memo: dict[str, Any]) -> dict[str, Any]:
    families = _families(db, resume, user, memo)
    role_targets = memo.setdefault("role_targets", {})
    for family in families:
        if family not in role_targets:
            role_targets[family] = ats.target_from_role(db, family)
    targets = [role_targets[family] for family in families]
    target = _merge([t for t in targets if t["keywords"]], ", ".join(families), "role")
    if not target["keywords"]:
        return _item("skills_coverage", None, NO_TARGET_ROLE)
    have = {s.lower() for s in resume.extracted_skills or []}
    keywords = target["keywords"]
    matched = [k for k in keywords if k["name"].lower() in have or ats._keyword_present(k["name"], text)]
    missing = [k for k in keywords if k not in matched]
    credit = sum(k["weight"] for k in matched) / sum(k["weight"] for k in keywords)
    fixes = [f"If you have used {k['name']}, name it in your skills section and in a bullet that shows what you did with it." for k in missing[:3]]
    if missing:
        fixes.append(ats.KEYWORD_WARNING)
    detail = f"{len(matched)} of {len(keywords)} skills that open {target['label']} jobs ask for appear in your CV."
    return _item("skills_coverage", credit, detail, fixes)
def _keywords(db: Session, user: User, text: str, memo: dict[str, Any]) -> dict[str, Any]:
    if "job_target" not in memo:  # the chosen jobs are the user's, not the resume's: load them once per request
        jobs = target_jobs(db, user)
        memo["job_target"] = (len(jobs), _merge([ats.target_from_job(job) for job in jobs], f"{len(jobs)} chosen job(s)", "job"))
    job_count, target = memo["job_target"]
    if not job_count or not target["keywords"]:
        return _item("keyword_coverage", None, NO_TARGET_JOBS)
    check, _, _ = ats._keyword_check(text, target)
    return _item("keyword_coverage", check["credit"], check["message"], check["fixes"])
def _parseability(ats_checks: dict[str, dict[str, Any]]) -> dict[str, Any]:
    parts = [ats_checks[i] for i in ats.FILE_LEVEL if ats_checks[i]["status"] != "not_assessed"]
    if not parts:
        return _item("parseability", None, NOT_ASSESSED_FILE)
    weight = sum(c["weight"] for c in parts)
    credit = sum(c["credit"] * c["weight"] for c in parts) / weight
    worst = [c for c in parts if c["status"] != "pass"]
    detail = "No layout or file problems found." if not worst else " ".join(c["message"] for c in worst)
    return _item("parseability", credit, detail, [f for c in worst for f in c["fixes"]])
# ----------------------------------------------------------------- main
_CACHE_MAX = 64
_SKILL_NAMES_TTL = 300.0
LIST_BUDGET_SECONDS = 2.0
_lock = threading.Lock()
_analysis_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
_skill_names: tuple[float, list[str]] | None = None
def skill_names(db: Session) -> list[str]:
    """The skills catalogue names, loaded once per process and refreshed every few minutes (not once per resume)."""
    global _skill_names
    now = time.monotonic()
    with _lock:
        if _skill_names is not None and now - _skill_names[0] < _SKILL_NAMES_TTL:
            return _skill_names[1]
    names = [name for (name,) in db.query(Skill.name).all()]
    with _lock:
        _skill_names = (now, names)
    return names
def clear_cache() -> None:
    global _skill_names
    with _lock:
        _analysis_cache.clear()
        _skill_names = None
def _cache_key(text: str, file_checks: dict[str, Any] | None, terms: list[str]) -> str:
    digest = hashlib.sha256()
    digest.update(text.encode("utf-8", "replace"))
    digest.update(json.dumps(file_checks, sort_keys=True, default=str).encode())
    digest.update(str(len(terms)).encode())
    return digest.hexdigest()
def analyse_text(text: str, file_checks: dict[str, Any] | None, terms: list[str]) -> dict[str, Any]:
    """The CPU-bound, database-free part of scoring: structure, spelling and the shared ATS rules.
    Depends only on the resume text, its stored file facts and the skills catalogue, so the result is cached under a
    hash of those. Replacing or editing the resume changes the text, which changes the key; nothing needs invalidating.
    """
    key = _cache_key(text, file_checks, terms)
    with _lock:
        hit = _analysis_cache.get(key)
        if hit is not None:
            _analysis_cache.move_to_end(key)
            return hit
    structure = parse_resume_structure(text)
    issues = check_text(text, "en-GB", terms, structure, suggest=False)
    facts = facts_from_file_checks(file_checks, text)
    raw = ats.run_ats_check(text, structure, facts, None, issues, "en-GB")
    result = {"structure": structure, "raw": raw, "ats_result": finish([_from_ats(c) for c in raw["checks"]])}
    with _lock:
        _analysis_cache[key] = result
        while len(_analysis_cache) > _CACHE_MAX:
            _analysis_cache.popitem(last=False)
    return result
def analyse_many(db: Session, resumes: list[ResumeProfile], budget_seconds: float | None = None) -> dict[int, dict[str, Any]]:
    """Analyse each resume with text, stopping when the time budget is spent. Returns {resume id: analysis}.
    The session is rolled back first so no database transaction is held open during the CPU-bound work. Resumes that
    did not fit in the budget are left out (callers show no score for them); finished ones stay cached, so the next call
    gets further.
    """
    work = [(r.id, r.extracted_text or "", r.file_checks) for r in resumes if (r.extracted_text or "").strip()]
    if not work:
        return {}
    terms = skill_names(db)
    db.rollback()
    deadline = time.monotonic() + (LIST_BUDGET_SECONDS if budget_seconds is None else budget_seconds)
    done: dict[int, dict[str, Any]] = {}
    for resume_id, text, checks in work:
        if time.monotonic() >= deadline:
            logger.warning("resume scoring budget spent: %d of %d resumes scored", len(done), len(work))
            break
        done[resume_id] = analyse_text(text, checks, terms)
    return done
def warm(db: Session, resume: ResumeProfile) -> None:
    """Fill the cache for a resume right after it is written, so the next list or profile load is a cache hit. Never raises."""
    text = resume.extracted_text or ""
    if not text.strip():
        return
    try:
        analyse_text(text, resume.file_checks, skill_names(db))
    except Exception as exc:
        logger.warning("resume score warm-up failed: %s", type(exc).__name__)
def warm_up_models() -> None:
    """Load the spelling dictionary (about one second) off the request path. Called once at startup in a daemon thread."""
    try:
        from app.services.spellcheck import _speller, _static_whitelist, _variant_data
        _speller()
        _static_whitelist()
        _variant_data()
    except Exception as exc:
        logger.warning("spelling warm-up failed: %s", type(exc).__name__)
def compute_scores(db: Session, user: User, resume: ResumeProfile, analysis: dict[str, Any] | None = None, memo: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """{resume_score, ats_score, bands, disclaimer}, or None when the resume has no text."""
    text = resume.extracted_text or ""
    if not text.strip():
        return None
    if analysis is None:
        analysis = analyse_text(text, resume.file_checks, skill_names(db))
    memo = {} if memo is None else memo
    structure, raw, ats_result = analysis["structure"], analysis["raw"], analysis["ats_result"]
    by_id = {c["id"]: c for c in raw["checks"]}
    checks = [
        _sections(resume, structure),
        _item("contact", by_id["contact_details"]["credit"], by_id["contact_details"]["message"], by_id["contact_details"]["fixes"]),
        _quantified(structure, text),
        _skills_coverage(db, resume, user, text, memo),
        _keywords(db, user, text, memo),
        _from_ats_as(by_id["length"], "length"),
        _from_ats_as(by_id["date_consistency"], "date_consistency"),
        _parseability(by_id),
    ]
    resume_result = finish(checks)
    return {
        "resume_score": resume_result,
        "ats_score": ats_result,
        "bands": {"resume": resume_result["band"], "ats": ats_result["band"]},
        "disclaimer": DISCLAIMER,
    }
def _from_ats_as(check: dict[str, Any], check_id: str) -> dict[str, Any]:
    return _item(check_id, check["credit"], check["message"], check["fixes"])
def score_pair(db: Session, user: User, resume: ResumeProfile, analysis: dict[str, Any] | None = None, memo: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The compact form used in lists: {resume_score:int, ats_score:int, bands}. Never raises."""
    try:
        full = compute_scores(db, user, resume, analysis, memo)
    except Exception as exc:
        logger.warning("resume scoring unavailable: %s", type(exc).__name__)
        return None
    if full is None:
        return None
    return {"resume_score": full["resume_score"]["score"], "ats_score": full["ats_score"]["score"], "bands": full["bands"]}
