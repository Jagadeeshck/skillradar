"""Generated job-seeker profile: one read-only composition of the caller's own rows plus job fit.
Nothing here returns resume text, the file name or any other user's data. The LLM provider is not used.
"""
from __future__ import annotations
import json
import logging
import re
from collections import Counter, OrderedDict
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models import AgentPreferences, InterviewPrep, Job, JobApplication, JobSkill, LearningResource, ResumeProfile, Skill, StudyPlan, User
from app.schemas.entities import JobRead
from app.services import career_cache
from app.services.apm_observability import capture_observed_span, stable_hash
from app.services.ats import run_ats_check
from app.services.hybrid_search import Embedder
from app.services.insights import salary_stats
from app.services.job_origin import LIVE_SOURCES
from app.services.resume_structure import parse_resume_structure
from app.services.semantic_profile import _groups_for, build_semantic_profile, fit_jobs, role_groups
from app.services.spellcheck import check_text
logger = logging.getLogger(__name__)
CERT_FILE = Path(__file__).resolve().parent.parent / "data" / "certifications.json"
ATS_TARGET = 70
RECOMMENDED = 8
FIT_POOL = 20
MAX_BUILD = 5
MAX_RESOURCES = 3
STRONG_MENTIONS = 2
CACHE_SECONDS = 60
PIPELINE = ("saved", "applied", "interviewing", "offer", "rejected")
PROFILE_CACHE_MAX = 256
MIN_GAPS = 3
MIN_GAP_JOBS = 2
_cache: OrderedDict[tuple[str, int | None], tuple[float, dict[str, Any]]] = OrderedDict()
def clear_cache() -> None:
    _cache.clear()
    career_cache.clear_cache()
def invalidate(user_id: str) -> None:
    """Drop every cached profile of one user (resume or preference write)."""
    for key in [k for k in _cache if k[0] == user_id]:
        del _cache[key]
    career_cache.invalidate(user_id)
def cached(user_id: str, resume_id: int | None, now: float) -> dict[str, Any] | None:
    key = (user_id, resume_id)
    hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_SECONDS:
        _cache.move_to_end(key)
        return hit[1]
    return None
def store(user_id: str, resume_id: int | None, now: float, value: dict[str, Any]) -> None:
    for key in [k for k, (stamp, _) in _cache.items() if now - stamp >= CACHE_SECONDS]:
        del _cache[key]
    _cache[(user_id, resume_id)] = (now, value)
    _cache.move_to_end((user_id, resume_id))
    while len(_cache) > PROFILE_CACHE_MAX:
        _cache.popitem(last=False)
@lru_cache(maxsize=1)
def known_certifications() -> list[str]:
    return json.loads(CERT_FILE.read_text(encoding="utf-8"))["certifications"]
def _mentions(skill: str, text: str) -> int:
    return len(re.findall(rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])", text, re.IGNORECASE))
def split_skills(skills: list[str], text: str) -> tuple[list[str], list[str]]:
    """Strong: named at least twice in the resume. Partial: named once."""
    strong = [s for s in skills if _mentions(s, text) >= STRONG_MENTIONS]
    return strong, [s for s in skills if s not in strong]
def find_certifications(education: list[str], text: str) -> list[str]:
    haystack = " ".join([*education, text]).lower()
    return [cert for cert in known_certifications() if re.search(rf"(?<![a-z0-9]){re.escape(cert.lower())}(?![a-z0-9])", haystack)]
def _ats_score(db: Session, resume: ResumeProfile) -> int | None:
    text = resume.extracted_text or ""
    if not text.strip():
        return None
    try:
        structure = parse_resume_structure(text)
        issues = check_text(text, "en-GB", [name for (name,) in db.query(Skill.name).all()], structure)
        return int(run_ats_check(text, structure, None, None, issues, "en-GB")["score"])
    except Exception as exc:  # the profile still renders without a score
        logger.warning("profile ats score unavailable: %s", type(exc).__name__)
        return None
def snapshot(resume: ResumeProfile, profile: dict[str, Any], strong: list[str], certs: list[str], ats: int | None) -> dict[str, Any]:
    skills = strong or list(profile["skills"])
    role = profile["titles"][0] if profile["titles"] else "professional"
    level = f"{resume.seniority} " if resume.seniority else ""
    years = f" with about {resume.years_experience:g} years of experience" if resume.years_experience else ""
    strongest = f", strongest in {', '.join(skills[:3])}" if skills else ""
    strengths: list[str] = []
    if strong:
        strengths.append(f"Clear depth in {', '.join(strong[:3])}, each named more than once in your resume.")
    if profile["domains"]:
        strengths.append(f"Experience spans {', '.join(profile['domains'][:3])}.")
    if resume.years_experience and resume.years_experience >= 5:
        strengths.append(f"{resume.years_experience:g} years of experience.")
    if certs:
        strengths.append(f"Certified: {', '.join(certs[:2])}.")
    if ats is not None and ats >= ATS_TARGET:
        strengths.append(f"Resume scores {ats} on SkillRadar's ATS check.")
    if len(profile["skills"]) >= 8:
        strengths.append(f"Broad toolkit of {len(profile['skills'])} detected skills.")
    return {"summary": f"{level}{role}{years}{strongest}.".capitalize() if not level else f"{level}{role}{years}{strongest}.", "strengths": strengths[:3]}
def _resources(db: Session, skills: list[str]) -> dict[str, list[LearningResource]]:
    if not skills:
        return {}
    rows = (
        db.query(LearningResource)
        .filter(func.lower(LearningResource.skill_name).in_([s.lower() for s in skills]), LearningResource.is_active.is_(True), LearningResource.link_ok.is_not(False))
        .order_by(LearningResource.is_free.desc(), LearningResource.id)
        .all()
    )
    grouped: dict[str, list[LearningResource]] = {}
    for row in rows:
        grouped.setdefault(row.skill_name.lower(), []).append(row)
    return grouped
def _career_paths(db: Session, profile: dict[str, Any], resume: ResumeProfile, prefs: AgentPreferences | None) -> list[dict[str, Any]]:
    counts = dict(
        db.query(Job.role_family, func.count(Job.id))
        .filter(Job.status == "open", Job.source.in_(sorted(LIVE_SOURCES)), Job.role_family.is_not(None))
        .group_by(Job.role_family)
        .all()
    )
    total = sum(counts.values())
    families = {f for f in [*(resume.target_roles or []), *(prefs.role_families if prefs else [])] if f}
    mine = {name for title in profile["titles"] for name in _groups_for(title, None)}
    mine |= {g["name"] for g in role_groups() if families & set(g["families"])}
    paths = []
    for group in role_groups():
        open_jobs = sum(int(counts.get(f, 0)) for f in group["families"])
        paths.append({
            "name": group["name"],
            "example_roles": [r for r in group["roles"] if " " in r][:3],
            "open_jobs": open_jobs,
            "share": round(open_jobs / total, 3) if total else 0.0,
            "is_current": group["name"] in mine,
        })
    paths.sort(key=lambda p: (p["is_current"], -p["open_jobs"]))
    return [p for p in paths if p["open_jobs"] > 0 or p["is_current"]][:5]
def target_families(profile: dict[str, Any], resume: ResumeProfile, prefs: AgentPreferences | None, fit_items: list[Any]) -> list[str]:
    """Role families the seeker is aiming at: stated families, then families of the groups their titles map to, then the most common family in the fit pool."""
    families: list[str] = []
    def add(value: str | None) -> None:
        if value and value not in families:
            families.append(value)
    for family in [*(resume.target_roles or []), *(prefs.role_families if prefs else [])]:
        add(family)
    groups = {name for title in profile["titles"] for name in _groups_for(title, None)}
    for group in role_groups():
        if group["name"] in groups:
            for family in group["families"]:
                add(family)
    if not families:
        common = Counter(item.job.role_family for item in fit_items if item.job.role_family)
        if common:
            add(common.most_common(1)[0][0])
    return families
def _build_gaps(db: Session, fit_items: list[Any], resume_skills: list[str], families: list[str]) -> list[dict[str, Any]]:
    """(skill, jobs_asking, basis). Gaps from the fit pool first, then from live open jobs of the target families when fewer than MIN_GAPS."""
    pool = Counter(skill for item in fit_items for skill in item.missing)
    gaps: list[tuple[str, int, str]] = [(skill, n, "fit_pool") for skill, n in pool.most_common(MAX_BUILD)]
    if len(gaps) < MIN_GAPS and families:
        have = {s.lower() for s in resume_skills} | {g[0].lower() for g in gaps}
        rows = (
            db.query(Skill.name, func.count(func.distinct(Job.id)))
            .join(JobSkill, JobSkill.skill_id == Skill.id)
            .join(Job, Job.id == JobSkill.job_id)
            .filter(Job.status == "open", Job.source.in_(sorted(LIVE_SOURCES)), Job.role_family.in_(families))
            .group_by(Skill.name)
            .order_by(func.count(func.distinct(Job.id)).desc(), Skill.name)
            .all()
        )
        for name, n in rows:
            if len(gaps) >= MAX_BUILD:
                break
            if int(n) >= MIN_GAP_JOBS and name.lower() not in have:
                gaps.append((name, int(n), "target_roles"))
    return [{"skill": skill, "jobs_asking": n, "basis": basis} for skill, n, basis in gaps]
def _salary_state(status: str, reason: str, family: str | None, country: str | None, sample: int = 0) -> dict[str, Any]:
    return {"status": status, "reason": reason, "role_family": family, "country": country, "sample_size": sample}
def _salary(db: Session, families: list[str], prefs: AgentPreferences | None) -> dict[str, Any]:
    if not families:
        return _salary_state("no_target_role", "Add a target role to your resume or agent preferences to see market pay.", None, None)
    family = families[0]
    country = prefs.countries[0].upper() if prefs and prefs.countries else None
    attempts = [(country, kind) for kind in ("permanent", "any")] if country else []
    attempts += [(None, kind) for kind in ("permanent", "any")]
    best_small = 0
    for scope_country, kind in attempts:
        stats = salary_stats(db, group_by="role", country=scope_country, role=family, employment_type=kind, limit=5, min_sample=settings.min_salary_sample)
        rows = [i for i in stats["items"] if i["status"] == "ok" and i["median"] is not None]
        best_small = max([best_small, *(i["sample_size"] for i in stats["items"])])
        if rows:
            best = max(rows, key=lambda i: i["sample_size"])
            floor = prefs.salary_floor if prefs else None
            scope = "country" if scope_country else ("all_countries" if country else "all")
            return {
                "status": "ok", "reason": None, "scope": scope, "employment_type": kind,
                "role_family": family, "country": scope_country, "currency": best["currency"], "market_median": best["median"],
                "market_p25": best["p25"], "market_p75": best["p75"], "sample_size": best["sample_size"],
                "your_floor": floor, "your_currency": prefs.currency if prefs and floor else None,
            }
    where = f" in {country}" if country else ""
    reason = f"Not enough live listings with a stated salary for {family}{where} yet (best sample {best_small}, need {settings.min_salary_sample})."
    return _salary_state("insufficient_data", reason, family, country, best_small)
def _applications(db: Session, user: User, now: datetime) -> dict[str, Any]:
    cutoff = now - timedelta(days=30)
    rows = (
        db.query(JobApplication.status, func.count(JobApplication.id), func.count(JobApplication.id).filter(JobApplication.created_at >= cutoff), func.count(JobApplication.id).filter(JobApplication.applied_at >= cutoff))
        .filter(JobApplication.user_id == user.id)
        .group_by(JobApplication.status)
        .all()
    )
    by_status = {status: int(n) for status, n, _, _ in rows}
    ordered = {s: by_status[s] for s in PIPELINE if s in by_status} | {s: n for s, n in by_status.items() if s not in PIPELINE}
    return {"total": sum(ordered.values()), "by_status": ordered, "last_30_days": sum(int(r[2]) for r in rows), "applied_last_30_days": sum(int(r[3]) for r in rows)}
def _agent(prefs: AgentPreferences | None) -> dict[str, Any]:
    if prefs is None:
        return {"configured": False}
    return {"configured": True, "enabled": prefs.enabled, "paused": prefs.paused, "titles": list(prefs.titles or []), "countries": list(prefs.countries or []), "work_modes": list(prefs.work_modes or []), "salary_floor": prefs.salary_floor, "currency": prefs.currency, "shortlist_size": prefs.shortlist_size}
def _checklist(has_resume: bool, ats: int | None, prefs: AgentPreferences | None, applications: int, plan: StudyPlan | None, prepared: bool) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    has_prefs = bool(prefs and (prefs.titles or prefs.role_families or prefs.countries))
    items = [
        ("resume", "Upload your resume", has_resume, "/resume"),
        ("ats", f"Reach an ATS score of {ATS_TARGET} or more", ats is not None and ats >= ATS_TARGET, "/resume"),
        ("preferences", "Set your job preferences", has_prefs, "/agent"),
        ("agent", "Turn on the SkillRadar agent", bool(prefs and prefs.enabled), "/agent"),
        ("application", "Track your first application", applications > 0, "/jobs"),
        ("study_plan", "Create a study plan", plan is not None, "/study-plans"),
        ("interview", "Prepare for an interview", prepared, "/interview"),
    ]
    checklist = [{"id": i, "label": label, "done": done, "href": href} for i, label, done, href in items]
    actions = [{"id": c["id"], "label": c["label"], "href": c["href"]} for c in checklist if not c["done"]][:3]
    return checklist, actions
LINKS = [
    {"label": "Interview prep", "href": "/interview"},
    {"label": "Resume versions", "href": "/resume"},
    {"label": "Skill graph", "href": "/skill-graph"},
    {"label": "Study plans", "href": "/study-plans"},
]
def build_profile_overview(db: Session, user: User, es: Any = None, embedder: Embedder | None = None) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    resume = db.query(ResumeProfile).filter(ResumeProfile.owner_user_id == user.id).order_by(ResumeProfile.created_at.desc(), ResumeProfile.id.desc()).first()
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    plan = db.query(StudyPlan).filter(StudyPlan.user_id == user.id).order_by(StudyPlan.created_at.desc(), StudyPlan.id.desc()).first()
    prepared = db.query(InterviewPrep.id).filter(InterviewPrep.user_id == user.id).first() is not None
    applications = _applications(db, user, now)
    account = {"display_name": user.display_name, "email": user.email, "role": user.role, "joined": user.created_at}
    base = {"account": account, "recommended_jobs": [], "skills_to_build": [], "career_paths": [], "agent": _agent(prefs), "applications": applications, "links": LINKS, "generated_at": now}
    with capture_observed_span("profile.overview", "skillradar.profile", {"skillradar.user_hash": stable_hash(user.id)}):
        if resume is None:
            checklist, actions = _checklist(False, None, prefs, applications["total"], plan, prepared)
            result = {**base, "onboarding": True, "resume": None, "completeness": round(sum(c["done"] for c in checklist) / len(checklist) * 100), "checklist": checklist, "next_actions": actions, "study_plan": {"id": plan.id, "title": plan.title} if plan else None}
            logger.info("profile overview", extra={"ecs": {"event": {"action": "profile_overview"}, "skillradar": {"user_hash": stable_hash(user.id), "onboarding": True}}})
            return result
        text = resume.extracted_text or ""
        skills = [s for s in (resume.extracted_skills or []) if s]
        profile = build_semantic_profile(resume, prefs)
        strong, partial = split_skills(skills, text)
        certs = find_certifications(list(resume.education or []), text)
        ats = _ats_score(db, resume)
        fit = fit_jobs(db, user, FIT_POOL, es, embedder)
        families = target_families(profile, resume, prefs, fit.items)
        built = _build_gaps(db, fit.items, skills, families)
        gaps = [g["skill"] for g in built]
        resources = _resources(db, gaps)
        build = [
            {**g, "resources": [
                {"title": r.title, "url": r.url, "provider": r.provider, "type": r.type, "is_free": r.is_free, "est_hours": r.est_hours}
                for r in resources.get(g["skill"].lower(), [])[:MAX_RESOURCES]
            ]}
            for g in built
        ]
        checklist, actions = _checklist(True, ats, prefs, applications["total"], plan, prepared)
        domains = [d for d in profile["domains"] if d]
        result = {
            **base,
            "onboarding": False,
            "resume": {
                "seniority": resume.seniority, "years_experience": resume.years_experience, "titles": profile["titles"],
                "education": list(resume.education or []), "strong_skills": strong, "partial_skills": partial,
                "domains": domains, "certifications": certs, "gaps": gaps, "ats_score": ats, "last_analysed": resume.created_at,
            },
            "snapshot": snapshot(resume, profile, strong, certs, ats),
            "fit_mode": fit.mode,
            "recommended_jobs": [{"job": JobRead.model_validate(item.job).model_dump(), "fit": item.fit, "why": item.why, "missing": item.missing, "locations": item.locations} for item in fit.items[:RECOMMENDED]],
            "skills_to_build": build,
            "study_plan": {"id": plan.id, "title": plan.title} if plan else None,
            "career_paths": _career_paths(db, profile, resume, prefs),
            "salary": _salary(db, families, prefs),
            "completeness": round(sum(c["done"] for c in checklist) / len(checklist) * 100),
            "checklist": checklist,
            "next_actions": actions,
        }
    logger.info("profile overview", extra={"ecs": {"event": {"action": "profile_overview"}, "skillradar": {"user_hash": stable_hash(user.id), "onboarding": False, "skills": len(skills), "recommended": len(result["recommended_jobs"]), "gaps": len(gaps)}}})
    return result
