from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest
from agent_helpers import application_count, live_job, seeker

from app.models import AgentActivity, ApplicationDocument, Company, JobApplication

ITEM_ROUTES = [
    ("GET", "/agent/items/{id}", None),
    ("PATCH", "/agent/items/{id}/pack", {"cover_letter": {"body": "x"}}),
    ("POST", "/agent/items/{id}/regenerate", {}),
    ("POST", "/agent/items/{id}/approve", None),
    ("POST", "/agent/items/{id}/dismiss", {"reason": "other"}),
    ("POST", "/agent/items/{id}/mark-applied", None),
]


@pytest.fixture
def world(raw_client, db_session, make_user, auth_headers):  # type: ignore[no-untyped-def]
    user = seeker(db_session, make_user)
    job = live_job(db_session, base=datetime.now(UTC))
    headers = auth_headers(user)
    run = raw_client.post("/agent/shortlist/run", headers=headers)
    assert run.status_code == 200 and run.json()["created"] == 1
    item = raw_client.get("/agent/queue", headers=headers).json()[0]
    return {"client": raw_client, "db": db_session, "user": user, "job": job, "headers": headers, "item": item, "make_user": make_user, "auth": auth_headers}


def call(w, method, path, body=None, headers=None):  # type: ignore[no-untyped-def]
    return w["client"].request(method, path.format(id=w["item"]["id"]), json=body, headers=headers or w["headers"])


def test_run_builds_a_pending_item_with_a_pack_and_no_application(world):
    item = world["item"]
    assert item["status"] == "pending" and item["application_id"] is None
    assert item["ats"] == {"ats": "greenhouse", "route": "extension"}
    assert item["job"]["id"] == world["job"].id and item["job"]["is_open"] is True
    assert item["pack"]["cover_letter"]["body"] and item["pack"]["interview_link"] == f"/interview?job_id={world['job'].id}"
    assert len(item["pack"]["screening_answers"]) == 13 and item["pack"]["resume_document_id"] is not None
    assert application_count(world["db"], world["user"]) == 0


def test_reads_never_create_applications(world):
    for path in ("/agent/queue", "/agent/queue?status=pending", f"/agent/items/{world['item']['id']}", "/agent/dashboard", "/agent/activity", "/agent/stats/outcomes"):
        assert world["client"].get(path, headers=world["headers"]).status_code == 200
    assert application_count(world["db"], world["user"]) == 0
    assert world["db"].query(JobApplication).count() == 0


@pytest.mark.parametrize(("method", "path", "body"), ITEM_ROUTES)
def test_item_routes_require_auth_and_the_seeker_role(world, method, path, body):
    anonymous = world["client"].request(method, path.format(id=1), json=body)
    assert anonymous.status_code == 401
    for role in ("recruiter", "admin"):
        headers = world["auth"](world["make_user"](role))
        assert world["client"].request(method, path.format(id=1), json=body, headers=headers).status_code == 403


@pytest.mark.parametrize(("method", "path", "body"), ITEM_ROUTES)
def test_another_users_item_is_a_404(world, method, path, body):
    other = seeker(world["db"], world["make_user"])
    response = call(world, method, path, body, headers=world["auth"](other))
    assert response.status_code == 404
    assert world["db"].query(JobApplication).count() == 0


def test_queue_lists_only_the_callers_items(world):
    other = seeker(world["db"], world["make_user"])
    assert world["client"].get("/agent/queue", headers=world["auth"](other)).json() == []


def test_queue_status_filter(world):
    assert len(world["client"].get("/agent/queue?status=pending", headers=world["headers"]).json()) == 1
    assert world["client"].get("/agent/queue?status=approved", headers=world["headers"]).json() == []
    assert world["client"].get("/agent/queue?status=bogus", headers=world["headers"]).status_code == 422


def test_approve_creates_a_saved_application_and_copies_the_documents(world):
    response = call(world, "POST", "/agent/items/{id}/approve")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "approved" and body["application_id"] is not None and body["ats"]["route"] == "extension"
    application = world["db"].get(JobApplication, body["application_id"])
    assert application.status == "saved" and application.applied_at is None and application.job_id == world["job"].id
    docs = {d.kind: d for d in world["db"].query(ApplicationDocument).filter(ApplicationDocument.application_id == application.id)}
    assert set(docs) == {"cover_letter", "recruiter_email"}
    assert docs["cover_letter"].body == body["pack"]["cover_letter"]["body"]
    again = call(world, "POST", "/agent/items/{id}/approve")
    assert again.status_code == 200 and again.json()["application_id"] == application.id
    assert application_count(world["db"], world["user"]) == 1


def test_approve_reuses_an_existing_application(world):
    existing = world["client"].post("/applications", json={"job_id": world["job"].id}, headers=world["headers"]).json()
    body = call(world, "POST", "/agent/items/{id}/approve").json()
    assert body["application_id"] == existing["id"] and application_count(world["db"], world["user"]) == 1


def test_mark_applied_before_approve_is_a_conflict(world):
    assert call(world, "POST", "/agent/items/{id}/mark-applied").status_code == 409
    assert application_count(world["db"], world["user"]) == 0


def test_mark_applied_after_approve_sets_applied_once(world):
    call(world, "POST", "/agent/items/{id}/approve")
    response = call(world, "POST", "/agent/items/{id}/mark-applied")
    assert response.status_code == 200 and response.json()["status"] == "applied"
    application = world["db"].get(JobApplication, response.json()["application_id"])
    world["db"].refresh(application)
    assert application.status == "applied" and application.applied_at is not None
    assert [e.to_status for e in application.events] == ["saved", "applied"]
    assert call(world, "POST", "/agent/items/{id}/mark-applied").status_code == 409


def test_dismiss_then_approve_is_a_conflict_and_the_job_never_returns(world):
    response = call(world, "POST", "/agent/items/{id}/dismiss", {"reason": "salary_too_low", "note": " too low "})
    assert response.status_code == 200
    assert response.json()["status"] == "dismissed" and response.json()["dismiss_reason"] == "salary_too_low" and response.json()["dismiss_note"] == "too low"
    assert call(world, "POST", "/agent/items/{id}/approve").status_code == 409
    assert call(world, "POST", "/agent/items/{id}/dismiss", {"reason": "other"}).status_code == 409
    assert call(world, "PATCH", "/agent/items/{id}/pack", {"cover_letter": {"body": "x"}}).status_code == 409
    assert application_count(world["db"], world["user"]) == 0
    assert world["client"].get("/agent/queue", headers=world["headers"]).json() == []


def test_dismiss_after_approve_is_a_conflict(world):
    call(world, "POST", "/agent/items/{id}/approve")
    assert call(world, "POST", "/agent/items/{id}/dismiss", {"reason": "other"}).status_code == 409


@pytest.mark.parametrize("body", [{"reason": "bogus"}, {"reason": "other", "note": "x" * 301}, {}])
def test_dismiss_validation(world, body):
    assert call(world, "POST", "/agent/items/{id}/dismiss", body).status_code == 422


def test_edits_are_flagged_not_blocked(world):
    world["db"].add(Company(name="Initech"))
    world["db"].commit()
    body = {"cover_letter": {"body": "Dear Hiring Team,\n\nInitech built the pipeline I maintained.\n\nYours faithfully,\nAlex Example"}, "screening_answers": [{"key": "notice_period", "answer": " 1 month "}]}
    response = call(world, "PATCH", "/agent/items/{id}/pack", body)
    assert response.status_code == 200
    data = response.json()
    assert "Initech" in data["pack"]["cover_letter"]["body"] and data["pack"]["cover_letter"]["mode"] == "edited"
    assert any(f["part"] == "cover_letter" and f["kind"] == "employer" for f in data["flags"])
    answer = next(a for a in data["pack"]["screening_answers"] if a["key"] == "notice_period")
    assert answer["answer"] == "1 month" and answer["edited"] is True and answer["needs_input"] is False
    assert "screening:notice_period" not in data["pack"]["needs_input"]
    assert data["pack"]["edited_at"] is not None


def test_edit_rejects_unknown_or_never_answer_questions(world):
    for key in ("diversity", "made_up"):
        assert call(world, "PATCH", "/agent/items/{id}/pack", {"screening_answers": [{"key": key, "answer": "x"}]}).status_code == 422


def test_regenerate_keeps_edited_answers_and_stays_in_rules_mode_without_opt_in(world, monkeypatch: pytest.MonkeyPatch):
    call(world, "PATCH", "/agent/items/{id}/pack", {"screening_answers": [{"key": "notice_period", "answer": "2 weeks"}]})

    def boom():  # type: ignore[no-untyped-def]
        raise AssertionError("provider requested without opt-in")

    monkeypatch.setattr("app.services.agent_pack.get_llm_provider", boom)
    response = call(world, "POST", "/agent/items/{id}/regenerate", {"use_ai": True})
    assert response.status_code == 200
    pack = response.json()["pack"]
    assert pack["mode"] == "rules" and pack["edited_at"] is None
    assert next(a for a in pack["screening_answers"] if a["key"] == "notice_period")["answer"] == "2 weeks"


def test_manual_runs_are_limited_per_day(world, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.api.agent.settings.agent_max_manual_runs_per_day", 2)
    assert world["client"].post("/agent/shortlist/run", headers=world["headers"]).status_code == 200
    third = world["client"].post("/agent/shortlist/run", headers=world["headers"])
    assert third.status_code == 429
    assert world["client"].get("/agent/dashboard", headers=world["headers"]).json()["manual_runs_left"] == 0


def test_manual_run_is_refused_while_paused(world):
    world["client"].patch("/agent/preferences", json={"paused": True}, headers=world["headers"])
    assert world["client"].post("/agent/shortlist/run", headers=world["headers"]).status_code == 409


def test_shortlist_run_requires_auth_and_role(raw_client, make_user, auth_headers):
    assert raw_client.post("/agent/shortlist/run").status_code == 401
    for role in ("recruiter", "admin"):
        assert raw_client.post("/agent/shortlist/run", headers=auth_headers(make_user(role))).status_code == 403


def test_decisions_log_hashed_ids_only(world, caplog):
    caplog.set_level(logging.DEBUG)
    call(world, "PATCH", "/agent/items/{id}/pack", {"screening_answers": [{"key": "notice_period", "answer": "Immediate start"}]})
    call(world, "POST", "/agent/items/{id}/approve")
    other = seeker(world["db"], world["make_user"])
    live_job(world["db"], title="Second Backend", company="Beta", base=datetime.now(UTC))
    world["client"].post("/agent/shortlist/run", headers=world["auth"](other))
    dismissed = world["client"].get("/agent/queue", headers=world["auth"](other)).json()[0]["id"]
    world["client"].post(f"/agent/items/{dismissed}/dismiss", json={"reason": "other", "note": "Immediate start private note"}, headers=world["auth"](other))
    text = "\n".join(f"{r.getMessage()} {getattr(r, 'ecs', '')}" for r in caplog.records if r.name.startswith("skillradar"))
    assert "agent_item.approved" in text and "agent_item.dismissed" in text
    for forbidden in ("Alex Example", "Acme Synthetic", "Immediate start", "private note", "FastAPI services", world["user"].id):
        assert forbidden not in text, forbidden


def test_activity_detail_holds_job_id_title_and_company_only(world):
    call(world, "POST", "/agent/items/{id}/approve")
    rows = world["db"].query(AgentActivity).filter(AgentActivity.user_id == world["user"].id, AgentActivity.item_id.is_not(None)).all()
    assert rows
    for row in rows:
        assert set(row.detail) <= {"job_id", "title", "company", "reason", "error"}
