"""Pluggable web search providers. Only a search API is called; result pages are never fetched."""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Any, Callable, Protocol
import httpx
from app.core.config import settings
logger = logging.getLogger(__name__)
USER_AGENT = "SkillRadar-ingest/1.0"
TIMEOUT_SECONDS = 5.0
BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"
class ProviderError(Exception):
    """Any provider failure. The message holds a class name or status only, never a query or key."""
@dataclass(frozen=True)
class WebHit:
    title: str
    url: str
    snippet: str = ""
class WebSearchProvider(Protocol):
    name: str
    def search(self, query: str, limit: int) -> list[WebHit]: ...
class MockProvider:
    """Deterministic fixtures for tests and local demos. Makes no network call."""
    name = "mock"
    def __init__(self) -> None:
        self.calls: list[str] = []
    def search(self, query: str, limit: int) -> list[WebHit]:
        self.calls.append(query)
        hits = [
            WebHit("Acme careers: Platform Engineer", "https://boards.greenhouse.io/acme", "Open roles at Acme."),
            WebHit("Globex jobs", "https://jobs.lever.co/globex", "Join Globex."),
            WebHit("Initech careers", "https://initech.test/careers", "Work with us."),
            WebHit("Blocked board", "https://www.linkedin.com/jobs/view/1", "Should be filtered."),
        ]
        return hits[:limit]
def _get(url: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
    """One GET, 5 s timeout, one retry on 5xx, no retry on 429."""
    for attempt in range(2):
        try:
            response = httpx.get(url, params=params, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **headers}, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            raise ProviderError(exc.__class__.__name__) from None
        if response.status_code >= 500 and attempt == 0:
            continue
        if response.status_code >= 400:
            raise ProviderError(f"HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError:
            raise ProviderError("InvalidJson") from None
    raise ProviderError("HTTP 5xx")
class SearxngProvider:
    name = "searxng"
    def search(self, query: str, limit: int) -> list[WebHit]:
        base = settings.web_search_searxng_url.rstrip("/")
        if not base:
            raise ProviderError("NotConfigured")
        payload = _get(f"{base}/search", {"q": query, "format": "json"}, {})
        return _hits(payload.get("results") if isinstance(payload, dict) else None, "content", limit)
class BraveProvider:
    name = "brave"
    def search(self, query: str, limit: int) -> list[WebHit]:
        if not settings.brave_search_api_key:
            raise ProviderError("NotConfigured")
        payload = _get(BRAVE_URL, {"q": query, "count": max(1, min(limit, 20)), "text_decorations": "false"}, {"X-Subscription-Token": settings.brave_search_api_key})
        web = payload.get("web") if isinstance(payload, dict) else None
        return _hits(web.get("results") if isinstance(web, dict) else None, "description", limit)
def _hits(rows: Any, snippet_key: str, limit: int) -> list[WebHit]:
    hits: list[WebHit] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("url"), str):
            continue
        hits.append(WebHit(str(row.get("title") or "")[:200], row["url"][:500], str(row.get(snippet_key) or "")[:400]))
        if len(hits) >= limit:
            break
    return hits
PROVIDERS: dict[str, Callable[[], WebSearchProvider]] = {"mock": MockProvider, "searxng": SearxngProvider, "brave": BraveProvider}
def get_provider() -> WebSearchProvider | None:
    """The configured provider, or None for 'none' and unknown names."""
    factory = PROVIDERS.get((settings.web_search_provider or "none").strip().lower())
    return factory() if factory else None
def provider_configured() -> bool:
    name = (settings.web_search_provider or "none").strip().lower()
    if name == "searxng":
        return bool(settings.web_search_searxng_url)
    if name == "brave":
        return bool(settings.brave_search_api_key)
    return name in PROVIDERS
def cache_seconds() -> int:
    """Brave terms forbid caching results unless the owner has storage rights."""
    if (settings.web_search_provider or "").strip().lower() == "brave" and not settings.web_search_provider_allows_storage:
        return 0
    return max(0, settings.web_search_cache_seconds)
