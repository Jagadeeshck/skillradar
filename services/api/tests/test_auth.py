from __future__ import annotations

import logging
import time
import uuid

import jwt

from auth_helpers import TEST_JWT_SECRET, mint_token

SUB = "11111111-1111-4111-8111-111111111111"


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_missing_token_is_401(raw_client):
    assert raw_client.get("/me").status_code == 401
    assert raw_client.post("/recommendations/jobs", json={"resume_profile_id": 1}).status_code == 401


def test_expired_token_is_401(raw_client):
    assert raw_client.get("/me", headers=_bearer(mint_token(SUB, expires_in=-60))).status_code == 401


def test_bad_signature_is_401(raw_client):
    token = mint_token(SUB, secret="another-secret-another-secret-0123456789")
    assert raw_client.get("/me", headers=_bearer(token)).status_code == 401


def test_wrong_audience_is_401(raw_client):
    assert raw_client.get("/me", headers=_bearer(mint_token(SUB, audience="other"))).status_code == 401


def test_alg_none_is_401(raw_client):
    now = int(time.time())
    token = jwt.encode({"sub": SUB, "aud": "authenticated", "exp": now + 600}, None, algorithm="none")
    assert raw_client.get("/me", headers=_bearer(token)).status_code == 401


def test_non_uuid_subject_is_401(raw_client):
    assert raw_client.get("/me", headers=_bearer(mint_token("not-a-uuid"))).status_code == 401


def test_unconfigured_auth_rejects_everything(raw_client, monkeypatch):
    from app.core.config import settings

    token = mint_token(SUB)
    monkeypatch.setattr(settings, "supabase_jwt_secret", "")
    assert raw_client.get("/me", headers=_bearer(token)).status_code == 401


def test_issuer_checked_when_configured(raw_client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "supabase_jwt_issuer", "https://issuer.example.test")
    assert raw_client.get("/me", headers=_bearer(mint_token(SUB))).status_code == 401


def test_unregistered_user_gets_404_on_me_and_403_elsewhere(raw_client):
    headers = _bearer(mint_token(SUB))
    assert raw_client.get("/me", headers=headers).status_code == 404
    response = raw_client.post("/recommendations/jobs", json={"resume_profile_id": 1}, headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "registration_required"


def test_register_seeker_then_duplicate_409(raw_client):
    headers = _bearer(mint_token(SUB, "seeker@example.test"))
    created = raw_client.post("/me", json={"role": "job_seeker", "display_name": "Sam"}, headers=headers)
    assert created.status_code == 201
    assert created.json()["role"] == "job_seeker"
    assert created.json()["id"] == SUB
    assert raw_client.get("/me", headers=headers).json()["display_name"] == "Sam"
    assert raw_client.post("/me", json={"role": "job_seeker"}, headers=headers).status_code == 409


def test_invalid_role_is_422(raw_client):
    assert raw_client.post("/me", json={"role": "admin"}, headers=_bearer(mint_token(SUB))).status_code == 422


def test_public_jobs_stay_anonymous(raw_client):
    assert raw_client.get("/jobs").status_code == 200


def test_logs_do_not_contain_token_or_email(raw_client, caplog):
    email = "private.person@example.test"
    token = mint_token(str(uuid.uuid4()), email)
    with caplog.at_level(logging.DEBUG):
        raw_client.post("/me", json={"role": "job_seeker"}, headers=_bearer(token))
        raw_client.get("/me", headers=_bearer(token + "x"))
    text = caplog.text
    assert token not in text and email not in text and TEST_JWT_SECRET not in text
