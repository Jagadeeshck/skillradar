from __future__ import annotations
import httpx
import pytest
from app.core.config import settings
from app.services.web_discovery import provider as prov
@pytest.fixture(autouse=True)
def _searxng_dev(monkeypatch):
    monkeypatch.setattr(settings, "web_search_searxng_dev_enabled", True)
    monkeypatch.setattr(settings, "app_env", "local")
def _resp(status=200, body=None):
    return httpx.Response(status, json=body if body is not None else {}, request=httpx.Request("GET", "https://x.test"))
def test_searxng_request_shape(monkeypatch) -> None:
    seen = {}
    def fake_get(url, params, headers, timeout):
        seen.update(url=url, params=params, headers=headers, timeout=timeout)
        return _resp(body={"results": [{"title": "T", "url": "https://a.dev/c", "content": "S"}, {"nourl": 1}]})
    monkeypatch.setattr(prov.httpx, "get", fake_get)
    monkeypatch.setattr(settings, "web_search_searxng_url", "http://searx.local:8080/")
    hits = prov.SearxngProvider().search("q", 5)
    assert hits == [prov.WebHit("T", "https://a.dev/c", "S")]
    assert seen["url"] == "http://searx.local:8080/search" and seen["params"]["format"] == "json" and seen["timeout"] == 5.0
    assert seen["headers"]["User-Agent"] == "SkillRadar-ingest/1.0"
def test_brave_request_shape_and_key_header(monkeypatch) -> None:
    seen = {}
    def fake_get(url, params, headers, timeout):
        seen.update(url=url, params=params, headers=headers)
        return _resp(body={"web": {"results": [{"title": "T", "url": "https://a.dev/c", "description": "D"}]}})
    monkeypatch.setattr(prov.httpx, "get", fake_get)
    monkeypatch.setattr(settings, "brave_search_api_key", "test-key")
    assert prov.BraveProvider().search("q", 50)[0].snippet == "D"
    assert seen["url"] == "https://api.search.brave.com/res/v1/web/search" and seen["headers"]["X-Subscription-Token"] == "test-key" and seen["params"]["count"] == 20
def test_retry_once_on_5xx_but_not_on_429(monkeypatch) -> None:
    calls = []
    def flaky(url, params, headers, timeout):
        calls.append(1)
        return _resp(503) if len(calls) == 1 else _resp(body={"results": []})
    monkeypatch.setattr(prov.httpx, "get", flaky)
    monkeypatch.setattr(settings, "web_search_searxng_url", "http://s")
    assert prov.SearxngProvider().search("q", 3) == [] and len(calls) == 2
    calls.clear()
    monkeypatch.setattr(prov.httpx, "get", lambda *a, **k: calls.append(1) or _resp(429))
    with pytest.raises(prov.ProviderError):
        prov.SearxngProvider().search("q", 3)
    assert len(calls) == 1
def test_missing_config_raises_and_registry(monkeypatch) -> None:
    monkeypatch.setattr(settings, "brave_search_api_key", "")
    with pytest.raises(prov.ProviderError):
        prov.BraveProvider().search("q", 1)
    for name, expected in (("none", None), ("bogus", None), ("mock", "mock"), ("searxng", "searxng")):
        monkeypatch.setattr(settings, "web_search_provider", name)
        got = prov.get_provider()
        assert (got.name if got else None) == expected
    monkeypatch.setattr(settings, "web_search_provider", "brave")
    assert prov.provider_configured() is False
def test_searxng_requires_dev_flag_and_never_in_production(monkeypatch) -> None:
    monkeypatch.setattr(settings, "web_search_provider", "searxng")
    monkeypatch.setattr(settings, "web_search_searxng_url", "http://s")
    monkeypatch.setattr(settings, "web_search_searxng_dev_enabled", False)
    assert prov.provider_configured() is False
    with pytest.raises(prov.ProviderError):
        prov.SearxngProvider().search("q", 1)
    monkeypatch.setattr(settings, "web_search_searxng_dev_enabled", True)
    monkeypatch.setattr(settings, "app_env", "local")
    assert prov.provider_configured() is True
    monkeypatch.setattr(settings, "app_env", "production")
    assert prov.provider_configured() is False
def test_429_raises_rate_limited_with_retry_after(monkeypatch) -> None:
    monkeypatch.setattr(prov.httpx, "get", lambda *a, **k: httpx.Response(429, headers={"Retry-After": "120"}, request=httpx.Request("GET", "https://x.test")))
    monkeypatch.setattr(settings, "brave_search_api_key", "k")
    with pytest.raises(prov.ProviderRateLimited) as info:
        prov.BraveProvider().search("q", 1)
    assert info.value.retry_after == 120
def test_request_log_has_no_query_or_key(monkeypatch, caplog) -> None:
    monkeypatch.setattr(prov.httpx, "get", lambda *a, **k: _resp(body={"web": {"results": []}}))
    monkeypatch.setattr(settings, "brave_search_api_key", "secret-key-123")
    with caplog.at_level("INFO", logger=prov.logger.name):
        prov.BraveProvider().search("platform engineer jobs london", 3)
    assert "provider=brave status=200" in caplog.text
    assert "platform" not in caplog.text and "secret-key-123" not in caplog.text
def test_env_alias_selects_provider(monkeypatch) -> None:
    monkeypatch.setenv("WEB_DISCOVERY_PROVIDER", "brave")
    assert type(settings)().web_search_provider == "brave"
