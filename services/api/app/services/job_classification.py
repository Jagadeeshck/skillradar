from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Job, JobSkill, Skill
from app.services.apm_observability import capture_observed_span
from app.services.classifier import JobClassification


def get_or_create_skill(db: Session, name: str, category: str) -> Skill:
    skill = db.query(Skill).filter(Skill.name.ilike(name)).first()
    if skill:
        if not skill.category and category:
            skill.category = category
        return skill
    skill = Skill(name=name, category=category)
    db.add(skill)
    db.flush()
    return skill


def apply_classification(db: Session, job: Job, classification: JobClassification) -> None:
    job.role_family = classification.role_family
    job.skillradar_score = classification.skillradar_score
    with capture_observed_span("db.job_skill.upsert", "db.sqlalchemy", {"skillradar.skills_count": len(classification.skills)}):
        db.query(JobSkill).filter(JobSkill.job_id == job.id).delete()
        db.flush()
        for extracted_skill in classification.skills:
            skill = get_or_create_skill(db, extracted_skill.name, extracted_skill.category)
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
