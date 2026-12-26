from __future__ import annotations

import uuid

from auth_helpers import mint_token


def _role_url(user_id: str) -> str:
    return f"/admin/users/{user_id}/role"


def test_admin_promotes_user_to_recruiter(raw_client, make_user, auth_headers):
    admin = make_user("admin")
    target = make_user("job_seeker")
    assert raw_client.get("/people-search/capabilities", headers=auth_headers(target)).status_code == 403
    response = raw_client.post(_role_url(target.id), json={"role": "recruiter"}, headers=auth_headers(admin))
    assert response.status_code == 200
    assert response.json()["role"] == "recruiter"
    assert raw_client.get("/people-search/capabilities", headers=auth_headers(target)).status_code == 200


def test_admin_can_grant_admin(raw_client, make_user, auth_headers):
    admin = make_user("admin")
    target = make_user("recruiter")
    response = raw_client.post(_role_url(target.id), json={"role": "admin"}, headers=auth_headers(admin))
    assert response.status_code == 200 and response.json()["role"] == "admin"


def test_non_admin_cannot_change_roles(raw_client, make_user, auth_headers):
    target = make_user("job_seeker")
    for role in ("job_seeker", "recruiter"):
        caller = make_user(role)
        response = raw_client.post(_role_url(target.id), json={"role": "admin"}, headers=auth_headers(caller))
        assert response.status_code == 403
    assert raw_client.post(_role_url(target.id), json={"role": "admin"}).status_code == 401


def test_admin_cannot_change_own_role(raw_client, make_user, auth_headers):
    admin = make_user("admin")
    response = raw_client.post(_role_url(admin.id), json={"role": "job_seeker"}, headers=auth_headers(admin))
    assert response.status_code == 400


def test_unknown_user_is_404(raw_client, make_user, auth_headers):
    admin = make_user("admin")
    response = raw_client.post(_role_url(str(uuid.uuid4())), json={"role": "recruiter"}, headers=auth_headers(admin))
    assert response.status_code == 404


def test_invalid_role_is_422(raw_client, make_user, auth_headers):
    admin = make_user("admin")
    target = make_user("job_seeker")
    response = raw_client.post(_role_url(target.id), json={"role": "superuser"}, headers=auth_headers(admin))
    assert response.status_code == 422


def test_signup_cannot_request_admin(raw_client):
    headers = {"Authorization": f"Bearer {mint_token('44444444-4444-4444-8444-444444444444')}"}
    assert raw_client.post("/me", json={"role": "admin"}, headers=headers).status_code == 422


def test_recruiter_signup_follows_flag(raw_client, monkeypatch):
    from app.core.config import settings

    assert settings.allow_recruiter_self_signup is False
    headers = {"Authorization": f"Bearer {mint_token('55555555-5555-4555-8555-555555555555')}"}
    monkeypatch.setattr(settings, "allow_recruiter_self_signup", False)
    assert raw_client.post("/me", json={"role": "recruiter"}, headers=headers).status_code == 403
    monkeypatch.setattr(settings, "allow_recruiter_self_signup", True)
    response = raw_client.post("/me", json={"role": "recruiter"}, headers=headers)
    assert response.status_code == 201 and response.json()["role"] == "recruiter"


def test_grant_role_cli_function_updates_row(db_session, make_user):
    from app.models import User
    from app.scripts.grant_role import grant_role

    user = make_user("job_seeker")
    assert grant_role(db_session, user.id, "admin") is True
    db_session.expire_all()
    assert db_session.get(User, user.id).role == "admin"
    assert grant_role(db_session, str(uuid.uuid4()), "admin") is False
