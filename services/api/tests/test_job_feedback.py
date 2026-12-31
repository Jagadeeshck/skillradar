from __future__ import annotations

import pytest
from seeker_helpers import make_job

from app.models import JobFitFeedback
from app.services import job_feedback


def _put(client, headers, job_id, verdict="bad", reason="wrong_seniority"):
    return client.put(f"/jobs/{job_id}/fit-feedback", json={"verdict": verdict, "reason": reason}, headers=headers)


def test_feedback_requires_authentication_and_the_job_seeker_role(raw_client, make_user, auth_headers):
    for method, path in (("PUT", "/jobs/1/fit-feedback"), ("DELETE", "/jobs/1/fit-feedback"), ("GET", "/jobs/fit-feedback")):
        assert raw_client.request(method, path, json={"verdict": "bad"} if method == "PUT" else None).status_code == 401
        for role in ("recruiter", "admin"):
            assert raw_client.request(method, path, json={"verdict": "bad"} if method == "PUT" else None, headers=auth_headers(make_user(role))).status_code == 403


def test_put_upserts_and_get_lists_only_my_votes(raw_client, make_user, auth_headers, db_session):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    job = make_job(db_session, title="Senior Backend Engineer")
    headers = auth_headers(owner)
    assert _put(raw_client, headers, job.id).json() == {"job_id": job.id, "verdict": "bad", "reason": "wrong_seniority"}
    assert _put(raw_client, headers, job.id, "bad", "wrong_domain").json()["reason"] == "wrong_domain"
    assert db_session.query(JobFitFeedback).count() == 1
    assert _put(raw_client, headers, job.id, "good", "wrong_skills").json() == {"job_id": job.id, "verdict": "good", "reason": None}
    assert raw_client.get("/jobs/fit-feedback", headers=headers).json()["items"] == [{"job_id": job.id, "verdict": "good", "reason": None}]
    assert raw_client.get("/jobs/fit-feedback", headers=auth_headers(other)).json() == {"items": []}


def test_snapshot_holds_job_attributes_only(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    job = make_job(db_session, title="Senior Backend Engineer")
    _put(raw_client, auth_headers(user), job.id)
    row = db_session.query(JobFitFeedback).one()
    assert row.job_role_family and row.job_seniority == "senior"


def test_unknown_job_is_404_and_bad_input_is_422(raw_client, make_user, auth_headers, db_session):
    headers = auth_headers(make_user("job_seeker"))
    assert _put(raw_client, headers, 999999).status_code == 404
    job = make_job(db_session)
    assert _put(raw_client, headers, job.id, "meh").status_code == 422
    assert _put(raw_client, headers, job.id, "bad", "mean").status_code == 422


def test_undo_deletes_my_vote_and_cross_user_delete_is_404(raw_client, make_user, auth_headers, db_session):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    job = make_job(db_session)
    _put(raw_client, auth_headers(owner), job.id)
    assert raw_client.delete(f"/jobs/{job.id}/fit-feedback", headers=auth_headers(other)).status_code == 404
    assert db_session.query(JobFitFeedback).count() == 1
    assert raw_client.delete(f"/jobs/{job.id}/fit-feedback", headers=auth_headers(owner)).status_code == 204
    assert raw_client.get("/jobs/fit-feedback", headers=auth_headers(owner)).json() == {"items": []}
    assert raw_client.delete(f"/jobs/{job.id}/fit-feedback", headers=auth_headers(owner)).status_code == 404


def test_fit_feedback_path_does_not_shadow_job_detail(raw_client, make_user, auth_headers, db_session):
    job = make_job(db_session)
    assert raw_client.get(f"/jobs/{job.id}").status_code == 200


def _vote_many(db, users, job, verdict, reason):
    for user in users:
        job_feedback.upsert_feedback(db, user.id, job, verdict, reason)


def test_export_is_admin_only(raw_client, make_user, auth_headers):
    assert raw_client.get("/admin/matching/feedback-export").status_code == 401
    for role in ("job_seeker", "recruiter"):
        assert raw_client.get("/admin/matching/feedback-export", headers=auth_headers(make_user(role))).status_code == 403
    assert raw_client.get("/admin/matching/feedback-export", headers=auth_headers(make_user("admin"))).json() == {"k_anonymity": 3, "suppressed_cells": 0, "items": []}


def test_export_suppresses_cells_under_three_users_and_leaks_nothing(raw_client, make_user, auth_headers, db_session):
    users = [make_user("job_seeker", email=f"person{i}@example.com") for i in range(3)]
    senior = make_job(db_session, title="Senior Backend Engineer", description="Secret job text 123")
    junior = make_job(db_session, title="Junior Backend Engineer")
    _vote_many(db_session, users, senior, "bad", "wrong_seniority")
    _vote_many(db_session, users[:2], junior, "bad", "wrong_domain")
    _vote_many(db_session, users[:1], junior, "good", None)
    response = raw_client.get("/admin/matching/feedback-export", headers=auth_headers(make_user("admin")))
    body = response.json()
    assert body["suppressed_cells"] == 2
    assert len(body["items"]) == 1 and body["items"][0]["votes"] == 3 and body["items"][0]["reason"] == "wrong_seniority"
    assert body["items"][0]["seniority"] == "senior" and body["items"][0]["verdict"] == "bad"
    text = response.text
    assert "Secret job text" not in text and "example.com" not in text and all(u.id not in text for u in users)


def test_one_user_voting_many_times_is_not_enough_for_a_cell(db_session, make_user):
    user = make_user("job_seeker")
    for _ in range(4):
        job_feedback.upsert_feedback(db_session, user.id, make_job(db_session, title="Senior Backend Engineer"), "bad", "other")
    assert job_feedback.feedback_aggregate(db_session)["items"] == []


@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_export_script_prints_the_same_aggregate(db_session, make_user, monkeypatch, capsys, fmt):
    from app.scripts import export_matching_feedback
    users = [make_user("job_seeker") for _ in range(3)]
    ids = [u.id for u in users]
    _vote_many(db_session, users, make_job(db_session, title="Senior Backend Engineer"), "bad", "wrong_skills")
    monkeypatch.setattr(export_matching_feedback, "SessionLocal", lambda: db_session)
    assert export_matching_feedback.main(["--format", fmt]) == 0
    out = capsys.readouterr().out
    assert "wrong_skills" in out and all(i not in out for i in ids)
    if fmt == "csv":
        assert out.splitlines()[0] == "verdict,reason,role_family,seniority,votes"
