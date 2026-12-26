from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, payload: Any, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.headers: dict[str, str] = {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import httpx

            raise httpx.HTTPStatusError("error", request=Mock(), response=Mock())

    def json(self) -> Any:
        return self._payload


def patch_http(monkeypatch: pytest.MonkeyPatch, router) -> list[dict[str, Any]]:  # type: ignore[no-untyped-def]
    """Replace httpx.get in the ingestion http helper. router(url, params) returns a payload or FakeResponse."""
    calls: list[dict[str, Any]] = []

    def fake_get(url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: float | None = None) -> FakeResponse:
        calls.append({"url": url, "params": params})
        result = router(url, params or {})
        return result if isinstance(result, FakeResponse) else FakeResponse(result)

    monkeypatch.setattr("app.services.ingestion.http.httpx.get", fake_get)
    monkeypatch.setattr("app.services.ingestion.http.settings.ingestion_request_delay_seconds", 0.0)
    monkeypatch.setattr("app.services.ingestion.http._sleep", lambda seconds: None)
    return calls
