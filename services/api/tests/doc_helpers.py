"""Synthetic structured CV content and helpers for resume document tests."""
from __future__ import annotations

import copy
from typing import Any

from app.models import ResumeDocument, ResumeProfile

SAMPLE_CONTENT: dict[str, Any] = {
    "contact": {"name": "Alex Example", "email": "alex.example@example.test", "phone": "07700 900123", "location": "Leeds, UK", "links": []},
    "summary": "Backend engineer with experience of Python and PostgreSQL.",
    "experience": [
        {
            "title": "Senior Backend Engineer", "employer": "Acme Synthetic Ltd", "location": "Leeds", "start": "Mar 2021", "end": "Present", "current": True,
            "bullets": [
                "Responsible for managing FastAPI services handling 2 million requests a day",
                "I built deployment pipelines with Terraform",
                "Manage the on-call rota for the platform team",
            ],
        },
        {
            "title": "Backend Engineer", "employer": "Example Labs", "location": "London", "start": "Jan 2018", "end": "Feb 2021", "current": False,
            "bullets": [
                "Migrated 12 services to Kubernetes",
                "Manage the release process for 4 teams",
                "Basically reduced cloud costs by £30,000 a year",
            ],
        },
    ],
    "education": [{"text": "BSc Computer Science, Example University, 2017", "has_degree": True}],
    "skills": ["Docker", "Python", "FastAPI", "PostgreSQL", "Kubernetes", "Terraform"],
    "certifications": [],
    "projects": [],
}


def sample_content() -> dict[str, Any]:
    return copy.deepcopy(SAMPLE_CONTENT)


def make_document(db, user, content=None, *, kind="base", target_job_id=None, variant="en-GB", profile=None):  # type: ignore[no-untyped-def]
    if profile is None:
        profile = db.query(ResumeProfile).filter(ResumeProfile.owner_user_id == user.id).first()
    if profile is None:
        profile = ResumeProfile(owner_user_id=user.id, original_filename="cv.txt", extracted_text="synthetic", extracted_skills=[], target_roles=[])
        db.add(profile)
        db.flush()
    document = ResumeDocument(
        user_id=user.id, resume_profile_id=profile.id, kind=kind, target_job_id=target_job_id, title="Base CV", variant=variant, content=content or sample_content()
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document
