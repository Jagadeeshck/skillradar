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


def test_telemetry_events_accepts_safe_event() -> None:
    client = TestClient(app)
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


def test_telemetry_events_rejects_invalid_event_name() -> None:
    client = TestClient(app)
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
