from __future__ import annotations

from seeker_helpers import make_job


def _create(client, headers, job_id, **extra):  # type: ignore[no-untyped-def]
    return client.post("/applications", json={"job_id": job_id, **extra}, headers=headers)


def test_create_is_idempotent(raw_client, make_user, auth_headers, db_session):
    user, job = make_user("job_seeker"), make_job(db_session)
    headers = auth_headers(user)
    first = _create(raw_client, headers, job.id)
    assert first.status_code == 201
    assert first.json()["status"] == "saved"
    assert first.json()["job"]["company_name"] == "Acme"
    second = _create(raw_client, headers, job.id)
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert len(raw_client.get("/applications", headers=headers).json()) == 1


def test_status_transitions_set_timestamps_and_events(raw_client, make_user, auth_headers, db_session):
    user, job = make_user("job_seeker"), make_job(db_session)
    headers = auth_headers(user)
    app_id = _create(raw_client, headers, job.id).json()["id"]
    saved = raw_client.get(f"/applications/{app_id}", headers=headers).json()
    assert saved["applied_at"] is None
    applied = raw_client.patch(f"/applications/{app_id}", json={"status": "applied"}, headers=headers).json()
    assert applied["applied_at"] is not None
    assert applied["status_updated_at"] >= saved["status_updated_at"]
    first_applied_at = applied["applied_at"]
    raw_client.patch(f"/applications/{app_id}", json={"status": "interviewing"}, headers=headers)
    back = raw_client.patch(f"/applications/{app_id}", json={"status": "applied"}, headers=headers).json()
    assert back["applied_at"] == first_applied_at
    assert [(e["from_status"], e["to_status"]) for e in back["events"]] == [
        (None, "saved"),
        ("saved", "applied"),
        ("applied", "interviewing"),
        ("interviewing", "applied"),
    ]


def test_notes_and_same_status_patch(raw_client, make_user, auth_headers, db_session):
    user, job = make_user("job_seeker"), make_job(db_session)
    headers = auth_headers(user)
    app_id = _create(raw_client, headers, job.id, notes="first").json()["id"]
    body = raw_client.patch(f"/applications/{app_id}", json={"notes": "second", "status": "saved"}, headers=headers).json()
    assert body["notes"] == "second"
    assert len(body["events"]) == 1
    assert raw_client.patch(f"/applications/{app_id}", json={"notes": None}, headers=headers).json()["notes"] is None
    assert raw_client.patch(f"/applications/{app_id}", json={"notes": "x" * 4001}, headers=headers).status_code == 422


def test_create_with_applied_status_and_list_filter(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    job_a, job_b = make_job(db_session, title="A"), make_job(db_session, title="B")
    headers = auth_headers(user)
    applied = _create(raw_client, headers, job_a.id, status="applied").json()
    assert applied["applied_at"] is not None
    _create(raw_client, headers, job_b.id)
    assert [a["job_id"] for a in raw_client.get("/applications?status=applied", headers=headers).json()] == [job_a.id]
    assert [a["job_id"] for a in raw_client.get("/applications?status=saved", headers=headers).json()] == [job_b.id]
    assert raw_client.get("/applications?status=bogus", headers=headers).status_code == 422


def test_delete_removes_application_and_events(raw_client, make_user, auth_headers, db_session):
    user, job = make_user("job_seeker"), make_job(db_session)
    headers = auth_headers(user)
    app_id = _create(raw_client, headers, job.id).json()["id"]
    assert raw_client.delete(f"/applications/{app_id}", headers=headers).status_code == 204
    assert raw_client.get(f"/applications/{app_id}", headers=headers).status_code == 404


def test_cross_user_access_is_404(raw_client, make_user, auth_headers, db_session):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    job = make_job(db_session)
    app_id = _create(raw_client, auth_headers(owner), job.id).json()["id"]
    headers = auth_headers(other)
    assert raw_client.get(f"/applications/{app_id}", headers=headers).status_code == 404
    assert raw_client.patch(f"/applications/{app_id}", json={"status": "applied"}, headers=headers).status_code == 404
    assert raw_client.delete(f"/applications/{app_id}", headers=headers).status_code == 404
    assert raw_client.get("/applications", headers=headers).json() == []
    assert raw_client.get(f"/applications/{app_id}", headers=auth_headers(owner)).json()["status"] == "saved"


def test_validation_and_roles(raw_client, make_user, auth_headers, db_session):
    user, recruiter = make_user("job_seeker"), make_user("recruiter")
    job = make_job(db_session)
    assert _create(raw_client, auth_headers(user), 999999).status_code == 404
    assert _create(raw_client, auth_headers(user), job.id, status="bogus").status_code == 422
    assert _create(raw_client, auth_headers(recruiter), job.id).status_code == 403
    assert raw_client.get("/applications", headers=auth_headers(recruiter)).status_code == 403
    assert raw_client.get("/applications").status_code == 401
