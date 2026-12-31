from __future__ import annotations

from app.models import ResumeProfile


def _upload(client, headers):
    return client.post(
        "/resume/analyse",
        files={"file": ("resume.txt", b"Senior Python engineer with AWS and Kubernetes experience.", "text/plain")},
        headers=headers,
    )


def test_owner_user_id_set_from_token(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    response = _upload(raw_client, auth_headers(user))
    assert response.status_code == 200
    profile = db_session.get(ResumeProfile, response.json()["profile"]["id"])
    assert profile.owner_user_id == user.id


def test_resume_upload_requires_auth(raw_client):
    assert _upload(raw_client, {}).status_code == 401


def test_user_cannot_use_another_users_resume(raw_client, make_user, auth_headers):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    profile_id = _upload(raw_client, auth_headers(owner)).json()["profile"]["id"]
    body = {"resume_profile_id": profile_id}
    assert raw_client.post("/recommendations/jobs", json=body, headers=auth_headers(other)).status_code == 404
    assert raw_client.post("/recommendations/jobs", json=body, headers=auth_headers(owner)).status_code == 200


def test_unowned_legacy_profile_is_inaccessible(raw_client, make_user, auth_headers, db_session):
    legacy = ResumeProfile(original_filename="legacy.txt", extracted_text="x", target_roles=[], extracted_skills=[])
    db_session.add(legacy)
    db_session.commit()
    user = make_user("job_seeker")
    response = raw_client.post("/recommendations/jobs", json={"resume_profile_id": legacy.id}, headers=auth_headers(user))
    assert response.status_code == 404
def test_user_cannot_reach_another_users_letters_or_interview_prep(raw_client, make_user, auth_headers, db_session):
    from doc_helpers import make_document
    from seeker_helpers import make_job, make_resume
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    for user in (owner, other):
        make_resume(db_session, user)
        make_document(db_session, user)
    job = make_job(db_session)
    owner_headers, headers = auth_headers(owner), auth_headers(other)
    app_id = raw_client.post("/applications", json={"job_id": job.id}, headers=owner_headers).json()["id"]
    doc_id = raw_client.post(f"/applications/{app_id}/documents/cover_letter/generate", headers=owner_headers).json()["id"]
    prep_id = raw_client.post("/interview-preps", json={"job_id": job.id}, headers=owner_headers).json()["id"]
    assert raw_client.get(f"/applications/{app_id}/documents", headers=headers).status_code == 404
    assert raw_client.get(f"/application-documents/{doc_id}/download?format=pdf", headers=headers).status_code == 404
    assert raw_client.get(f"/interview-preps/{prep_id}", headers=headers).status_code == 404
    assert raw_client.get(f"/interview-preps/{prep_id}/attempts", headers=headers).status_code == 404


def test_user_cannot_reach_another_users_agent_items(raw_client, make_user, auth_headers, db_session):
    from datetime import UTC, datetime

    from agent_helpers import live_job, seeker

    owner, other = seeker(db_session, make_user), seeker(db_session, make_user)
    live_job(db_session, base=datetime.now(UTC))
    owner_headers, headers = auth_headers(owner), auth_headers(other)
    assert raw_client.post("/agent/shortlist/run", headers=owner_headers).json()["created"] == 1
    item_id = raw_client.get("/agent/queue", headers=owner_headers).json()[0]["id"]
    assert raw_client.get("/agent/queue", headers=headers).json() == []
    assert raw_client.get(f"/agent/items/{item_id}", headers=headers).status_code == 404
    assert raw_client.patch(f"/agent/items/{item_id}/pack", json={"cover_letter": {"body": "x"}}, headers=headers).status_code == 404
    assert raw_client.post(f"/agent/items/{item_id}/regenerate", headers=headers).status_code == 404
    assert raw_client.post(f"/agent/items/{item_id}/approve", headers=headers).status_code == 404
    assert raw_client.post(f"/agent/items/{item_id}/dismiss", json={"reason": "other"}, headers=headers).status_code == 404
    assert raw_client.post(f"/agent/items/{item_id}/mark-applied", headers=headers).status_code == 404
    assert raw_client.get(f"/agent/items/{item_id}", headers=owner_headers).status_code == 200
    assert raw_client.get("/agent/activity", headers=headers).json() == []
    assert raw_client.get("/applications", headers=headers).json() == []


def test_user_cannot_see_or_remove_another_users_push_device(raw_client, make_user, auth_headers):
    owner, other = auth_headers(make_user("job_seeker")), auth_headers(make_user("job_seeker"))
    token = "ExponentPushToken[isolationtoken0001]"
    device_id = raw_client.post("/push/devices", json={"expo_token": token, "platform": "android"}, headers=owner).json()["id"]
    assert raw_client.get("/push/devices", headers=other).json() == []
    assert raw_client.delete(f"/push/devices/{device_id}", headers=other).status_code == 404
    assert token not in raw_client.get("/push/devices", headers=owner).text
    assert raw_client.put("/notification-settings", json={"push_enabled": False}, headers=owner).status_code == 200
    assert raw_client.get("/notification-settings", headers=other).json()["push_enabled"] is True


def test_user_cannot_see_or_revoke_another_users_extension_token(raw_client, make_user, auth_headers):
    owner, other = auth_headers(make_user("job_seeker")), auth_headers(make_user("job_seeker"))
    code = raw_client.post("/agent/extension/pairing-codes", headers=owner).json()["code"]
    token = raw_client.post("/extension/pair", json={"code": code}).json()["token"]
    token_id = raw_client.get("/agent/extension/tokens", headers=owner).json()[0]["id"]
    assert raw_client.get("/agent/extension/tokens", headers=other).json() == []
    assert raw_client.delete(f"/agent/extension/tokens/{token_id}", headers=other).status_code == 404
    assert raw_client.get("/extension/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200

def test_user_cannot_see_or_delete_another_users_company_review(raw_client, make_user, auth_headers, db_session):
    from company_helpers import REVIEW, add_job
    from app.models import Company
    add_job(db_session, "Elastic")
    company_id = db_session.query(Company).one().id
    owner, other = auth_headers(make_user("job_seeker")), auth_headers(make_user("job_seeker"))
    assert raw_client.post(f"/companies/{company_id}/reviews", json=REVIEW, headers=owner).status_code == 201
    assert raw_client.get(f"/companies/{company_id}/reviews/mine", headers=other).json() == []
    assert raw_client.delete(f"/companies/{company_id}/reviews/mine", headers=other).status_code == 404
    assert len(raw_client.get(f"/companies/{company_id}/reviews/mine", headers=owner).json()) == 1
def test_recommended_companies_use_only_the_callers_resume(raw_client, make_user, auth_headers, db_session):
    from company_helpers import add_job
    from seeker_helpers import make_resume
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    make_resume(db_session, owner, skills=("Python",))
    add_job(db_session, "Elastic", skills=["Python"])
    assert raw_client.get("/companies/recommended", headers=auth_headers(owner)).json()["needs_resume"] is False
    assert raw_client.get("/companies/recommended", headers=auth_headers(other)).json() == {"items": [], "needs_resume": True}
def test_job_fit_uses_only_the_callers_resume(raw_client, make_user, auth_headers, db_session):
    from seeker_helpers import make_job, make_resume
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    make_resume(db_session, owner, skills=("Python",))
    make_job(db_session, title="Backend Engineer", skills=[("Python", True, True)])
    assert len(raw_client.get("/jobs/fit", headers=auth_headers(owner)).json()["items"]) == 1
    assert raw_client.get("/jobs/fit", headers=auth_headers(other)).json() == {"mode": "keyword", "reason": "needs_resume", "needs_resume": True, "include_demo": False, "strong_count": 0, "message": None, "reranked": False, "items": []}
def test_profile_overview_uses_only_the_callers_rows(raw_client, make_user, auth_headers, db_session):
    from app.services import profile_overview
    from seeker_helpers import make_resume
    profile_overview.clear_cache()
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    make_resume(db_session, owner, skills=("Python",))
    assert raw_client.get("/profile/overview", headers=auth_headers(owner)).json()["onboarding"] is False
    body = raw_client.get("/profile/overview", headers=auth_headers(other)).json()
    assert body["onboarding"] is True and body["resume"] is None and body["recommended_jobs"] == []
    profile_overview.clear_cache()
def test_career_roles_use_only_the_callers_resume_and_preferences(raw_client, make_user, auth_headers, db_session):
    from career_helpers import ES_ENGINEER_TEXT, ES_TITLES, make_text_resume
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    make_text_resume(db_session, owner, ES_ENGINEER_TEXT, ES_TITLES)
    assert raw_client.put("/career/roles/siem-engineer/preference", json={"state": "hidden"}, headers=auth_headers(owner)).status_code == 200
    mine = raw_client.get("/career/roles", headers=auth_headers(owner)).json()
    theirs = raw_client.get("/career/roles", headers=auth_headers(other)).json()
    assert mine["needs_resume"] is False and [i["id"] for i in mine["hidden"]] == ["siem-engineer"]
    assert theirs["needs_resume"] is True and theirs["items"] == [] and theirs["hidden"] == []
    assert "Northwind" not in str(theirs) and "Elasticsearch Engineer" not in str(theirs)

def test_career_graph_uses_only_the_callers_resume_and_preferences(raw_client, make_user, auth_headers, db_session):
    from career_helpers import ES_ENGINEER_TEXT, ES_TITLES, make_text_resume
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    make_text_resume(db_session, owner, ES_ENGINEER_TEXT, ES_TITLES)
    mine = raw_client.get("/career/graph", headers=auth_headers(owner)).json()
    theirs = raw_client.get("/career/graph", headers=auth_headers(other)).json()
    assert mine["needs_resume"] is False and any(n["kind"] == "role" for n in mine["nodes"])
    assert theirs["needs_resume"] is True and not any(n["kind"] == "role" for n in theirs["nodes"])
    assert "Northwind" not in str(theirs) and "Elasticsearch Engineer" not in str(theirs)
def test_career_job_brief_never_shows_another_users_artefacts(raw_client, make_user, auth_headers, db_session):
    from seeker_helpers import make_job
    from app.models import JobApplication
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    job = make_job(db_session, title="Search Engineer", skills=[("Elasticsearch", True, True)])
    db_session.add(JobApplication(user_id=owner.id, job_id=job.id, status="applied"))
    db_session.commit()
    assert raw_client.get(f"/career/jobs/{job.id}/brief", headers=auth_headers(owner)).json()["artefacts"]["application_status"] == "applied"
    assert raw_client.get(f"/career/jobs/{job.id}/brief", headers=auth_headers(other)).json()["artefacts"]["application_id"] is None
def test_fit_feedback_is_private_and_changes_only_the_owners_fit(raw_client, make_user, auth_headers, db_session):
    from seeker_helpers import make_job, make_resume
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    for user in (owner, other):
        make_resume(db_session, user, skills=("Python",))
    job = make_job(db_session, title="Senior Backend Engineer", skills=[("Python", True, True)])
    assert raw_client.put(f"/jobs/{job.id}/fit-feedback", json={"verdict": "bad", "reason": "other"}, headers=auth_headers(owner)).status_code == 200
    assert raw_client.get("/jobs/fit-feedback", headers=auth_headers(other)).json() == {"items": []}
    assert raw_client.delete(f"/jobs/{job.id}/fit-feedback", headers=auth_headers(other)).status_code == 404
    assert raw_client.get("/jobs/fit", headers=auth_headers(owner)).json()["items"] == []
    assert len(raw_client.get("/jobs/fit", headers=auth_headers(other)).json()["items"]) == 1

