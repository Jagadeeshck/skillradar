from __future__ import annotations
import logging
from career_helpers import ES_ENGINEER_TEXT, ES_TITLES, make_text_resume
from doc_helpers import make_document
from seeker_helpers import make_job
from app.models import ApplicationDocument, InterviewPrep, JobApplication
from app.services import job_role_index
def es_job(db, company="Acme", **fields):  # type: ignore[no-untyped-def]
    return make_job(db, title="Search Engineer", company=company, city="London", country_code="GB", work_mode="hybrid", skills=[("Elasticsearch", True, True), ("Kibana", False, False), ("Kafka", False, False)], **fields)
def test_brief_has_fit_why_missing_company_and_roles(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES, skills=("Elasticsearch", "Kibana"))
    job = es_job(db_session)
    job_role_index.clear()
    body = raw_client.get(f"/career/jobs/{job.id}/brief", headers=auth_headers(user)).json()
    assert body["needs_resume"] is False and isinstance(body["fit"], int) and 0 <= body["fit"] <= 100
    assert "Elasticsearch" in body["why"] and "Kafka" in body["missing"] and body["revise"] == body["missing"][:3]
    assert body["job"]["id"] == job.id and body["job"]["location"] == "London, GB, hybrid"
    assert body["company"]["name"] == "Acme" and body["company"]["href"].startswith("/companies/") and body["company"]["open_jobs"] == 1
    assert body["company"]["reviews"]["thin"] is True and body["company"]["note"]
    assert any(r["id"] == "search-engineer" and isinstance(r["score"], int) for r in body["roles"])
    assert all(v is None for v in body["artefacts"].values())
def test_brief_without_resume_has_no_fit(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    job = es_job(db_session)
    body = raw_client.get(f"/career/jobs/{job.id}/brief", headers=auth_headers(user)).json()
    assert body["needs_resume"] is True and body["fit"] is None and body["why"] == [] and body["missing"] == []
def test_missing_job_is_404(raw_client, make_user, auth_headers):
    assert raw_client.get("/career/jobs/999999/brief", headers=auth_headers(make_user("job_seeker"))).status_code == 404
    assert raw_client.get("/career/jobs/0/brief", headers=auth_headers(make_user("job_seeker"))).status_code in (404, 422)
def test_fit_matches_the_career_graph(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES, skills=("Elasticsearch", "Kibana"))
    job = es_job(db_session)
    for _ in range(2):
        es_job(db_session)
    job_role_index.clear()
    headers = auth_headers(user)
    london = next(r for r in raw_client.get("/career/graph?role=search-engineer", headers=headers).json()["rows"] if r["label"] == "London")
    company = next(r for r in raw_client.get(f"/career/graph?role=search-engineer&location={london['id']}", headers=headers).json()["rows"] if r["label"] == "Acme")
    rows = raw_client.get(f"/career/graph?role=search-engineer&location={london['id']}&company_id={company['id']}", headers=headers).json()["rows"]
    graph_fit = next(r["fit"] for r in rows if r["id"] == str(job.id))
    assert raw_client.get(f"/career/jobs/{job.id}/brief", headers=headers).json()["fit"] == graph_fit
def test_brief_returns_only_the_callers_artefacts(raw_client, make_user, auth_headers, db_session):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    for user in (owner, other):
        make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES, skills=("Elasticsearch",))
    job = es_job(db_session)
    app_row = JobApplication(user_id=owner.id, job_id=job.id, status="saved")
    db_session.add(app_row)
    db_session.flush()
    db_session.add_all([
        InterviewPrep(user_id=owner.id, job_id=job.id, title="Prep", content={}),
        ApplicationDocument(application_id=app_row.id, user_id=owner.id, kind="cover_letter", subject="s", body="b"),
    ])
    make_document(db_session, owner)
    make_document(db_session, owner, kind="tailored", target_job_id=job.id)
    db_session.commit()
    mine = raw_client.get(f"/career/jobs/{job.id}/brief", headers=auth_headers(owner)).json()["artefacts"]
    theirs = raw_client.get(f"/career/jobs/{job.id}/brief", headers=auth_headers(other)).json()["artefacts"]
    assert mine["application_id"] == app_row.id and mine["application_status"] == "saved" and mine["interview_prep_id"] and mine["cover_letter_id"]
    assert mine["base_resume_document_id"] and mine["tailored_resume_document_id"]
    assert all(v is None for v in theirs.values())
def test_brief_logs_no_resume_text_or_titles(raw_client, make_user, auth_headers, db_session, caplog):
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES, skills=("Elasticsearch",))
    job = es_job(db_session)
    with caplog.at_level(logging.INFO):
        raw_client.get(f"/career/jobs/{job.id}/brief", headers=auth_headers(user))
    logged = " ".join(f"{r.getMessage()} {getattr(r, 'ecs', '')}" for r in caplog.records)
    assert "career job brief built" in logged and "Northwind" not in logged and "Elasticsearch Engineer" not in logged
