from __future__ import annotations
from datetime import datetime, timedelta, timezone
import pytest
from search_helpers import FakeES, make_indexer
from seeker_helpers import make_job, make_resume
from app.models import CompanyBoard, IngestionBatch
@pytest.fixture
def es(monkeypatch):
    fake = FakeES()
    monkeypatch.setattr("app.api.job_search.JobSearchIndexer", lambda: make_indexer(fake, None))
    monkeypatch.setattr("app.api.job_search.get_search_embedder", lambda: None)
    return fake
def _closed(db, **fields):  # type: ignore[no-untyped-def]
    return make_job(db, title="Gone Role", status="closed", closed_at=datetime.now(timezone.utc), closed_reason="removed", **fields)
def test_freshness_is_public_and_reports_provider_state(raw_client, db_session) -> None:
    now = datetime.now(timezone.utc)
    make_job(db_session)
    _closed(db_session)
    db_session.add_all([
        CompanyBoard(provider="greenhouse", board_id="a", company_name="A", enabled=True, last_status="completed", last_complete_at=now - timedelta(hours=2)),
        CompanyBoard(provider="lever", board_id="b", company_name="B", enabled=True, last_status="completed", last_complete_at=now - timedelta(hours=60)),
        CompanyBoard(provider="ashby", board_id="c", company_name="C", enabled=True, last_status="failed"),
        IngestionBatch(trigger="scheduled", started_at=now, completed_at=now - timedelta(hours=2), status="completed"),
    ])
    db_session.commit()
    body = raw_client.get("/jobs/freshness").json()
    assert body["open_jobs"] == 1 and body["last_successful_ingestion_at"] is not None
    assert {p["provider"]: p["state"] for p in body["providers"]} == {"greenhouse": "fresh", "lever": "stale", "ashby": "failing"}
def test_freshness_does_not_shadow_job_detail(raw_client) -> None:
    assert raw_client.get("/jobs/999999").status_code == 404
def test_admin_health_is_admin_only(raw_client, make_user, auth_headers) -> None:
    assert raw_client.get("/admin/ingestion/health").status_code == 401
    assert raw_client.get("/admin/ingestion/health", headers=auth_headers(make_user("job_seeker"))).status_code == 403
def test_admin_health_content(raw_client, make_user, auth_headers, db_session, monkeypatch) -> None:
    monkeypatch.setattr("app.services.ingestion.health._es_open_count", lambda: None)
    now = datetime.now(timezone.utc)
    make_job(db_session)
    _closed(db_session)
    db_session.add_all([
        CompanyBoard(provider="greenhouse", board_id="a", company_name="A", enabled=False, last_status="failed", consecutive_failures=5),
        IngestionBatch(trigger="catchup", started_at=now, completed_at=now, status="partial", boards_total=2, boards_ok=1, boards_failed=1),
    ])
    db_session.commit()
    body = raw_client.get("/admin/ingestion/health", headers=auth_headers(make_user("admin"))).json()
    assert body["batches"][0]["trigger"] == "catchup" and body["batches"][0]["boards_failed"] == 1
    assert body["boards"][0]["company_name"] == "A" and body["boards"][0]["consecutive_failures"] == 5 and body["boards"][0]["enabled"] is False
    assert body["jobs"] == {"open": 1, "closed": 1, "closed_24h": 1, "closed_7d": 1}
    assert body["index"] == {"elasticsearch_open": None, "postgres_open": 1}
    assert body["catchup"]["needed"] is False and body["catchup"]["schedule_enabled"] is True
def test_jobs_list_hides_closed_and_include_closed_is_admin_only(raw_client, make_user, auth_headers, db_session) -> None:
    open_job, closed = make_job(db_session, title="Live Role"), _closed(db_session)
    assert [j["id"] for j in raw_client.get("/jobs").json()] == [open_job.id]
    assert raw_client.get("/jobs", params={"include_closed": "true"}).status_code == 401
    assert raw_client.get("/jobs", params={"include_closed": "true"}, headers=auth_headers(make_user("job_seeker"))).status_code == 403
    rows = raw_client.get("/jobs", params={"include_closed": "true"}, headers=auth_headers(make_user("admin"))).json()
    assert {j["id"] for j in rows} == {open_job.id, closed.id}
    assert next(j for j in rows if j["id"] == closed.id)["closed_reason"] == "removed"
def test_job_detail_still_returns_closed_job_with_closure_fields(raw_client, db_session) -> None:
    closed = _closed(db_session)
    body = raw_client.get(f"/jobs/{closed.id}").json()
    assert body["status"] == "closed" and body["closed_at"] is not None and body["closed_reason"] == "removed"
def test_owner_application_shows_closed_job(raw_client, make_user, auth_headers, db_session) -> None:
    user = make_user("job_seeker")
    headers = auth_headers(user)
    closed = _closed(db_session)
    app_id = raw_client.post("/applications", json={"job_id": closed.id}, headers=headers).json()["id"]
    listed = raw_client.get("/applications", headers=headers).json()
    assert listed[0]["job"]["status"] == "closed" and listed[0]["job"]["closed_at"] is not None and listed[0]["job"]["closed_reason"] == "removed"
    assert raw_client.get(f"/applications/{app_id}", headers=headers).json()["job"]["status"] == "closed"
def test_fit_and_search_exclude_closed_jobs(raw_client, make_user, auth_headers, db_session, es) -> None:
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python",))
    live = make_job(db_session, title="Live Backend", skills=[("Python", True, True)])
    closed = _closed(db_session, skills=[("Python", True, True)])
    headers = auth_headers(user)
    ids = [i["job"]["id"] for i in raw_client.get("/jobs/fit", headers=headers).json()["items"]]
    assert live.id in ids and closed.id not in ids
    es.bm25_ids = [closed.id, live.id]
    found = [i["job"]["id"] for i in raw_client.get("/jobs/search", params={"q": "role"}).json()["items"]]
    assert found == [live.id]
def test_recommendations_exclude_closed_jobs(raw_client, make_user, auth_headers, db_session) -> None:
    user = make_user("job_seeker")
    profile = make_resume(db_session, user, skills=("Python",))
    live = make_job(db_session, title="Live Backend", skills=[("Python", True, True)])
    closed = _closed(db_session, skills=[("Python", True, True)])
    body = raw_client.post("/recommendations/jobs", json={"resume_profile_id": profile.id, "limit": 10}, headers=auth_headers(user)).json()
    ids = [r["job"]["id"] for r in body["recommendations"]]
    assert closed.id not in ids and live.id in ids
