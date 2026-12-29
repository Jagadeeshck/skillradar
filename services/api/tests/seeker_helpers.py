from __future__ import annotations

from app.models import Company, Job, JobSkill, ResumeProfile, Skill


def make_job(db, title="Backend Engineer", skills=(), company="Acme", **fields):  # type: ignore[no-untyped-def]
    """skills: iterable of (name, is_core, is_required)."""
    company_row = db.query(Company).filter(Company.name == company).first() or Company(name=company)
    defaults = {"description": "Build services.", "status": "open", "source": "greenhouse", "remote_policy": "remote", "seniority": "Senior", "role_family": "Backend Engineering"}
    job = Job(company=company_row, title=title, **{**defaults, **fields})
    db.add(job)
    db.flush()
    for name, is_core, is_required in skills:
        skill = db.query(Skill).filter(Skill.name == name).first() or Skill(name=name)
        db.add(skill)
        db.flush()
        db.add(JobSkill(job_id=job.id, skill_id=skill.id, is_core=is_core, is_required=is_required))
    db.commit()
    db.refresh(job)
    return job


def make_resume(db, user, skills=("Python",), target_roles=("Backend Engineering",), seniority="Senior"):  # type: ignore[no-untyped-def]
    profile = ResumeProfile(
        owner_user_id=user.id,
        original_filename="resume.txt",
        extracted_text="synthetic resume text",
        extracted_skills=list(skills),
        target_roles=list(target_roles),
        seniority=seniority,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile
