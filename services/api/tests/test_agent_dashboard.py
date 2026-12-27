from __future__ import annotations

from datetime import UTC, datetime

import pytest
from agent_helpers import live_job, seeker

from app.models import AgentActivity, AgentShortlistItem, ApplicationEvent, JobApplication

ROUTES = ["/agent/dashboard", "/agent/activity", "/agent/stats/outcomes"]


@pytest.mark.parametrize("path", ROUTES)
def test_auth_and_role_gates(raw_client, make_user, auth_headers, path):
    assert raw_client.get(path).status_code == 401
    for role in ("recruiter", "admin"):
        assert raw_client.get(path, headers=auth_headers(make_user(role))).status_code == 403


def track(db, user, job, statuses):  # type: ignore[no-untyped-def]
    """Application whose events walk through `statuses` (the first is the creation status)."""
    application = JobApplication(user_id=user.id, job_id=job.id, status=statuses[-1])
    previous = None
    for state in statuses:
        application.events.append(ApplicationEvent(from_status=previous, to_status=state))
        previous = state
    if "applied" in statuses:
        application.applied_at = datetime.now(UTC)
    db.add(application)
    db.commit()
    return application


def test_dashboard_for_a_new_user_is_empty(raw_client, make_user, auth_headers):
    body = raw_client.get("/agent/dashboard", headers=auth_headers(make_user("job_seeker"))).json()
    assert body["enabled"] is False and body["paused"] is False and body["last_shortlist_on"] is None
    assert body["shortlisted_today"] == 0 and body["manual_runs_left"] == 3
    assert body["queue"] == {"pending": 0, "approved": 0, "dismissed": 0, "applied": 0, "expired": 0}
    assert body["pipeline"] == {"saved": 0, "applied": 0, "interviewing": 0, "offer": 0, "rejected": 0}


def test_dashboard_counts_queue_pipeline_and_runs(raw_client, db_session, make_user, auth_headers):
    user = seeker(db_session, make_user)
    headers = auth_headers(user)
    for i in range(3):
        live_job(db_session, title=f"Backend {i}", company=f"Co {i}", base=datetime.now(UTC))
    assert raw_client.post("/agent/shortlist/run", headers=headers).json()["created"] == 3
    queue = raw_client.get("/agent/queue", headers=headers).json()
    raw_client.post(f"/agent/items/{queue[0]['id']}/approve", headers=headers)
    raw_client.post(f"/agent/items/{queue[1]['id']}/dismiss", json={"reason": "other"}, headers=headers)
    body = raw_client.get("/agent/dashboard", headers=headers).json()
    assert body["queue"] == {"pending": 1, "approved": 1, "dismissed": 1, "applied": 0, "expired": 0}
    assert body["pipeline"]["saved"] == 1 and body["pipeline"]["applied"] == 0
    assert body["shortlisted_today"] == 3 and body["manual_runs_left"] == 2 and body["enabled"] is True


def test_dashboard_is_per_user(raw_client, db_session, make_user, auth_headers):
    user = seeker(db_session, make_user)
    live_job(db_session, base=datetime.now(UTC))
    raw_client.post("/agent/shortlist/run", headers=auth_headers(user))
    other = raw_client.get("/agent/dashboard", headers=auth_headers(make_user("job_seeker"))).json()
    assert other["queue"]["pending"] == 0 and other["shortlisted_today"] == 0


def test_activity_is_newest_first_limited_and_per_user(raw_client, db_session, make_user, auth_headers):
    user, other = make_user("job_seeker"), make_user("job_seeker")
    for i in range(5):
        db_session.add(AgentActivity(user_id=user.id, kind=f"k{i}", detail={"job_id": i}))
    db_session.add(AgentActivity(user_id=other.id, kind="theirs", detail={}))
    db_session.commit()
    rows = raw_client.get("/agent/activity?limit=3", headers=auth_headers(user)).json()
    assert [r["kind"] for r in rows] == ["k4", "k3", "k2"]
    assert raw_client.get("/agent/activity?limit=0", headers=auth_headers(user)).status_code == 422
    assert raw_client.get("/agent/activity?limit=201", headers=auth_headers(user)).status_code == 422
    assert all(r["kind"] != "theirs" for r in raw_client.get("/agent/activity", headers=auth_headers(user)).json())


def test_outcome_rates_are_hand_computed_and_small_samples_are_hidden(raw_client, db_session, make_user, auth_headers):
    user = make_user("job_seeker")
    backend = [live_job(db_session, title=f"B{i}", company=f"C{i}") for i in range(5)]
    data = [live_job(db_session, title=f"D{i}", company=f"E{i}", role_family="Data Engineering", source="lever") for i in range(2)]
    track(db_session, user, backend[0], ["saved", "applied"])  # no response
    track(db_session, user, backend[1], ["saved", "applied", "interviewing"])  # response and interview
    track(db_session, user, backend[2], ["saved", "applied", "interviewing", "offer"])  # response and interview
    track(db_session, user, backend[3], ["saved", "applied", "rejected"])  # response only
    track(db_session, user, backend[4], ["saved", "applied"])
    track(db_session, user, data[0], ["saved", "applied", "interviewing"])
    track(db_session, user, data[1], ["saved"])  # saved only: not counted
    body = raw_client.get("/agent/stats/outcomes", headers=auth_headers(user)).json()
    assert body["min_sample"] == 5
    backend_group = next(g for g in body["by_role_family"] if g["group"] == "Backend Engineering")
    assert backend_group == {"group": "Backend Engineering", "applied": 5, "responded": 3, "interviews": 2, "response_rate": 0.6, "interview_rate": 0.4, "status": "ok"}
    data_group = next(g for g in body["by_role_family"] if g["group"] == "Data Engineering")
    assert data_group["applied"] == 1 and data_group["status"] == "insufficient_data"
    assert data_group["response_rate"] is None and data_group["interview_rate"] is None
    sources = {g["group"]: g for g in body["by_source"]}
    assert sources["greenhouse"]["applied"] == 5 and sources["greenhouse"]["status"] == "ok"
    assert sources["lever"]["status"] == "insufficient_data"
    assert body["by_role_family"][0]["group"] == "Backend Engineering"


def test_outcomes_ignore_other_users(raw_client, db_session, make_user, auth_headers):
    mine, theirs = make_user("job_seeker"), make_user("job_seeker")
    job = live_job(db_session)
    track(db_session, theirs, job, ["saved", "applied"])
    body = raw_client.get("/agent/stats/outcomes", headers=auth_headers(mine)).json()
    assert body["by_role_family"] == [] and body["by_source"] == []


def test_dashboard_and_stats_do_not_write(raw_client, db_session, make_user, auth_headers):
    user = make_user("job_seeker")
    headers = auth_headers(user)
    for path in ROUTES:
        raw_client.get(path, headers=headers)
    assert db_session.query(JobApplication).count() == 0
    assert db_session.query(AgentShortlistItem).count() == 0
    assert db_session.query(AgentActivity).count() == 0
