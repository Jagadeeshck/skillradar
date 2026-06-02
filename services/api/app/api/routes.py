from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Company, Job
from app.schemas import (
    CompanyRead,
    JobCreate,
    JobRead,
    JobRecommendationRequest,
    JobRecommendationResponse,
    ResumeAnalyseRequest,
    ResumeAnalyseResponse,
)
from app.services.resume_parser import BasicResumeParser

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "skillradar-api"}


@router.get("/jobs", response_model=list[JobRead])
def list_jobs(db: Session = Depends(get_db)) -> list[Job]:
    return db.query(Job).order_by(Job.created_at.desc()).limit(100).all()


@router.get("/jobs/{job_id}", response_model=JobRead)
def get_job(job_id: int, db: Session = Depends(get_db)) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


@router.post("/jobs", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job(payload: JobCreate, db: Session = Depends(get_db)) -> Job:
    job = Job(**payload.model_dump())
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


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
