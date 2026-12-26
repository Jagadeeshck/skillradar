from __future__ import annotations

from datetime import datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.apm import capture_span, set_transaction_name
from app.services.apm_observability import capture_observed_span, record_exception, stable_hash
from app.core.auth import require_role, require_user
from app.core.config import settings
from app.db.session import get_db
from app.models import Company, IngestionRun, Job, JobRecommendation, JobSkill, JobSource, ResumeProfile, Skill, User
from app.schemas import (
    CompanyRead,
    DashboardStats,
    JobClassificationResponse,
    IngestionRunCreate,
    IngestionRunRead,
    JobSourceCreate,
    JobSourceRead,
    JobCreate,
    JobCountResponse,
    JobRead,
    JobRecommendationRequest,
    JobRecommendationResponse,
    ResumeAnalyseResponse,
)
from app.services.cache import redis_get_demo_key, redis_ping, redis_set_demo_key
from app.services.classifier import classify_job
from app.services.job_classification import apply_classification
from app.services.resume_parser import ResumeTooLargeError, extract_resume_text, get_resume_parser
from app.services.search import JOB_INDEX_NAME, JobSearchIndexer
from app.services.observability import (
    emit_frontend_event,
    emit_job_classified,
    emit_job_created,
    emit_recommendations_generated,
    emit_resume_analysed,
    emit_resume_uploaded,
    emit_ingestion_source_blocked_for_compliance,
    validate_frontend_event_name,
)
from app.services.seed_data import sample_jobs
from app.services.ingestion.service import run_ingestion, seed_global_banks_sources

router = APIRouter()


class TelemetryEventPayload(BaseModel):
    event_name: str = Field(min_length=3, max_length=80)
    timestamp: datetime
    session_id: str = Field(min_length=8, max_length=128)
    user_id: str | None = Field(default=None, max_length=128)
    page: str | None = Field(default=None, max_length=300)
    attributes: dict[str, Any] = Field(default_factory=dict)


class TelemetryEventResponse(BaseModel):
    status: str


class ApmStatusResponse(BaseModel):
    apm_enabled: bool
    apm_service_name: str
    apm_server_url: str
    apm_environment: str
    apm_transaction_sample_rate: float
    can_reach_apm_server: bool
    error: str | None = None


class ApmTestTransactionResponse(BaseModel):
    status: str
    postgres: str
    redis: str
    elasticsearch: str
    jobs_count: int


@router.get("/health")
def health() -> dict[str, str]:
    set_transaction_name("skillradar.health")
    return {"status": "ok", "service": "skillradar-api"}


@router.get("/observability/apm/status", response_model=ApmStatusResponse, dependencies=[Depends(require_role("admin"))])
def apm_status() -> ApmStatusResponse:
    set_transaction_name("skillradar.observability.apm.status")
    can_reach = False
    error: str | None = None
    try:
        response = httpx.get(settings.elastic_apm_server_url, timeout=1.5)
        can_reach = response.status_code < 500
        if not can_reach:
            error = f"APM server returned HTTP {response.status_code}"
    except Exception as exc:
        error = exc.__class__.__name__
    return ApmStatusResponse(
        apm_enabled=settings.elastic_apm_enabled,
        apm_service_name=settings.elastic_apm_service_name,
        apm_server_url=_safe_url(settings.elastic_apm_server_url),
        apm_environment=settings.elastic_apm_environment,
        apm_transaction_sample_rate=settings.elastic_apm_transaction_sample_rate,
        can_reach_apm_server=can_reach,
        error=error,
    )


@router.post("/observability/apm/test-transaction", response_model=ApmTestTransactionResponse, dependencies=[Depends(require_role("admin"))])
def apm_test_transaction(db: Session = Depends(get_db)) -> ApmTestTransactionResponse:
    set_transaction_name("skillradar.apm.test_transaction")
    postgres_status = "ok"
    redis_status = "ok"
    elasticsearch_status = "ok"
    jobs_count = 0

    try:
        with capture_span(
            "db.test_query",
            "db.postgresql",
            labels={"db.operation": "count", "db.table": "jobs"},
        ):
            jobs_count = db.query(func.count(Job.id)).scalar() or 0
    except Exception as exc:
        postgres_status = "error"
        record_exception(exc, {"skillradar.apm_diagnostic": "postgres"})

    try:
        with capture_span(
            "redis.test_ping",
            "cache.redis",
            labels={"redis.operation": "diagnostic"},
        ):
            redis_ping()
            demo_key = "test-transaction"
            demo_value = "skillradar-apm-demo"
            redis_set_demo_key(demo_key, demo_value, ttl_seconds=60)
            if redis_get_demo_key(demo_key) != demo_value:
                redis_status = "error"
    except Exception as exc:
        redis_status = "error"
        record_exception(exc, {"skillradar.apm_diagnostic": "redis"})

    try:
        with capture_span(
            "elasticsearch.test_ping",
            "db.elasticsearch",
            labels={"elasticsearch.index": JOB_INDEX_NAME},
        ):
            client = JobSearchIndexer().client
            if not client.ping():
                elasticsearch_status = "error"
            client.indices.exists(index=JOB_INDEX_NAME)
    except Exception as exc:
        elasticsearch_status = "error"
        record_exception(
            exc,
            {"skillradar.apm_diagnostic": "elasticsearch", "elasticsearch.index": JOB_INDEX_NAME},
        )

    with capture_span(
        "app.test_work",
        "app",
        labels={"skillradar.apm_diagnostic": "deterministic_work"},
    ):
        checksum = sum(index * index for index in range(1, 128))
        if checksum != 690880:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="APM diagnostic calculation failed",
            )

    return ApmTestTransactionResponse(
        status="ok",
        postgres=postgres_status,
        redis=redis_status,
        elasticsearch=elasticsearch_status,
        jobs_count=jobs_count,
    )


@router.post("/telemetry/events", response_model=TelemetryEventResponse)
def record_frontend_event(payload: TelemetryEventPayload, user: User = Depends(require_user)) -> TelemetryEventResponse:
    set_transaction_name("skillradar.frontend.telemetry")
    if not validate_frontend_event_name(payload.event_name):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Unsupported telemetry event name")
    emit_frontend_event(
        event_name=payload.event_name,
        timestamp=payload.timestamp,
        session_id=payload.session_id,
        user_id=stable_hash(user.id),
        page=payload.page,
        attributes=payload.attributes,
    )
    return TelemetryEventResponse(status="ok")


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
    set_transaction_name("skillradar.jobs.list")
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


@router.get("/jobs/count", response_model=JobCountResponse)
def count_jobs(db: Session = Depends(get_db)) -> JobCountResponse:
    total_jobs = db.query(func.count(Job.id)).scalar() or 0
    open_jobs = db.query(func.count(Job.id)).filter(Job.status.ilike("open")).scalar() or 0
    return JobCountResponse(total_jobs=total_jobs, open_jobs=open_jobs)


@router.get("/jobs/{job_id}", response_model=JobRead)
def get_job(job_id: int, db: Session = Depends(get_db)) -> Job:
    set_transaction_name("skillradar.jobs.get")
    job = _get_job_or_404(db, job_id)
    return job


@router.post("/jobs", response_model=JobRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_role("admin"))])
def create_job(payload: JobCreate, db: Session = Depends(get_db)) -> Job:
    set_transaction_name("skillradar.jobs.create")
    job_data = payload.model_dump(exclude={"company_name"})
    if payload.company_name and job_data.get("company_id") is None:
        company = _get_or_create_company(db, payload.company_name)
        job_data["company_id"] = company.id
    with capture_span("job creation", "skillradar.job"):
        job = Job(**job_data)
        db.add(job)
        db.commit()
    job = _get_job_or_404(db, job.id)
    JobSearchIndexer().index_job(job)
    emit_job_created(
        company=job.company.name if job.company else payload.company_name,
        role_family=job.role_family,
        skillradar_score=job.skillradar_score,
        skills_count=len(job.skills or []),
        source="api",
    )
    return job


@router.post("/jobs/{job_id}/classify", response_model=JobClassificationResponse, dependencies=[Depends(require_role("admin"))])
def classify_existing_job(job_id: int, db: Session = Depends(get_db)) -> JobClassificationResponse:
    set_transaction_name("skillradar.jobs.classify")
    job = _get_job_or_404(db, job_id)
    with capture_span("job classification", "skillradar.classifier"):
        classification = classify_job(job.title, job.description)
    apply_classification(db, job, classification)
    db.commit()
    job = _get_job_or_404(db, job_id)
    JobSearchIndexer().index_job(job)
    emit_job_classified(
        company=job.company.name if job.company else None,
        role_family=job.role_family,
        skillradar_score=job.skillradar_score,
        skills_count=len(job.skills or []),
        source="api",
    )
    return JobClassificationResponse(job=job)


@router.post("/seed", response_model=list[JobRead], status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_role("admin"))])
def seed_jobs(db: Session = Depends(get_db)) -> list[Job]:
    set_transaction_name("skillradar.seed")
    seeded_jobs: list[Job] = []
    for seed_payload in sample_jobs():
        payload = dict(seed_payload)
        company_name = str(payload.pop("company_name")).strip()
        title = str(payload["title"]).strip()
        existing = (
            db.query(Job)
            .join(Company)
            .filter(Job.title.ilike(title), Company.name.ilike(company_name))
            .first()
        )
        if existing:
            existing.status = "open"
            for field, value in payload.items():
                setattr(existing, field, value)
            with capture_span("job classification", "skillradar.classifier"):
                apply_classification(db, existing, classify_job(existing.title, existing.description))
            seeded_jobs.append(existing)
            continue
        company = _get_or_create_company(db, company_name)
        payload["status"] = "open"
        job = Job(**payload, company_id=company.id)
        db.add(job)
        db.flush()
        with capture_span("job classification", "skillradar.classifier"):
            apply_classification(db, job, classify_job(job.title, job.description))
        seeded_jobs.append(job)
    db.commit()
    indexed_jobs = [_get_job_or_404(db, job.id) for job in seeded_jobs]
    indexer = JobSearchIndexer()
    for job in indexed_jobs:
        indexer.index_job(job)
    return indexed_jobs


@router.get("/sources", response_model=list[JobSourceRead], dependencies=[Depends(require_role("admin"))])
def list_sources(db: Session = Depends(get_db)) -> list[JobSource]:
    return db.query(JobSource).order_by(JobSource.name.asc()).limit(250).all()


@router.post("/sources", response_model=JobSourceRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_role("admin"))])
def create_source(payload: JobSourceCreate, db: Session = Depends(get_db)) -> JobSource:
    source = JobSource(**payload.model_dump())
    db.add(source)
    db.commit()
    db.refresh(source)
    emit_frontend_event(event_name="source.created", session_id="api", page="/sources", attributes={"provider": source.provider, "mode": source.mode, "compliance_status": source.compliance_status})
    return source


@router.get("/sources/{source_id}", response_model=JobSourceRead, dependencies=[Depends(require_role("admin"))])
def get_source(source_id: int, db: Session = Depends(get_db)) -> JobSource:
    source = db.get(JobSource, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return source


@router.post("/sources/{source_id}/run", response_model=IngestionRunRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_role("admin"))])
def run_source(source_id: int, db: Session = Depends(get_db)) -> IngestionRun:
    source = db.get(JobSource, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    if source.compliance_status == "blocked":
        emit_ingestion_source_blocked_for_compliance(source=source.name, provider=source.provider, mode=source.mode, reason="blocked_source")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Source is blocked for compliance review")
    config = {"provider": source.provider, "mode": source.mode, "base_url": source.base_url, "company_name": source.name, "allowed": source.enabled}
    return run_ingestion(db, source.provider, config)


@router.post("/ingestion/runs/global-banks-poc", response_model=IngestionRunRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_role("admin"))])
def run_global_banks_poc(db: Session = Depends(get_db)) -> IngestionRun:
    set_transaction_name("skillradar.ingestion.run")
    seed_global_banks_sources(db)
    run = run_ingestion(db, "global_banks_watchlist", {"provider": "global_banks_watchlist", "mode": "mock", "limit": 10})
    run.mode = "mock"
    run.compliance_status = "mock_only"
    return run


@router.post("/ingestion/runs/mock-linkedin", response_model=IngestionRunRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_role("admin"))])
def run_mock_linkedin(db: Session = Depends(get_db)) -> IngestionRun:
    set_transaction_name("skillradar.ingestion.run")
    run = run_ingestion(db, "mock_linkedin", {"provider": "mock_linkedin", "mode": "mock", "limit": 10})
    run.mode = "mock"
    run.compliance_status = "mock_only"  # response_model ignores this; retained for explicit route semantics.
    return run


@router.post("/ingestion/runs/mock-indeed", response_model=IngestionRunRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_role("admin"))])
def run_mock_indeed(db: Session = Depends(get_db)) -> IngestionRun:
    set_transaction_name("skillradar.ingestion.run")
    run = run_ingestion(db, "mock_indeed", {"provider": "mock_indeed", "mode": "mock", "limit": 10})
    run.mode = "mock"
    run.compliance_status = "mock_only"
    return run


@router.post("/ingestion/runs", response_model=IngestionRunRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_role("admin"))])
def create_ingestion_run(payload: IngestionRunCreate, db: Session = Depends(get_db)) -> IngestionRun:
    set_transaction_name("skillradar.ingestion.run")
    return run_ingestion(db, payload.source, payload.config)


@router.get("/ingestion/runs", response_model=list[IngestionRunRead], dependencies=[Depends(require_role("admin"))])
def list_ingestion_runs(db: Session = Depends(get_db)) -> list[IngestionRun]:
    set_transaction_name("skillradar.ingestion.list_runs")
    return db.query(IngestionRun).order_by(IngestionRun.started_at.desc(), IngestionRun.id.desc()).limit(50).all()


@router.get("/ingestion/runs/{run_id}", response_model=IngestionRunRead, dependencies=[Depends(require_role("admin"))])
def get_ingestion_run(run_id: int, db: Session = Depends(get_db)) -> IngestionRun:
    run = db.get(IngestionRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion run not found")
    return run


@router.get("/dashboard/stats", response_model=DashboardStats)
def dashboard_stats(db: Session = Depends(get_db)) -> DashboardStats:
    set_transaction_name("skillradar.dashboard.stats")
    total_jobs = db.query(func.count(Job.id)).scalar() or 0
    open_jobs = db.query(func.count(Job.id)).filter(Job.status.ilike("open")).scalar() or 0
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
        open_jobs=open_jobs,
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
async def analyse_resume(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_user)) -> ResumeAnalyseResponse:
    set_transaction_name("skillradar.resume.analyse")
    try:
        with capture_span("resume text extraction", "skillradar.resume"):
            resume_text = await extract_resume_text(file)
    except ResumeTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not extract text from resume file.") from exc

    if not resume_text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume file did not contain extractable text.")

    emit_resume_uploaded(resume_file_type=_file_type(file.filename, file.content_type), source="api")
    analysis = await run_in_threadpool(get_resume_parser().analyse, resume_text, file.filename)
    profile = ResumeProfile(
        owner_user_id=user.id,
        original_filename=analysis.original_filename,
        extracted_text=analysis.extracted_text,
        summary=analysis.summary,
        seniority=analysis.seniority,
        target_roles=analysis.target_roles,
        extracted_skills=[skill.name for skill in analysis.extracted_skills],
        years_experience=analysis.years_experience,
        education=analysis.education,
        titles=analysis.titles,
        parser=analysis.parser,
    )
    # TODO: Encrypt extracted resume text before persistence for non-local deployments.
    # TODO: Add retention policy controls, delete-profile endpoint, and explicit user consent tracking.
    with capture_observed_span("resume.profile.persist", "skillradar.resume", {"skillradar.resume_file_type": _file_type(file.filename, file.content_type), "skillradar.skills_count": len(profile.extracted_skills or []), "skillradar.seniority": profile.seniority, "skillradar.target_role_count": len(profile.target_roles or [])}):
        db.add(profile)
        db.commit()
        db.refresh(profile)
    emit_resume_analysed(
        skills_count=len(profile.extracted_skills or []),
        resume_file_type=_file_type(file.filename, file.content_type),
        resume_seniority=profile.seniority,
        target_roles=profile.target_roles,
        source="api",
    )
    return ResumeAnalyseResponse(
        profile=profile,
        summary=profile.summary or "",
        extracted_skills=profile.extracted_skills,
        seniority=profile.seniority,
        target_roles=profile.target_roles,
        titles=profile.titles or [],
        years_experience=profile.years_experience,
        education=profile.education or [],
        parser=profile.parser,
    )


@router.post("/recommendations/jobs", response_model=JobRecommendationResponse)
def recommend_jobs(payload: JobRecommendationRequest, db: Session = Depends(get_db), user: User = Depends(require_user)) -> JobRecommendationResponse:
    set_transaction_name("skillradar.recommendations.jobs")
    with capture_observed_span("recommendation.load_profile", "skillradar.recommendation", {"skillradar.resume_profile_id_hash": stable_hash(payload.resume_profile_id)}):
        profile = db.get(ResumeProfile, payload.resume_profile_id)
    if profile is None or profile.owner_user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume profile not found")

    resume_skills = set(profile.extracted_skills or [])
    target_roles = profile.target_roles or []
    seniority = profile.seniority
    with capture_observed_span("recommendation.load_candidate_jobs", "skillradar.recommendation", {"skillradar.resume_skills_count": len(resume_skills)}):
        jobs = (
            _job_query(db)
        .filter(Job.status.ilike("open"))
        .order_by(Job.skillradar_score.desc(), Job.created_at.desc())
        .limit(250)
        .all()
        )
    if not jobs:
        with capture_observed_span("recommendation.persist_results", "skillradar.recommendation", {"skillradar.resume_profile_id_hash": stable_hash(profile.id)}):
            db.query(JobRecommendation).filter(JobRecommendation.resume_profile_id == profile.id).delete()
            db.commit()
        emit_recommendations_generated(
            recommendations_count=0,
            match_score_avg=0.0,
            target_roles=target_roles,
            source="api",
        )
        return JobRecommendationResponse(
            recommendations=[],
            message="No open jobs are available yet. Seed or ingest jobs to generate recommendations.",
        )

    with capture_observed_span("recommendation.score_jobs", "skillradar.recommendation", {"skillradar.resume_profile_id_hash": stable_hash(profile.id), "skillradar.resume_skills_count": len(resume_skills), "skillradar.candidate_jobs_count": len(jobs)}):
        scored = [_score_recommendation(job, resume_skills, target_roles, seniority) for job in jobs]
        ranked = sorted(scored, key=lambda item: item["match_score"], reverse=True)[: payload.limit]

    with capture_observed_span("recommendation.persist_results", "skillradar.recommendation", {"skillradar.resume_profile_id_hash": stable_hash(profile.id)}):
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

    match_score_avg = round(sum(item.match_score for item in recommendations) / len(recommendations), 4) if recommendations else 0.0
    emit_recommendations_generated(
        recommendations_count=len(recommendations),
        match_score_avg=match_score_avg,
        target_roles=target_roles,
        source="api",
    )
    with capture_observed_span("recommendation.return_response", "skillradar.recommendation", {"skillradar.recommendations_count": len(recommendations), "skillradar.match_score_avg": match_score_avg}):
        return JobRecommendationResponse(recommendations=recommendations)


def _safe_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        netloc = host
        if parts.port is not None:
            netloc = f"{host}:{parts.port}"
        return urlunsplit((parts.scheme, netloc, parts.path, "", ""))
    except Exception:
        return ""


def _file_type(filename: str | None, content_type: str | None) -> str:
    if filename and "." in filename:
        return filename.rsplit(".", 1)[-1].lower()
    return (content_type or "unknown").lower()[:80]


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
