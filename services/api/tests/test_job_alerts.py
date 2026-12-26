from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.models import JobAlert, Notification
from app.services.job_alerts import evaluate_alerts
from seeker_helpers import make_job, make_resume

PAST = datetime(2020, 1, 1, tzinfo=UTC)


def _alert(db, user, criteria, last_checked_at=PAST, is_active=True, name="alert"):  # type: ignore[no-untyped-def]
    alert = JobAlert(user_id=user.id, name=name, criteria=criteria, is_active=is_active, last_checked_at=last_checked_at)
    db.add(alert)
    db.commit()
    return alert


def _notifications(db, user):  # type: ignore[no-untyped-def]
    return db.query(Notification).filter(Notification.user_id == user.id).all()


def test_alert_crud(raw_client, make_user, auth_headers):
    headers = auth_headers(make_user("job_seeker"))
    created = raw_client.post("/job-alerts", json={"name": "Py", "criteria": {"skills": ["Python"], "min_match_score": 0.5}}, headers=headers)
    assert created.status_code == 201
    alert_id = created.json()["id"]
    assert created.json()["criteria"]["skills"] == ["Python"]
    assert created.json()["is_active"] is True
    patched = raw_client.patch(f"/job-alerts/{alert_id}", json={"is_active": False, "criteria": {"city": "London"}}, headers=headers).json()
    assert patched["is_active"] is False
    assert patched["criteria"]["city"] == "London"
    assert patched["criteria"]["skills"] is None
    assert len(raw_client.get("/job-alerts", headers=headers).json()) == 1
    assert raw_client.delete(f"/job-alerts/{alert_id}", headers=headers).status_code == 204
    assert raw_client.get("/job-alerts", headers=headers).json() == []


def test_alert_cap_and_validation(raw_client, make_user, auth_headers):
    headers = auth_headers(make_user("job_seeker"))
    assert raw_client.post("/job-alerts", json={"name": "x", "criteria": {}}, headers=headers).status_code == 422
    assert raw_client.post("/job-alerts", json={"name": "x", "criteria": {"keyword": "  "}}, headers=headers).status_code == 422
    assert raw_client.post("/job-alerts", json={"name": "x", "criteria": {"skills": [str(i) for i in range(11)]}}, headers=headers).status_code == 422
    assert raw_client.post("/job-alerts", json={"name": "x" * 121, "criteria": {"keyword": "a"}}, headers=headers).status_code == 422
    for i in range(10):
        assert raw_client.post("/job-alerts", json={"name": f"a{i}", "criteria": {"keyword": "a"}}, headers=headers).status_code == 201
    over = raw_client.post("/job-alerts", json={"name": "extra", "criteria": {"keyword": "a"}}, headers=headers)
    assert over.status_code == 409
    assert over.json()["detail"] == "alert_limit_reached"


def test_alert_cross_user_roles(raw_client, make_user, auth_headers, db_session):
    owner, other, recruiter = make_user("job_seeker"), make_user("job_seeker"), make_user("recruiter")
    alert = _alert(db_session, owner, {"keyword": "x"})
    headers = auth_headers(other)
    assert raw_client.patch(f"/job-alerts/{alert.id}", json={"name": "n"}, headers=headers).status_code == 404
    assert raw_client.delete(f"/job-alerts/{alert.id}", headers=headers).status_code == 404
    assert raw_client.get("/job-alerts", headers=headers).json() == []
    assert raw_client.get("/job-alerts", headers=auth_headers(recruiter)).status_code == 403
    assert raw_client.post("/job-alerts/run", headers=auth_headers(recruiter)).status_code == 403
    assert raw_client.get("/job-alerts").status_code == 401


def test_evaluate_only_new_jobs_and_no_duplicates(db_session, make_user):
    user = make_user("job_seeker")
    old = make_job(db_session, title="Old Python Job")
    cutoff = datetime.now(UTC) + timedelta(seconds=1)
    alert = _alert(db_session, user, {"keyword": "python"}, last_checked_at=cutoff)
    assert evaluate_alerts(db_session, now=cutoff + timedelta(seconds=1)) == 0
    new = make_job(db_session, title="New Python Job", company="Globex")
    new.created_at = cutoff + timedelta(seconds=5)
    other = make_job(db_session, title="Cook")
    other.created_at = cutoff + timedelta(seconds=5)
    db_session.commit()
    later = cutoff + timedelta(seconds=10)
    assert evaluate_alerts(db_session, now=later) == 1
    notes = _notifications(db_session, user)
    assert [n.job_id for n in notes] == [new.id]
    assert notes[0].alert_id == alert.id
    assert notes[0].body == "New Python Job at Globex"
    assert "@" not in notes[0].body
    assert evaluate_alerts(db_session, now=later + timedelta(seconds=1)) == 0
    # a reset checkpoint still never duplicates
    alert.last_checked_at = PAST
    db_session.commit()
    evaluate_alerts(db_session, now=later + timedelta(seconds=2))
    assert len([n for n in _notifications(db_session, user) if n.job_id == new.id]) == 1
    assert {n.job_id for n in _notifications(db_session, user)} == {old.id, new.id}


def test_criteria_filters(db_session, make_user):
    user = make_user("job_seeker")
    match = make_job(db_session, title="Match", skills=[("Python", True, True), ("AWS", False, False)], role_family="Data", country="UK", city="London", remote_policy="remote", skillradar_score=80)
    make_job(db_session, title="WrongSkill", skills=[("Python", True, True)], role_family="Data", country="UK", city="London", remote_policy="remote", skillradar_score=80)
    make_job(db_session, title="WrongCountry", skills=[("Python", True, True), ("AWS", False, False)], role_family="Data", country="US", city="London", remote_policy="remote", skillradar_score=80)
    make_job(db_session, title="LowScore", skills=[("Python", True, True), ("AWS", False, False)], role_family="Data", country="UK", city="London", remote_policy="remote", skillradar_score=10)
    closed = make_job(db_session, title="Closed", skills=[("Python", True, True), ("AWS", False, False)], role_family="Data", country="UK", city="London", remote_policy="remote", skillradar_score=90, status="closed")
    _alert(
        db_session,
        user,
        {"skills": ["python", "aws"], "role_family": "data", "country": "uk", "city": "london", "remote_policy": "Remote", "min_skillradar_score": 50},
    )
    assert evaluate_alerts(db_session) == 1
    assert [n.job_id for n in _notifications(db_session, user)] == [match.id]
    assert closed.id != match.id


def test_min_match_score_with_and_without_resume(db_session, make_user):
    with_resume, without_resume = make_user("job_seeker"), make_user("job_seeker")
    good = make_job(db_session, title="Good", skills=[("Python", True, True)])
    bad = make_job(db_session, title="Bad", skills=[("Rust", True, True)], role_family="Other", seniority="Principal", remote_policy="onsite")
    make_resume(db_session, with_resume, skills=["Python"])
    _alert(db_session, with_resume, {"min_match_score": 0.8})
    _alert(db_session, without_resume, {"min_match_score": 0.1})
    assert evaluate_alerts(db_session) == 1
    assert [n.job_id for n in _notifications(db_session, with_resume)] == [good.id]
    assert _notifications(db_session, without_resume) == []
    assert bad.id != good.id


def test_inactive_alert_skipped_and_user_scoping(db_session, make_user):
    a, b = make_user("job_seeker"), make_user("job_seeker")
    job = make_job(db_session, title="Python")
    _alert(db_session, a, {"keyword": "python"}, is_active=False)
    _alert(db_session, b, {"keyword": "python"})
    assert evaluate_alerts(db_session, user_id=a.id) == 0
    assert evaluate_alerts(db_session, user_id=b.id) == 1
    assert _notifications(db_session, a) == []
    assert [n.job_id for n in _notifications(db_session, b)] == [job.id]


def test_max_50_notifications_per_alert_run(db_session, make_user):
    user = make_user("job_seeker")
    for i in range(55):
        db_session.add(make_job(db_session, title=f"Python {i}"))
    _alert(db_session, user, {"keyword": "python"})
    assert evaluate_alerts(db_session) == 50
    # The capped remainder notifies on the next run instead of being dropped.
    assert evaluate_alerts(db_session) == 5
    assert evaluate_alerts(db_session) == 0
    assert len(_notifications(db_session, user)) == 55
def test_evaluate_retries_once_after_concurrent_insert(db_session, make_user, monkeypatch: pytest.MonkeyPatch):
    from sqlalchemy.exc import IntegrityError
    from app.services import job_alerts
    user = make_user("job_seeker")
    make_job(db_session, title="Python One")
    _alert(db_session, user, {"keyword": "python"})
    real = job_alerts._evaluate_alerts
    calls = {"n": 0}
    def flaky(*args, **kwargs):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 1:
            raise IntegrityError("insert", {}, Exception("duplicate"))
        return real(*args, **kwargs)
    monkeypatch.setattr(job_alerts, "_evaluate_alerts", flaky)
    assert evaluate_alerts(db_session) == 1
    assert calls["n"] == 2


def test_run_endpoint_scopes_to_caller(raw_client, make_user, auth_headers, db_session):
    a, b = make_user("job_seeker"), make_user("job_seeker")
    make_job(db_session, title="Python Dev")
    _alert(db_session, a, {"keyword": "python"})
    _alert(db_session, b, {"keyword": "python"})
    response = raw_client.post("/job-alerts/run", headers=auth_headers(a))
    assert response.status_code == 200
    assert response.json() == {"created": 1}
    assert len(_notifications(db_session, a)) == 1
    assert _notifications(db_session, b) == []
    assert raw_client.post("/job-alerts/run", headers=auth_headers(a)).json() == {"created": 0}


def test_celery_task_creates_notifications(db_session, make_user, monkeypatch: pytest.MonkeyPatch):
    from app.workers import tasks

    user = make_user("job_seeker")
    make_job(db_session, title="Python Dev")
    _alert(db_session, user, {"keyword": "python"})
    monkeypatch.setattr(tasks, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)  # the task closes its session; keep the test session usable
    assert tasks.run_job_alerts() == 1
    assert len(_notifications(db_session, user)) == 1
    assert tasks.run_job_alerts() == 0


def test_celery_beat_schedule_registered():
    from app.workers.celery_app import celery_app

    entry = celery_app.conf.beat_schedule["run-job-alerts"]
    assert entry["task"] == "skillradar.run_job_alerts"
    celery_app.loader.import_default_modules()
    assert "skillradar.run_job_alerts" in celery_app.tasks
