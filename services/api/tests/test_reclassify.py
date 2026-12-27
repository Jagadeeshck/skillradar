from __future__ import annotations

from app.models import Job, JobSkill, Skill
from app.scripts.reclassify_jobs import reclassify
from tests.seeker_helpers import make_job


def job_skill_names(db, job: Job) -> set[str]:  # type: ignore[no-untyped-def]
    rows = db.query(Skill.name).join(JobSkill, JobSkill.skill_id == Skill.id).filter(JobSkill.job_id == job.id).all()
    return {name for (name,) in rows}


def test_reclassify_removes_wrong_go_and_keeps_right_one(db_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    bumps: list[int] = []
    monkeypatch.setattr("app.scripts.reclassify_jobs.insights_cache.bump_version", lambda: bumps.append(1))
    wrong = make_job(db_session, "Sales Manager", skills=[("Go", False, False), ("Python", True, False)], description="We go the extra mile. Python reporting.")
    right = make_job(db_session, "Engineer", skills=[("Go", False, False)], description="Experience with Go, Python and Kubernetes.")

    report = reclassify(db_session, batch_size=1, dry_run=True)
    assert report["dry_run"] is True and report["scanned"] == 2 and report["changed"] == 2
    assert "Go" in job_skill_names(db_session, wrong) and bumps == []

    report = reclassify(db_session, batch_size=1)
    assert report["scanned"] == 2 and bumps == [1]
    db_session.expire_all()
    assert job_skill_names(db_session, wrong) == {"Python"}
    assert {"Go", "Python", "Kubernetes"} <= job_skill_names(db_session, right)
    top = {name: (before, after) for name, before, after in report["top"]}  # type: ignore[misc]
    assert top["Go"] == (100.0, 50.0)


def test_reclassify_source_filter(db_session) -> None:  # type: ignore[no-untyped-def]
    one = make_job(db_session, "A", skills=[("Go", False, False)], description="We go far.", source="lever")
    two = make_job(db_session, "B", skills=[("Go", False, False)], description="We go far.", source="greenhouse")
    reclassify(db_session, source="lever")
    db_session.expire_all()
    assert job_skill_names(db_session, one) == set()
    assert job_skill_names(db_session, two) == {"Go"}
