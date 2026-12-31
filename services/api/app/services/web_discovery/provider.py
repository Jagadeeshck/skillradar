"""Pluggable web discovery providers: own (default, free, our database), brave (optional key), searxng (dev only), mock (tests).
Only a search API is called; result pages are never fetched."""
from __future__ import annotations
import logging
import time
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
class ProviderRateLimited(ProviderError):
    """HTTP 429 from the provider. `retry_after` is the provider's Retry-After in seconds, if sent."""
    def __init__(self, retry_after: int | None = None) -> None:
        super().__init__("HTTP 429")
        self.retry_after = retry_after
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
BOARD_PAGES = {
    "greenhouse": "https://job-boards.greenhouse.io/{board_id}",
    "lever": "https://jobs.lever.co/{board_id}",
    "ashby": "https://jobs.ashbyhq.com/{board_id}",
    "smartrecruiters": "https://careers.smartrecruiters.com/{board_id}",
    "workable": "https://apply.workable.com/{board_id}/",
}
class OwnProvider:
    """SkillRadar's own free discovery: boards found by `app.scripts.discover_boards` and validated against their public API.
    Answers from our database only, so a search sends nothing to any third party and costs nothing."""
    name = "own"
    uses_db = True
    def __init__(self) -> None:
        self.db: Any = None
        self.calls: list[str] = []
    def search(self, query: str, limit: int) -> list[WebHit]:
        from app.models import CompanyBoard
        if self.db is None:
            raise ProviderError("NoSession")
        self.calls.append(query)
        words = set(query.lower().split())
        rows = (
            self.db.query(CompanyBoard)
            .filter(CompanyBoard.origin == "discovered", CompanyBoard.review_status != "rejected", CompanyBoard.last_status == "public")
            .order_by(CompanyBoard.last_job_count.desc().nullslast(), CompanyBoard.id)
            .limit(200)
            .all()
        )
        rows.sort(key=lambda row: -len(words & set(row.company_name.lower().split())))
        hits: list[WebHit] = []
        for row in rows:
            page = BOARD_PAGES.get(row.provider)
            if page is None:
                continue
            count = row.last_job_count or 0
            hits.append(WebHit(f"{row.company_name} careers", page.format(board_id=row.board_id), f"{count} open roles on the company's public {row.provider} board when last checked. Found by SkillRadar discovery."))
            if len(hits) >= limit:
                break
        return hits
def _retry_after(response: httpx.Response) -> int | None:
    try:
        return max(1, min(int(response.headers.get("Retry-After", "")), 3600))
    except ValueError:
        return None
def _get(provider: str, url: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
    """One GET, 5 s timeout, one retry on 5xx, none on 429. Logs provider, status and latency only, never the query, key or results."""
    for attempt in range(2):
        started = time.monotonic()
        try:
            response = httpx.get(url, params=params, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **headers}, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            logger.info("web search request provider=%s error=%s ms=%d", provider, exc.__class__.__name__, (time.monotonic() - started) * 1000)
            raise ProviderError(exc.__class__.__name__) from None
        logger.info("web search request provider=%s status=%d ms=%d", provider, response.status_code, (time.monotonic() - started) * 1000)
        if response.status_code == 429:
            raise ProviderRateLimited(_retry_after(response))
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
        if not base or not searxng_allowed():
            raise ProviderError("NotConfigured")
        payload = _get(self.name, f"{base}/search", {"q": query, "format": "json"}, {})
        return _hits(payload.get("results") if isinstance(payload, dict) else None, "content", limit)
class BraveProvider:
    name = "brave"
    def search(self, query: str, limit: int) -> list[WebHit]:
        if not settings.brave_search_api_key:
            raise ProviderError("NotConfigured")
        payload = _get(self.name, BRAVE_URL, {"q": query, "count": max(1, min(limit, 20)), "text_decorations": "false"}, {"X-Subscription-Token": settings.brave_search_api_key})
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
PROVIDERS: dict[str, Callable[[], WebSearchProvider]] = {"own": OwnProvider, "mock": MockProvider, "searxng": SearxngProvider, "brave": BraveProvider}
def provider_name() -> str:
    return (settings.web_search_provider or "none").strip().lower()
def is_metered(name: str) -> bool:
    """Providers that call a third-party search service. The global daily budget applies to these only."""
    return name not in {"own", "none"}
def get_provider() -> WebSearchProvider | None:
    """The configured provider, or None for 'none' and unknown names."""
    factory = PROVIDERS.get(provider_name())
    return factory() if factory else None
def searxng_allowed() -> bool:
    """SearXNG is development only: it needs an explicit flag and is never allowed in production."""
    return settings.web_search_searxng_dev_enabled and settings.app_env.strip().lower() not in {"production", "prod"}
def provider_configured() -> bool:
    name = (settings.web_search_provider or "none").strip().lower()
    if name == "searxng":
        return bool(settings.web_search_searxng_url) and searxng_allowed()
    if name == "brave":
        return bool(settings.brave_search_api_key)
    return name in PROVIDERS
def cache_seconds() -> int:
    """Brave terms forbid caching results unless the owner has storage rights."""
    if (settings.web_search_provider or "").strip().lower() == "brave" and not settings.web_search_provider_allows_storage:
        return 0
    return max(0, settings.web_search_cache_seconds)
