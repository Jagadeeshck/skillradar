from __future__ import annotations

from seeker_helpers import make_job, make_resume


def test_match_happy_path_with_breakdown_and_plan(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    job = make_job(db_session, skills=[("Python", True, True), ("AWS", False, True), ("Docker", False, False)])
    profile = make_resume(db_session, user, skills=["python"])
    response = raw_client.get(f"/jobs/{job.id}/match?resume_profile_id={profile.id}", headers=auth_headers(user))
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "rules"
    assert body["job_id"] == job.id and body["resume_profile_id"] == profile.id
    assert 0 <= body["score"] <= 1
    statuses = {s["name"]: s["status"] for s in body["skills"]}
    assert statuses == {"Python": "matched", "AWS": "missing", "Docker": "missing"}
    assert body["matched_count"] == 1 and body["missing_count"] == 2
    assert set(body["components"]) == {"skills", "role", "seniority", "location"}
    assert [(p["skill"], p["priority"]) for p in body["action_plan"]] == [("AWS", "medium"), ("Docker", "low")]


def test_match_defaults_to_newest_resume(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    job = make_job(db_session, skills=[("Python", True, True)])
    make_resume(db_session, user, skills=[])
    newest = make_resume(db_session, user, skills=["Python"])
    body = raw_client.get(f"/jobs/{job.id}/match", headers=auth_headers(user)).json()
    assert body["resume_profile_id"] == newest.id
    assert body["matched_count"] == 1


def test_match_without_resume_404(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    job = make_job(db_session)
    response = raw_client.get(f"/jobs/{job.id}/match", headers=auth_headers(user))
    assert response.status_code == 404
    assert response.json()["detail"] == "Resume profile not found"


def test_match_other_users_resume_404(raw_client, make_user, auth_headers, db_session):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    job = make_job(db_session)
    profile = make_resume(db_session, owner)
    assert raw_client.get(f"/jobs/{job.id}/match?resume_profile_id={profile.id}", headers=auth_headers(other)).status_code == 404


def test_match_unknown_job_404(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_resume(db_session, user)
    assert raw_client.get("/jobs/999999/match", headers=auth_headers(user)).status_code == 404


def test_match_recruiter_403_and_anonymous_401(raw_client, make_user, auth_headers, db_session):
    recruiter = make_user("recruiter")
    job = make_job(db_session)
    assert raw_client.get(f"/jobs/{job.id}/match", headers=auth_headers(recruiter)).status_code == 403
    assert raw_client.get(f"/jobs/{job.id}/match").status_code == 401
