"""Job brief for the signed-in seeker: fit and why, role families, company summary and the caller's own artefact ids.
Same fit formula as the career graph (calibrate_fit with no similarity, then to_percent) so the numbers match.
No resume text is read here and nothing is logged; the caller owns the privacy rules for the response."""
from __future__ import annotations
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import ApplicationDocument, InterviewPrep, Job, JobApplication, ResumeDocument, ResumeProfile, AgentPreferences
from app.services import reviews
from app.services.benefits import extract_benefits
from app.services.career_roles import build_career_roles
from app.services.career_taxonomy import Taxonomy
from app.services.fit_scale import to_percent
from app.services.job_role_index import JobRoleIndex
from app.services.matching import explain_match
from app.services.semantic_profile import build_semantic_profile, calibrate_fit
MAX_WHY = 5
MAX_MISSING = 5
MAX_REVISE = 3
DESCRIPTION_SAMPLE = 50
THIN_REVIEWS_NOTE = "Review data is thin, so this summary relies on job data."
def _location(job: Job) -> str | None:
    parts = [p for p in ((job.city or "").split(",")[0].strip(), job.country_code or job.country, job.work_mode if job.work_mode not in (None, "unknown") else None) if p]
    return ", ".join(parts) or None
def _company(db: Session, job: Job) -> dict[str, Any] | None:
    company = job.company
    if company is None:
        return None
    conditions = [Job.company_id == company.id, Job.status == "open"]
    open_jobs = int(db.scalar(select(func.count(Job.id)).where(*conditions)) or 0)
    descriptions = db.scalars(select(Job.description).where(*conditions).order_by(Job.id.desc()).limit(DESCRIPTION_SAMPLE)).all()
    summary = reviews.summary_for(db, company.id)
    thin = bool(summary.get("thin"))
    return {
        "id": company.id, "name": company.name, "href": f"/companies/{company.id}", "open_jobs": open_jobs,
        "benefits": [str(b["label"] if isinstance(b, dict) else b) for b in extract_benefits(descriptions)][:6],
        "reviews": {"count": int(summary.get("count", 0)), "thin": thin},
        "note": THIN_REVIEWS_NOTE if thin else None,
    }
def _artefacts(db: Session, user_id: str, job: Job) -> dict[str, Any]:
    application = db.query(JobApplication).filter(JobApplication.user_id == user_id, JobApplication.job_id == job.id).first()
    prep = db.query(InterviewPrep).filter(InterviewPrep.user_id == user_id, InterviewPrep.job_id == job.id).order_by(InterviewPrep.id.desc()).first()
    base = db.query(ResumeDocument).filter(ResumeDocument.user_id == user_id, ResumeDocument.kind == "base").order_by(ResumeDocument.id.desc()).first()
    tailored = db.query(ResumeDocument).filter(ResumeDocument.user_id == user_id, ResumeDocument.target_job_id == job.id).first()
    letter = (
        db.query(ApplicationDocument).filter(ApplicationDocument.user_id == user_id, ApplicationDocument.application_id == application.id, ApplicationDocument.kind == "cover_letter").first()
        if application else None
    )
    return {
        "application_id": application.id if application else None,
        "application_status": application.status if application else None,
        "interview_prep_id": prep.id if prep else None,
        "base_resume_document_id": base.id if base else None,
        "tailored_resume_document_id": tailored.id if tailored else None,
        "cover_letter_id": letter.id if letter else None,
    }
def build_brief(
    db: Session, user_id: str, resume: ResumeProfile | None, prefs: AgentPreferences | None, states: dict[str, str], taxonomy: Taxonomy, index: JobRoleIndex, job: Job
) -> dict[str, Any]:
    fit: int | None = None
    why: list[str] = []
    missing: list[str] = []
    if resume is not None:
        profile = build_semantic_profile(resume, prefs)
        explanation = explain_match(job, profile["skills"], list(resume.target_roles or []), resume.seniority)
        fit = to_percent(calibrate_fit(explanation, None, False))
        why = sorted(s["name"] for s in explanation["skills"] if s["status"] == "matched")[:MAX_WHY]
        missing = list(explanation["missing_skills"])[:MAX_MISSING]
    families = next((j.families for j in index.jobs if j.id == job.id), ())
    roles: list[dict[str, Any]] = []
    if families:
        assessed = build_career_roles(db, resume, prefs, states, taxonomy, index)
        by_id = {i["id"]: i for i in assessed["items"] + assessed["explore"] + assessed["not_enough_evidence"]}
        for family_id in families:
            family = taxonomy.get(family_id)
            if family is None or states.get(family_id) == "hidden":
                continue
            item = by_id.get(family_id)
            roles.append({"id": family_id, "label": family.label, "tier": item["tier"] if item else None, "score": item["score"] if item else None})
    return {
        "needs_resume": resume is None,
        "job": {"id": job.id, "title": job.title, "location": _location(job), "apply_url": job.apply_url},
        "fit": fit, "why": why, "missing": missing, "revise": missing[:MAX_REVISE], "roles": roles,
        "company": _company(db, job),
        "artefacts": _artefacts(db, user_id, job),
    }
