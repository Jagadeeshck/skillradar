from __future__ import annotations
import logging
import pytest
from doc_helpers import make_document
from seeker_helpers import make_job, make_resume
from app.models import InterviewAttempt, InterviewPrep, JobApplication
from app.services.interview_scoring import MAX_ATTEMPTS_PER_PREP
PRE = "/interview-preps"
ROUTES = [
    ("post", PRE), ("get", PRE), ("get", f"{PRE}/1"), ("patch", f"{PRE}/1/checklist"), ("post", f"{PRE}/1/practice"),
    ("get", f"{PRE}/1/attempts"), ("delete", f"{PRE}/1"),
]
def _seeker(make_user, db):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_resume(db, user)
    make_document(db, user)
    return user
def _job(db):  # type: ignore[no-untyped-def]
    return make_job(db, title="Platform Engineer", company="Globex Test Ltd", role_family="Platform Engineering", skills=[("Kubernetes", True, True), ("Python", False, True)])
@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_anonymous_401_and_recruiter_403(raw_client, make_user, auth_headers, method, path) -> None:  # type: ignore[no-untyped-def]
    kwargs = {"json": {}} if method in {"post", "patch"} else {}
    assert getattr(raw_client, method)(path, **kwargs).status_code == 401
    assert getattr(raw_client, method)(path, headers=auth_headers(make_user("recruiter")), **kwargs).status_code == 403
def test_job_prep_creates_the_application_and_is_idempotent(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    job = _job(db_session)
    created = raw_client.post(PRE, json={"job_id": job.id}, headers=headers)
    assert created.status_code == 201
    prep = created.json()
    application = db_session.query(JobApplication).filter_by(user_id=user.id, job_id=job.id).one()
    assert application.status == "saved" and prep["application_id"] == application.id and prep["job_id"] == job.id
    content = prep["content"]
    assert content["topics"][0]["skill"] == "Kubernetes" and content["technical"] and len(content["behavioural"]) == 8
    assert content["company_summary"]["name"] == "Globex Test Ltd" and len(content["checklist"]) == 5
    again = raw_client.post(PRE, json={"job_id": job.id}, headers=headers)
    assert again.status_code == 200 and again.json()["id"] == prep["id"]
    assert db_session.query(JobApplication).count() == 1
    detail = raw_client.get(f"{PRE}/{prep['id']}", headers=headers)
    assert detail.status_code == 200 and detail.json()["title"] == prep["title"]
    listing = raw_client.get(PRE, headers=headers).json()
    assert [(p["id"], p["checklist_done"], p["checklist_total"]) for p in listing] == [(prep["id"], 0, 5)]
def test_existing_application_is_reused(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    job = _job(db_session)
    app_id = raw_client.post("/applications", json={"job_id": job.id, "status": "applied"}, headers=headers).json()["id"]
    prep = raw_client.post(PRE, json={"job_id": job.id}, headers=headers).json()
    assert prep["application_id"] == app_id and db_session.query(JobApplication).count() == 1
    assert db_session.get(JobApplication, app_id).status == "applied"
def test_role_prep_has_no_company_and_no_application(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    _job(db_session)
    created = raw_client.post(PRE, json={"target_role": "Platform Engineering"}, headers=headers)
    assert created.status_code == 201
    body = created.json()
    assert body["content"]["company_summary"] is None and body["job_id"] is None and body["application_id"] is None
    assert db_session.query(JobApplication).count() == 0
@pytest.mark.parametrize("payload", [{}, {"job_id": 1, "target_role": "Platform Engineering"}, {"target_role": "Astrology"}])
def test_create_validates_target(raw_client, make_user, auth_headers, db_session, payload) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    assert raw_client.post(PRE, json=payload, headers=auth_headers(user)).status_code == 422
def test_create_unknown_job_and_missing_resume_404(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    assert raw_client.post(PRE, json={"job_id": 999999}, headers=auth_headers(user)).status_code == 404
    bare = make_user("job_seeker")
    assert raw_client.post(PRE, json={"target_role": "Platform Engineering"}, headers=auth_headers(bare)).status_code == 404
def test_checklist_update(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    prep = raw_client.post(PRE, json={"job_id": _job(db_session).id}, headers=headers).json()
    updated = raw_client.patch(f"{PRE}/{prep['id']}/checklist", json={"items": [{"key": "logistics", "done": True}, {"key": "review_job", "done": True}]}, headers=headers)
    assert updated.status_code == 200
    done = {c["key"] for c in updated.json()["content"]["checklist"] if c["done"]}
    assert done == {"logistics", "review_job"}
    assert raw_client.get(PRE, headers=headers).json()[0]["checklist_done"] == 2
    assert raw_client.patch(f"{PRE}/{prep['id']}/checklist", json={"items": [{"key": "nope", "done": True}]}, headers=headers).status_code == 422
    assert raw_client.patch(f"{PRE}/{prep['id']}/checklist", json={"items": []}, headers=headers).status_code == 422
STAR = (
    "When I was at a payments company, our team faced repeated outages during peak sales. My role was to find the cause and I was responsible for the fix. "
    "I traced the failures to a pool limit, I wrote a load test, I changed the settings and I presented the plan. As a result errors fell by 90%. I learned to test first."
)
def test_practice_scores_without_a_model_and_stores_attempts(raw_client, make_user, auth_headers, db_session, caplog) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    prep = raw_client.post(PRE, json={"job_id": _job(db_session).id}, headers=headers).json()
    star_key = prep["content"]["behavioural"][0]["key"]
    tech_key = prep["content"]["technical"][0]["key"]
    with caplog.at_level(logging.INFO):
        star = raw_client.post(f"{PRE}/{prep['id']}/practice", json={"question_key": star_key, "answer": STAR}, headers=headers)
        tech = raw_client.post(f"{PRE}/{prep['id']}/practice", json={"question_key": tech_key, "answer": "It depends."}, headers=headers)
    assert star.status_code == 201 and tech.status_code == 201
    assert star.json()["mode"] == "rules" and star.json()["score"] >= 60 and "Action" in star.json()["feedback"]["covered"]
    assert tech.json()["score"] < star.json()["score"] and tech.json()["feedback"]["missed"] and tech.json()["feedback"]["tips"]
    attempts = raw_client.get(f"{PRE}/{prep['id']}/attempts", headers=headers).json()
    assert [a["id"] for a in attempts] == [tech.json()["id"], star.json()["id"]]
    assert all("payments company" not in str(getattr(r, "ecs", "")) for r in caplog.records)
    assert raw_client.post(f"{PRE}/{prep['id']}/practice", json={"question_key": "go-1", "answer": "x"}, headers=headers).status_code == 404  # not in this prep
    assert raw_client.post(f"{PRE}/{prep['id']}/practice", json={"question_key": star_key, "answer": "   "}, headers=headers).status_code == 422
def test_long_answer_is_truncated_and_attempt_cap(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    prep = raw_client.post(PRE, json={"job_id": _job(db_session).id}, headers=headers).json()
    key = prep["content"]["technical"][0]["key"]
    stored = raw_client.post(f"{PRE}/{prep['id']}/practice", json={"question_key": key, "answer": "a" * 9000}, headers=headers)
    assert stored.status_code == 201 and len(stored.json()["answer"]) == 4000
    assert raw_client.post(f"{PRE}/{prep['id']}/practice", json={"question_key": key, "answer": "a" * 20001}, headers=headers).status_code == 422
    db_session.add_all([InterviewAttempt(prep_id=prep["id"], user_id=user.id, question_key=key, answer="x", score=0, feedback={}) for _ in range(MAX_ATTEMPTS_PER_PREP - 1)])
    db_session.commit()
    assert raw_client.post(f"{PRE}/{prep['id']}/practice", json={"question_key": key, "answer": "more"}, headers=headers).status_code == 409
def test_cross_user_access_is_404(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    owner, other = _seeker(make_user, db_session), _seeker(make_user, db_session)
    owner_headers, headers = auth_headers(owner), auth_headers(other)
    prep = raw_client.post(PRE, json={"job_id": _job(db_session).id}, headers=owner_headers).json()
    pid, key = prep["id"], prep["content"]["technical"][0]["key"]
    assert raw_client.get(f"{PRE}/{pid}", headers=headers).status_code == 404
    assert raw_client.patch(f"{PRE}/{pid}/checklist", json={"items": [{"key": "logistics", "done": True}]}, headers=headers).status_code == 404
    assert raw_client.post(f"{PRE}/{pid}/practice", json={"question_key": key, "answer": "x"}, headers=headers).status_code == 404
    assert raw_client.get(f"{PRE}/{pid}/attempts", headers=headers).status_code == 404
    assert raw_client.delete(f"{PRE}/{pid}", headers=headers).status_code == 404
    assert raw_client.get(PRE, headers=headers).json() == []
    db_session.expire_all()
    assert db_session.get(InterviewPrep, pid) is not None
def test_delete_removes_attempts(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    prep = raw_client.post(PRE, json={"job_id": _job(db_session).id}, headers=headers).json()
    raw_client.post(f"{PRE}/{prep['id']}/practice", json={"question_key": prep["content"]["technical"][0]["key"], "answer": "text"}, headers=headers)
    assert raw_client.delete(f"{PRE}/{prep['id']}", headers=headers).status_code == 204
    assert db_session.query(InterviewAttempt).count() == 0 and db_session.query(InterviewPrep).count() == 0
