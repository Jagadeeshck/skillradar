from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from app.core import rate_limit
from app.core.config import settings
from insights_helpers import FakeRedis

URL = "/insights/overview"
@pytest.fixture(autouse=True)
def _frozen_window(monkeypatch):  # type: ignore[no-untyped-def]
    """Pin the clock mid-window so a run that straddles a minute boundary cannot reset the counter."""
    monkeypatch.setattr(rate_limit, "time", SimpleNamespace(time=lambda: 1_700_000_030.0))


def _hammer(client, count, headers=None):  # type: ignore[no-untyped-def]
    return [client.get(URL, headers=headers or {}) for _ in range(count)]


def test_121st_request_is_429_with_retry_after(raw_client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    fake = FakeRedis()
    monkeypatch.setattr("app.core.rate_limit.get_redis_client", lambda: fake)
    monkeypatch.setattr("app.services.insights_cache.get_redis_client", lambda: fake)
    responses = _hammer(raw_client, 120)
    assert all(r.status_code == 200 for r in responses)
    blocked = raw_client.get(URL)
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["retry-after"]) <= 60


def test_in_process_fallback_when_redis_down(raw_client) -> None:  # type: ignore[no-untyped-def]
    assert all(r.status_code == 200 for r in _hammer(raw_client, 120))
    assert raw_client.get(URL).status_code == 429


def test_limit_is_per_client_ip(raw_client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(settings, "public_rate_limit_per_minute", 2)
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    for _ in range(2):
        assert raw_client.get(URL, headers={"X-Forwarded-For": "203.0.113.1"}).status_code == 200
    assert raw_client.get(URL, headers={"X-Forwarded-For": "203.0.113.1"}).status_code == 429
    assert raw_client.get(URL, headers={"X-Forwarded-For": "203.0.113.2"}).status_code == 200


def test_forwarded_for_ignored_unless_trusted(raw_client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(settings, "public_rate_limit_per_minute", 2)
    for index in range(2):
        assert raw_client.get(URL, headers={"X-Forwarded-For": f"203.0.113.{index}"}).status_code == 200
    assert raw_client.get(URL, headers={"X-Forwarded-For": "203.0.113.99"}).status_code == 429


def test_client_ip_uses_last_forwarded_entry_when_trusted(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from starlette.requests import Request

    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"6.6.6.6, 203.0.113.7")], "client": ("10.0.0.1", 1234)}
    monkeypatch.setattr(settings, "trust_proxy_headers", False)
    assert rate_limit.client_ip(Request(scope)) == "10.0.0.1"
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    assert rate_limit.client_ip(Request(scope)) == "203.0.113.7"


def test_no_raw_ip_in_logs_or_redis_keys(raw_client, monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    fake = FakeRedis()
    monkeypatch.setattr("app.core.rate_limit.get_redis_client", lambda: fake)
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    monkeypatch.setattr(settings, "public_rate_limit_per_minute", 1)
    with caplog.at_level(logging.DEBUG):
        raw_client.get(URL, headers={"X-Forwarded-For": "203.0.113.55"})
        assert raw_client.get(URL, headers={"X-Forwarded-For": "203.0.113.55"}).status_code == 429
        monkeypatch.setattr("app.core.rate_limit.get_redis_client", lambda: (_ for _ in ()).throw(ConnectionError("down")))
        raw_client.get(URL, headers={"X-Forwarded-For": "203.0.113.56"})
    assert "203.0.113" not in caplog.text
    assert not any("203.0.113" in key for key in fake.store)
    assert any(key.startswith("skillradar:ratelimit:") for key in fake.store)
