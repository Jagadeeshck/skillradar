from __future__ import annotations

import json
import logging

from fastapi.testclient import TestClient

from app.main import app
from app.services.observability import emit_resume_analysed


def test_health_works_when_apm_disabled() -> None:
    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "skillradar-api"}


def test_x_request_id_header_is_returned() -> None:
    client = TestClient(app)
    response = client.get("/health", headers={"x-request-id": "test-request-id"})

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "test-request-id"


def test_telemetry_events_accepts_safe_event(client) -> None:  # type: ignore[no-untyped-def]
    response = client.post(
        "/telemetry/events",
        json={
            "event_name": "page.view",
            "timestamp": "2026-06-02T00:00:00Z",
            "session_id": "anonymous-session-1",
            "page": "/jobs",
            "attributes": {"skills_count": 4},
        },
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_telemetry_events_rejects_invalid_event_name(client) -> None:  # type: ignore[no-untyped-def]
    response = client.post(
        "/telemetry/events",
        json={
            "event_name": "resume.text.dump",
            "timestamp": "2026-06-02T00:00:00Z",
            "session_id": "anonymous-session-1",
            "attributes": {},
        },
    )

    assert response.status_code == 422


def test_business_events_do_not_log_raw_resume_text(caplog) -> None:  # type: ignore[no-untyped-def]
    raw_resume = "Jane Candidate secret resume text with private details"
    caplog.set_level(logging.INFO, logger="skillradar.business")

    emit_resume_analysed(
        skills_count=2,
        resume_file_type="txt",
        resume_seniority="Senior",
        target_roles=["Platform Engineering"],
        resume_text=raw_resume,
        extracted_text=raw_resume,
    )

    rendered = "\n".join(record.getMessage() + json.dumps(getattr(record, "ecs", {}), default=str) for record in caplog.records)
    assert raw_resume not in rendered
    assert "skillradar.skills_count" in rendered


def test_apm_status_returns_safe_config(admin_client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    class _Response:
        status_code = 200

    monkeypatch.setattr("app.api.routes.httpx.get", lambda url, timeout: _Response())

    response = admin_client.get("/observability/apm/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["apm_service_name"] == "skillradar-api"
    assert "secret" not in payload
    assert "token" not in payload
    assert "api_key" not in payload
    assert payload["can_reach_apm_server"] is True


def test_rum_env_vars_are_documented_and_rum_requires_explicit_opt_in() -> None:
    from pathlib import Path

    env_example = Path("../../.env.example").resolve().read_text()

    # .env.example opts into RUM for the local DataObs demo; the web code keeps RUM off unless the value is exactly "true".
    assert "NEXT_PUBLIC_ELASTIC_RUM_ENABLED=" in env_example
    assert "NEXT_PUBLIC_ELASTIC_RUM_SERVICE_NAME=skillradar-web" in env_example
    assert "NEXT_PUBLIC_ELASTIC_RUM_SERVER_URL=http://localhost:8200" in env_example
    assert "ELASTIC_APM_SERVER_URL=http://dataobs-poc-elastic-agent:8200" in env_example

    rum_source = Path("../../apps/web/lib/rum.ts").resolve().read_text()
    assert 'process.env.NEXT_PUBLIC_ELASTIC_RUM_ENABLED === "true"' in rum_source


def test_apm_labels_do_not_send_raw_resume_text(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import app.services.apm_observability as apm_observability

    captured = {}

    class _Apm:
        @staticmethod
        def label(**labels):  # type: ignore[no-untyped-def]
            captured.update(labels)

    monkeypatch.setattr(apm_observability, "_elasticapm", lambda: _Apm)
    raw_resume = "raw private resume text"

    apm_observability.set_safe_labels({"resume_text": raw_resume, "skillradar.skills_count": 3})

    assert raw_resume not in str(captured)
    assert "resume_text" not in captured
    assert captured["skillradar.skills_count"] == 3


def test_apm_test_transaction_returns_safe_status(admin_client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("app.api.routes.redis_ping", lambda: True)
    monkeypatch.setattr("app.api.routes.redis_set_demo_key", lambda key, value, ttl_seconds=60: None)
    monkeypatch.setattr("app.api.routes.redis_get_demo_key", lambda key: "skillradar-apm-demo")

    response = admin_client.post("/observability/apm/test-transaction")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["postgres"] == "ok"
    assert payload["redis"] == "ok"
    assert payload["elasticsearch"] == "ok"
    assert isinstance(payload["jobs_count"], int)


def test_apm_test_transaction_degrades_when_redis_unavailable(admin_client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def _raise_redis_error() -> bool:
        raise RuntimeError("redis unavailable")

    monkeypatch.setattr("app.api.routes.redis_ping", _raise_redis_error)

    response = admin_client.post("/observability/apm/test-transaction")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["postgres"] == "ok"
    assert payload["redis"] == "error"
