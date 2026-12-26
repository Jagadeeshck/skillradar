from __future__ import annotations

from unittest.mock import Mock

from app.schemas.people_search import CandidateSearchResponse

QUERY = {"must": []}


def _mock_service(monkeypatch):
    service = Mock()
    service.search.return_value = Mock(spec=CandidateSearchResponse)
    monkeypatch.setattr("app.api.people_search.CandidateSearchService", lambda: service)
    return service


def test_recruiter_signup_gated(raw_client, monkeypatch):
    from app.core.config import settings
    from auth_helpers import mint_token

    headers = {"Authorization": f"Bearer {mint_token('22222222-2222-4222-8222-222222222222')}"}
    monkeypatch.setattr(settings, "allow_recruiter_self_signup", False)
    assert raw_client.post("/me", json={"role": "recruiter"}, headers=headers).status_code == 403
    monkeypatch.setattr(settings, "allow_recruiter_self_signup", True)
    response = raw_client.post("/me", json={"role": "recruiter"}, headers=headers)
    assert response.status_code == 201 and response.json()["role"] == "recruiter"


def test_seeker_forbidden_on_people_search(raw_client, make_user, auth_headers, monkeypatch):
    _mock_service(monkeypatch)
    seeker = make_user("job_seeker")
    assert raw_client.post("/people-search/query", json=QUERY, headers=auth_headers(seeker)).status_code == 403
    assert raw_client.get("/people-search/capabilities", headers=auth_headers(seeker)).status_code == 403


def test_anonymous_people_search_is_401(raw_client):
    assert raw_client.get("/people-search/capabilities").status_code == 401


def test_recruiter_allowed_on_people_search(raw_client, make_user, auth_headers, monkeypatch):
    service = _mock_service(monkeypatch)
    service.search.side_effect = RuntimeError("search unavailable")
    recruiter = make_user("recruiter")
    headers = auth_headers(recruiter)
    assert raw_client.get("/people-search/capabilities", headers=headers).status_code == 200
    # Past the role gate: the mocked service error surfaces as 503, not 403.
    assert raw_client.post("/people-search/query", json=QUERY, headers=headers).status_code == 503


def test_concurrent_registration_integrity_error_is_409(raw_client, monkeypatch):
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session

    from auth_helpers import mint_token

    def boom(self):
        raise IntegrityError("insert", {}, Exception("duplicate"))

    monkeypatch.setattr(Session, "commit", boom)
    headers = {"Authorization": f"Bearer {mint_token('33333333-3333-4333-8333-333333333333')}"}
    assert raw_client.post("/me", json={"role": "job_seeker"}, headers=headers).status_code == 409
