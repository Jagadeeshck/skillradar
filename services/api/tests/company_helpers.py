from __future__ import annotations

from datetime import UTC, datetime

from app.models import Job, JobSkill, Skill
from app.services.companies import get_or_create_company
from app.services.job_origin import data_origin


def add_job(db, company, title="Backend Engineer", source="greenhouse", skills=(), **fields):  # type: ignore[no-untyped-def]
    """Insert a job through the shared company helper, as ingestion does."""
    row = get_or_create_company(db, company, data_origin(source))
    defaults = {
        "description": "Build services.",
        "status": "open",
        "role_family": "Backend Engineering",
        "city": "London",
        "country_code": "GB",
        "work_mode": "hybrid",
        "first_seen_at": datetime.now(UTC),
    }
    job = Job(company_id=row.id, title=title, source=source, **{**defaults, **fields})
    db.add(job)
    db.flush()
    for name in skills:
        skill = db.query(Skill).filter(Skill.name == name).first() or Skill(name=name)
        db.add(skill)
        db.flush()
        db.add(JobSkill(job_id=job.id, skill_id=skill.id, is_core=True, is_required=True))
    db.commit()
    db.refresh(job)
    return job


REVIEW = {
    "relationship": "employed",
    "rating_culture": 4,
    "rating_work_life": 3,
    "rating_pay_benefits": 4,
    "rating_management": 5,
    "rating_growth": 4,
    "pros": "Supportive team and clear goals.",
    "cons": "Slow releases.",
}
