from __future__ import annotations

import logging

import pytest

ADMIN_ROUTES = [
    ("GET", "/observability/apm/status"),
    ("POST", "/observability/apm/test-transaction"),
    ("POST", "/jobs"),
    ("POST", "/jobs/1/classify"),
    ("POST", "/seed"),
    ("GET", "/sources"),
    ("POST", "/sources"),
    ("GET", "/sources/1"),
    ("POST", "/sources/1/run"),
    ("POST", "/ingestion/runs/global-banks-poc"),
    ("POST", "/ingestion/runs/mock-linkedin"),
    ("POST", "/ingestion/runs/mock-indeed"),
    ("POST", "/ingestion/runs"),
    ("GET", "/ingestion/runs"),
    ("GET", "/ingestion/runs/1"),
    ("POST", "/admin/users/00000000-0000-4000-8000-0000000000aa/role"),
    ("GET", "/admin/company-reviews"),
    ("POST", "/admin/company-reviews/1/hide"),
    ("POST", "/admin/company-reviews/1/unhide"),
    ("GET", "/admin/matching/feedback-export"),
]
PUBLIC_ROUTES = ["/health", "/jobs", "/jobs/count", "/jobs/search", "/companies", "/companies/graph", "/dashboard/stats"]


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_gated_route_requires_authentication(raw_client, method, path):
    assert raw_client.request(method, path).status_code == 401


@pytest.mark.parametrize("role", ["job_seeker", "recruiter"])
@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_gated_route_rejects_non_admin(raw_client, make_user, auth_headers, method, path, role):
    response = raw_client.request(method, path, headers=auth_headers(make_user(role)))
    assert response.status_code == 403
    assert response.json()["detail"] == "insufficient_role"


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_gated_route_passes_role_gate_for_admin(raw_client, make_user, auth_headers, method, path):
    response = raw_client.request(method, path, headers=auth_headers(make_user("admin")))
    # Past the auth/role gate: bodies are empty or ids unknown, so 404/422 (or 2xx/5xx) but never 401/403.
    assert response.status_code not in (401, 403)


@pytest.mark.parametrize("path", PUBLIC_ROUTES)
def test_public_routes_stay_anonymous(raw_client, path):
    assert raw_client.get(path).status_code == 200


def test_public_job_and_company_detail_stay_anonymous(raw_client):
    assert raw_client.get("/jobs/999999").status_code == 404
    assert raw_client.get("/companies/999999").status_code == 404


def test_telemetry_requires_authentication(raw_client):
    body = {"event_name": "page.view", "timestamp": "2026-06-02T00:00:00Z", "session_id": "session-12345", "page": "/jobs"}
    assert raw_client.post("/telemetry/events", json=body).status_code == 401


def test_telemetry_ignores_payload_user_id(raw_client, make_user, auth_headers, caplog):
    from app.services.apm_observability import stable_hash

    user = make_user("job_seeker")
    body = {"event_name": "page.view", "timestamp": "2026-06-02T00:00:00Z", "session_id": "session-12345", "page": "/jobs", "user_id": "spoofed-user-id"}
    with caplog.at_level(logging.INFO):
        response = raw_client.post("/telemetry/events", json=body, headers=auth_headers(user))
    assert response.status_code == 200
    events = [r for r in caplog.records if getattr(r, "ecs", {}).get("event.action") == "frontend.event"]
    assert events
    assert events[-1].ecs["frontend.user_id"] == stable_hash(user.id)
    assert "spoofed-user-id" not in str(events[-1].ecs)
    assert user.id not in str(events[-1].ecs)
SEEKER_ROUTES = [
    ("POST", "/applications/1/documents/cover_letter/generate"),
    ("GET", "/applications/1/documents"),
    ("PATCH", "/application-documents/1"),
    ("DELETE", "/application-documents/1"),
    ("GET", "/application-documents/1/download?format=pdf"),
    ("POST", "/interview-preps"),
    ("GET", "/interview-preps"),
    ("GET", "/interview-preps/1"),
    ("PATCH", "/interview-preps/1/checklist"),
    ("POST", "/interview-preps/1/practice"),
    ("GET", "/interview-preps/1/attempts"),
    ("DELETE", "/interview-preps/1"),
    ("GET", "/graph/skill-network"),
    ("GET", "/agent/preferences"),
    ("PUT", "/agent/preferences"),
    ("PATCH", "/agent/preferences"),
    ("POST", "/agent/shortlist/run"),
    ("GET", "/agent/queue"),
    ("GET", "/agent/items/1"),
    ("PATCH", "/agent/items/1/pack"),
    ("POST", "/agent/items/1/regenerate"),
    ("POST", "/agent/items/1/approve"),
    ("POST", "/agent/items/1/dismiss"),
    ("POST", "/agent/items/1/mark-applied"),
    ("GET", "/agent/dashboard"),
    ("GET", "/agent/activity"),
    ("GET", "/agent/stats/outcomes"),
    ("POST", "/push/devices"),
    ("GET", "/push/devices"),
    ("DELETE", "/push/devices/1"),
    ("GET", "/notification-settings"),
    ("PUT", "/notification-settings"),
    ("POST", "/agent/extension/pairing-codes"),
    ("GET", "/agent/extension/tokens"),
    ("DELETE", "/agent/extension/tokens/1"),
    ("GET", "/companies/recommended"),
    ("GET", "/jobs/fit"),
    ("GET", "/jobs/fit-feedback"),
    ("PUT", "/jobs/1/fit-feedback"),
    ("DELETE", "/jobs/1/fit-feedback"),
    ("GET", "/profile/overview"),
    ("GET", "/career/roles"),
    ("PUT", "/career/roles/search-engineer/preference"),
    ("GET", "/career/graph"),
    ("GET", "/career/jobs/1/brief"),
]
@pytest.mark.parametrize(("method", "path"), SEEKER_ROUTES)
def test_seeker_routes_require_authentication_and_the_job_seeker_role(raw_client, make_user, auth_headers, method, path):
    assert raw_client.request(method, path).status_code == 401
    assert raw_client.request(method, path, headers=auth_headers(make_user("recruiter"))).status_code == 403
    assert raw_client.request(method, path, headers=auth_headers(make_user("admin"))).status_code == 403

REVIEW_WRITE_ROUTES = [
    ("POST", "/companies/1/reviews"),
    ("GET", "/companies/1/reviews/mine"),
    ("DELETE", "/companies/1/reviews/mine"),
]
def test_public_company_review_reads_stay_anonymous(raw_client):
    assert raw_client.get("/companies/999999/profile").status_code == 404
    assert raw_client.get("/companies/999999/reviews").status_code == 404
@pytest.mark.parametrize(("method", "path"), REVIEW_WRITE_ROUTES)
def test_review_write_routes_need_a_seeker_or_admin(raw_client, make_user, auth_headers, method, path):
    assert raw_client.request(method, path).status_code == 401
    assert raw_client.request(method, path, headers=auth_headers(make_user("recruiter"))).status_code == 403
    for role in ("job_seeker", "admin"):
        assert raw_client.request(method, path, headers=auth_headers(make_user(role))).status_code not in (401, 403)
def test_reporting_a_review_needs_sign_in_but_any_role(raw_client, make_user, auth_headers):
    body = {"reason": "spam"}
    assert raw_client.post("/company-reviews/1/report", json=body).status_code == 401
    assert raw_client.post("/company-reviews/1/report", json=body, headers=auth_headers(make_user("recruiter"))).status_code == 404
