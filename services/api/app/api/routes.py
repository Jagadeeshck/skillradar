from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.db.session import get_db
from app.models import Company, Job, JobSkill, Skill
from app.schemas import (
    CompanyRead,
    DashboardStats,
    JobClassificationResponse,
    JobCreate,
    JobRead,
    JobRecommendationRequest,
    JobRecommendationResponse,
    ResumeAnalyseRequest,
    ResumeAnalyseResponse,
)
from app.services.classifier import JobClassification, classify_job
from app.services.resume_parser import BasicResumeParser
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
def analyse_resume(payload: ResumeAnalyseRequest) -> ResumeAnalyseResponse:
    return BasicResumeParser().analyse(payload.resume_text)


@router.post("/recommendations/jobs", response_model=JobRecommendationResponse)
def recommend_jobs(payload: JobRecommendationRequest) -> JobRecommendationResponse:
    _ = payload
    return JobRecommendationResponse()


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
