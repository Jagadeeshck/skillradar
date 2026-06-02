from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.db.session import get_db
from app.models import Company, Job, JobRecommendation, JobSkill, ResumeProfile, Skill
from app.schemas import (
    CompanyRead,
    DashboardStats,
    JobClassificationResponse,
    JobCreate,
    JobRead,
    JobRecommendationRequest,
    JobRecommendationResponse,
    ResumeAnalyseResponse,
)
from app.services.classifier import JobClassification, classify_job
from app.services.resume_parser import BasicResumeParser, extract_resume_text
from app.services.search import JobSearchIndexer
from app.services.seed_data import sample_jobs

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "skillradar-api"}


@router.get("/jobs", response_model=list[JobRead])
def list_jobs(
    keyword: str | None = None,
    company: str | None = None,
    city: str | None = None,
    country: str | None = None,
    remote_policy: str | None = None,
    role_family: str | None = None,
    skill: str | None = None,
    min_skillradar_score: int | None = Query(default=None, ge=0, le=100),
    db: Session = Depends(get_db),
) -> list[Job]:
    query = _job_query(db)
    if keyword:
        token = f"%{keyword}%"
        query = query.filter(or_(Job.title.ilike(token), Job.description.ilike(token), Company.name.ilike(token)))
    if company:
        query = query.filter(Company.name.ilike(f"%{company}%"))
    if city:
        query = query.filter(Job.city.ilike(f"%{city}%"))
    if country:
        query = query.filter(Job.country.ilike(f"%{country}%"))
    if remote_policy:
        query = query.filter(Job.remote_policy.ilike(f"%{remote_policy}%"))
    if role_family:
        query = query.filter(Job.role_family.ilike(f"%{role_family}%"))
    if min_skillradar_score is not None:
        query = query.filter(Job.skillradar_score >= min_skillradar_score)
    if skill:
        query = query.join(JobSkill, JobSkill.job_id == Job.id).join(Skill, Skill.id == JobSkill.skill_id)
        query = query.filter(Skill.name.ilike(f"%{skill}%"))
    return query.order_by(Job.created_at.desc()).limit(100).all()


@router.get("/jobs/{job_id}", response_model=JobRead)
def get_job(job_id: int, db: Session = Depends(get_db)) -> Job:
    job = _get_job_or_404(db, job_id)
    return job


@router.post("/jobs", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job(payload: JobCreate, db: Session = Depends(get_db)) -> Job:
    job_data = payload.model_dump(exclude={"company_name"})
    if payload.company_name and job_data.get("company_id") is None:
        company = _get_or_create_company(db, payload.company_name)
        job_data["company_id"] = company.id
    job = Job(**job_data)
    db.add(job)
    db.commit()
    job = _get_job_or_404(db, job.id)
    JobSearchIndexer().index_job(job)
    return job


@router.post("/jobs/{job_id}/classify", response_model=JobClassificationResponse)
def classify_existing_job(job_id: int, db: Session = Depends(get_db)) -> JobClassificationResponse:
    job = _get_job_or_404(db, job_id)
    classification = classify_job(job.title, job.description)
    _apply_classification(db, job, classification)
    db.commit()
    job = _get_job_or_404(db, job_id)
    JobSearchIndexer().index_job(job)
    return JobClassificationResponse(job=job)


@router.post("/seed", response_model=list[JobRead], status_code=status.HTTP_201_CREATED)
def seed_jobs(db: Session = Depends(get_db)) -> list[Job]:
    seeded_jobs: list[Job] = []
    for payload in sample_jobs():
        existing = db.query(Job).filter(Job.title == payload["title"], Company.name == payload["company_name"]).join(Company).first()
        if existing:
            seeded_jobs.append(existing)
            continue
        company = _get_or_create_company(db, str(payload.pop("company_name")))
        job = Job(**payload, company_id=company.id)
        db.add(job)
        db.flush()
        _apply_classification(db, job, classify_job(job.title, job.description))
        seeded_jobs.append(job)
    db.commit()
    indexed_jobs = [_get_job_or_404(db, job.id) for job in seeded_jobs]
    indexer = JobSearchIndexer()
    for job in indexed_jobs:
        indexer.index_job(job)
    return indexed_jobs


@router.get("/dashboard/stats", response_model=DashboardStats)
def dashboard_stats(db: Session = Depends(get_db)) -> DashboardStats:
    total_jobs = db.query(func.count(Job.id)).scalar() or 0
    core_tech_roles = db.query(func.count(Job.id)).filter(Job.role_family.isnot(None), Job.role_family != "Software Engineering").scalar() or 0
    remote_jobs = db.query(func.count(Job.id)).filter(Job.remote_policy.ilike("%remote%")).scalar() or 0
    top_companies = (
        db.query(Company.name, func.count(Job.id).label("job_count"))
        .join(Job, Job.company_id == Company.id)
        .group_by(Company.name)
        .order_by(func.count(Job.id).desc(), Company.name.asc())
        .limit(5)
        .all()
    )
    role_families = (
        db.query(Job.role_family, func.count(Job.id).label("job_count"))
        .group_by(Job.role_family)
        .order_by(func.count(Job.id).desc())
        .all()
    )
    return DashboardStats(
        total_jobs=total_jobs,
        core_tech_roles=core_tech_roles,
        remote_jobs=remote_jobs,
        top_hiring_companies=[{"company": name, "job_count": count} for name, count in top_companies],
        jobs_by_role_family=[{"role_family": role_family or "Unclassified", "job_count": count} for role_family, count in role_families],
    )


@router.get("/companies", response_model=list[CompanyRead])
def list_companies(db: Session = Depends(get_db)) -> list[Company]:
    return db.query(Company).order_by(Company.name.asc()).limit(100).all()


@router.get("/companies/{company_id}", response_model=CompanyRead)
def get_company(company_id: int, db: Session = Depends(get_db)) -> Company:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company


@router.post("/resume/analyse", response_model=ResumeAnalyseResponse)
async def analyse_resume(file: UploadFile = File(...), db: Session = Depends(get_db)) -> ResumeAnalyseResponse:
    try:
        resume_text = await extract_resume_text(file)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not extract text from resume file.") from exc

    if not resume_text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume file did not contain extractable text.")

    analysis = BasicResumeParser().analyse(resume_text, file.filename)
    profile = ResumeProfile(
        original_filename=analysis.original_filename,
        extracted_text=analysis.extracted_text,
        summary=analysis.summary,
        seniority=analysis.seniority,
        target_roles=analysis.target_roles,
        extracted_skills=[skill.name for skill in analysis.extracted_skills],
    )
    # TODO: Encrypt extracted resume text before persistence for non-local deployments.
    # TODO: Add retention policy controls, delete-profile endpoint, and explicit user consent tracking.
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return ResumeAnalyseResponse(
        profile=profile,
        summary=profile.summary or "",
        extracted_skills=profile.extracted_skills,
        seniority=profile.seniority,
        target_roles=profile.target_roles,
    )


@router.post("/recommendations/jobs", response_model=JobRecommendationResponse)
def recommend_jobs(payload: JobRecommendationRequest, db: Session = Depends(get_db)) -> JobRecommendationResponse:
    profile = db.get(ResumeProfile, payload.resume_profile_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")

    resume_skills = set(profile.extracted_skills or [])
    target_roles = profile.target_roles or []
    seniority = profile.seniority
    jobs = (
        _job_query(db)
        .filter(Job.status.ilike("open"))
        .order_by(Job.skillradar_score.desc(), Job.created_at.desc())
        .limit(250)
        .all()
    )
    scored = [_score_recommendation(job, resume_skills, target_roles, seniority) for job in jobs]
    ranked = sorted(scored, key=lambda item: item["match_score"], reverse=True)[: payload.limit]

    db.query(JobRecommendation).filter(JobRecommendation.resume_profile_id == profile.id).delete()
    db.flush()
    recommendations: list[JobRecommendation] = []
    for item in ranked:
        recommendation = JobRecommendation(
            resume_profile_id=profile.id,
            job_id=item["job"].id,
            match_score=item["match_score"],
            match_summary=item["match_summary"],
            missing_skills=item["missing_skills"],
            recommended_actions=item["recommended_actions"],
        )
        db.add(recommendation)
        db.flush()
        recommendation.job = item["job"]
        recommendations.append(recommendation)
    db.commit()

    return JobRecommendationResponse(recommendations=recommendations)


def _job_query(db: Session):
    return db.query(Job).outerjoin(Company).options(joinedload(Job.company), joinedload(Job.skills).joinedload(JobSkill.skill))


def _get_job_or_404(db: Session, job_id: int) -> Job:
    job = _job_query(db).filter(Job.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


def _get_or_create_company(db: Session, name: str) -> Company:
    company = db.query(Company).filter(Company.name.ilike(name.strip())).first()
    if company:
        return company
    company = Company(name=name.strip())
    db.add(company)
    db.flush()
    return company


def _get_or_create_skill(db: Session, name: str, category: str) -> Skill:
    skill = db.query(Skill).filter(Skill.name.ilike(name)).first()
    if skill:
        if not skill.category and category:
            skill.category = category
        return skill
    skill = Skill(name=name, category=category)
    db.add(skill)
    db.flush()
    return skill


def _apply_classification(db: Session, job: Job, classification: JobClassification) -> None:
    job.role_family = classification.role_family
    job.skillradar_score = classification.skillradar_score
    db.query(JobSkill).filter(JobSkill.job_id == job.id).delete()
    db.flush()
    for extracted_skill in classification.skills:
        skill = _get_or_create_skill(db, extracted_skill.name, extracted_skill.category)
        db.add(
            JobSkill(
                job_id=job.id,
                skill_id=skill.id,
                confidence=extracted_skill.confidence,
                evidence_text=extracted_skill.evidence_text,
                is_required=extracted_skill.is_required,
                is_core=extracted_skill.is_core,
            )
        )

SENIORITY_RANK = {
    "Graduate": 1,
    "Junior": 2,
    "Mid": 3,
    "Senior": 4,
    "Lead": 5,
    "Principal": 6,
    "Architect": 7,
}

ROLE_EQUIVALENTS = {
    "Search Engineering": "Search/Elasticsearch/OpenSearch",
    "AI/ML Engineering": "MLOps/AI Platform",
    "Software Engineering": "Backend Engineering",
}


def _score_recommendation(job: Job, resume_skills: set[str], target_roles: list[str], seniority: str | None) -> dict:
    job_skill_rows = job.skills or []
    job_skills = {row.skill.name for row in job_skill_rows if row.skill}
    core_skills = {row.skill.name for row in job_skill_rows if row.skill and row.is_core}
    required_skills = {row.skill.name for row in job_skill_rows if row.skill and row.is_required}
    important_skills = core_skills or required_skills or job_skills

    overlap = resume_skills & job_skills
    core_overlap = resume_skills & important_skills
    missing_skills = sorted((important_skills or job_skills) - resume_skills)[:8]

    skill_score = len(overlap) / max(len(job_skills), 1)
    core_score = len(core_overlap) / max(len(important_skills), 1)
    role_score = _role_match_score(job.role_family, target_roles)
    seniority_score = _seniority_match_score(job.seniority, seniority)
    location_score = _location_match_score(job.remote_policy)

    match_score = round(
        (skill_score * 0.40) + (role_score * 0.20) + (seniority_score * 0.15) + (location_score * 0.10) + (core_score * 0.15),
        4,
    )
    match_summary = _build_match_summary(job, overlap, role_score, seniority_score, location_score)
    recommended_actions = _build_recommended_actions(missing_skills, role_score, seniority_score)
    return {
        "job": job,
        "match_score": min(max(match_score, 0.0), 1.0),
        "match_summary": match_summary,
        "missing_skills": missing_skills,
        "recommended_actions": recommended_actions,
    }


def _role_match_score(job_role: str | None, target_roles: list[str]) -> float:
    if not job_role or not target_roles:
        return 0.4
    normalized_job_role = ROLE_EQUIVALENTS.get(job_role, job_role)
    if normalized_job_role in target_roles:
        return 1.0
    if any(normalized_job_role.lower() in role.lower() or role.lower() in normalized_job_role.lower() for role in target_roles):
        return 0.75
    return 0.25


def _seniority_match_score(job_seniority: str | None, resume_seniority: str | None) -> float:
    if not job_seniority or not resume_seniority:
        return 0.6
    job_rank = _infer_seniority_rank(job_seniority)
    resume_rank = SENIORITY_RANK.get(resume_seniority, 3)
    distance = abs(job_rank - resume_rank)
    if distance == 0:
        return 1.0
    if distance == 1:
        return 0.75
    if distance == 2:
        return 0.45
    return 0.2


def _infer_seniority_rank(value: str) -> int:
    lowered = value.lower()
    for level, rank in SENIORITY_RANK.items():
        if level.lower() in lowered:
            return rank
    if "staff" in lowered:
        return SENIORITY_RANK["Principal"]
    return SENIORITY_RANK["Mid"]


def _location_match_score(remote_policy: str | None) -> float:
    if not remote_policy:
        return 0.6
    lowered = remote_policy.lower()
    if "remote" in lowered or "hybrid" in lowered:
        return 1.0
    return 0.55


def _build_match_summary(job: Job, overlap: set[str], role_score: float, seniority_score: float, location_score: float) -> str:
    skill_text = ", ".join(sorted(overlap)[:6]) if overlap else "limited direct skill overlap"
    role_text = "role family aligns" if role_score >= 0.75 else "role family may be adjacent"
    seniority_text = "seniority aligns" if seniority_score >= 0.75 else "seniority may need review"
    location_text = "remote/location compatible" if location_score >= 0.9 else "location compatibility is uncertain"
    return f"{job.title}: {skill_text}; {role_text}; {seniority_text}; {location_text}."


def _build_recommended_actions(missing_skills: list[str], role_score: float, seniority_score: float) -> list[str]:
    actions: list[str] = []
    if missing_skills:
        actions.append(f"Prioritise evidence or upskilling for: {', '.join(missing_skills[:4])}.")
    if role_score < 0.75:
        actions.append("Tailor the resume summary toward this role family before applying.")
    if seniority_score < 0.75:
        actions.append("Check the job seniority expectations and highlight scope, ownership, and impact accordingly.")
    if not actions:
        actions.append("Apply with a tailored cover note referencing the strongest matching skills.")
    return actions
