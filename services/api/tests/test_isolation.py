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
