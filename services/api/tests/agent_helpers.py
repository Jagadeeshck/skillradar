"""Synthetic fixtures for the SkillRadar Agent tests."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from doc_helpers import make_document
from seeker_helpers import make_job, make_resume

from app.models import AgentPreferences, JobApplication

NOW = datetime(2026, 6, 10, 9, 0, tzinfo=UTC)  # 10:00 in Europe/London (BST)


def seeker(db, make_user, **prefs: Any):  # type: ignore[no-untyped-def]
    """A job seeker with a resume profile, a base CV and agent preferences (enabled)."""
    from app.services.agent_shortlist import get_or_create_preferences

    user = make_user("job_seeker")
    make_resume(db, user, skills=("Python", "Docker"))
    make_document(db, user)
    row = get_or_create_preferences(db, user.id)
    row.enabled = True
    for name, value in prefs.items():
        setattr(row, name, value)
    db.commit()
    return user


def live_job(db, title="Backend Engineer", company="Acme", days_old=1, base=NOW, skills=(("Python", True, True), ("Docker", False, True)), **fields: Any):  # type: ignore[no-untyped-def]
    values: dict[str, Any] = {
        "source": "greenhouse",
        "first_seen_at": base - timedelta(days=days_old),
        "work_mode": "remote",
        "country_code": "GB",
        "apply_url": "https://boards.greenhouse.io/acme/jobs/1",
    }
    values.update(fields)
    return make_job(db, title=title, company=company, skills=skills, **values)


def application_count(db, user) -> int:  # type: ignore[no-untyped-def]
    return db.query(JobApplication).filter(JobApplication.user_id == user.id).count()


def prefs_row(db, user) -> AgentPreferences:  # type: ignore[no-untyped-def]
    return db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).one()
