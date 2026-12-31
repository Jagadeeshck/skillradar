"""Classify search hits, enforce budgets (Redis, fail closed) and optionally register candidate boards."""
from __future__ import annotations
import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models import CompanyBoard, User, WebDiscoveryLog
from app.services.cache import get_redis_client
from app.services.ingestion.providers._http_ats import BOARD_ID_RE
from app.services.web_discovery.provider import ProviderError, WebHit, WebSearchProvider, cache_seconds
logger = logging.getLogger(__name__)
LABEL = "From the wider web"
MAX_ITEMS = 10
BLOCKED_DOMAINS = ("linkedin.com", "indeed.com", "glassdoor.com", "adzuna.com", "adzuna.co.uk", "example.com")
# host -> ATS provider
ATS_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "jobs.smartrecruiters.com": "smartrecruiters",
    "apply.workable.com": "workable",
}
NOT_SLUGS = {"embed", "api", "v1", "jobs", "j", "oauth", "static"}
KEY_TTL = 48 * 3600
class BudgetUnavailable(Exception):
    pass
def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()
def is_blocked(url: str) -> bool:
    host = _host(url)
    return any(host == domain or host.endswith("." + domain) for domain in BLOCKED_DOMAINS)
def classify_hit(url: str) -> dict[str, str] | None:
    """{'provider', 'board_id'} for a supported ATS board URL, else None."""
    parts = urlsplit(url)
    provider = ATS_HOSTS.get((parts.hostname or "").lower())
    if parts.scheme not in {"http", "https"} or provider is None:
        return None
    segment = next((s for s in parts.path.split("/") if s), "")
    if not segment or segment.lower() in NOT_SLUGS or not BOARD_ID_RE.match(segment):
        return None
    return {"provider": provider, "board_id": segment}
def to_item(hit: WebHit) -> dict[str, Any] | None:
    parts = urlsplit(hit.url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or is_blocked(hit.url):
        return None
    ats = classify_hit(hit.url)
    item: dict[str, Any] = {"title": hit.title or parts.hostname, "url": hit.url, "domain": parts.hostname.lower(), "snippet": hit.snippet, "kind": "ats_board" if ats else "link", "label": LABEL}
    if ats:
        item["provider"] = ats["provider"]
    return item
def filter_hits(hits: list[WebHit]) -> list[dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    for hit in hits:
        item = to_item(hit)
        if item and item["url"] not in items:
            items[item["url"]] = item
    return list(items.values())[:MAX_ITEMS]
def register_candidates(db: Session, items: list[dict[str, Any]]) -> int:
    """Only when provider terms allow storage: save unseen ATS boards as pending, disabled candidates."""
    if not settings.web_search_provider_allows_storage:
        return 0
    created = 0
    for item in items:
        ats = classify_hit(item["url"]) if item["kind"] == "ats_board" else None
        if ats is None:
            continue
        exists = db.query(CompanyBoard.id).filter(CompanyBoard.provider == ats["provider"], CompanyBoard.board_id == ats["board_id"]).first()
        if exists:
            continue
        name = ats["board_id"].replace("-", " ").replace("_", " ").title()[:255]
        db.add(CompanyBoard(provider=ats["provider"], board_id=ats["board_id"], company_name=name, enabled=False, origin="discovered", review_status="pending"))
        created += 1
    if created:
        db.commit()
    return created
def _day() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")
def _keys(user_id: str) -> dict[str, str]:
    day = _day()
    return {"user": f"skillradar:webdisc:{day}:user:{user_id}", "global": f"skillradar:webdisc:{day}:global", "cooldown": f"skillradar:webdisc:cooldown:{user_id}"}
def budget_snapshot(user_id: str) -> dict[str, int | None]:
    limits = {"user_limit": settings.web_search_user_daily_searches, "global_limit": settings.web_search_daily_budget}
    try:
        client = get_redis_client()
        keys = _keys(user_id)
        return {"user_used": int(client.get(keys["user"]) or 0), "global_used": int(client.get(keys["global"]) or 0), **limits}
    except Exception:
        return {"user_used": None, "global_used": None, **limits}
def cache_key(user_id: str, queries: list[str]) -> str:
    return f"skillradar:webdisc:cache:{user_id}:{hashlib.sha256(json.dumps(queries).encode()).hexdigest()[:32]}"
def read_cache(user_id: str, queries: list[str]) -> list[dict[str, Any]] | None:
    """Raises BudgetUnavailable when Redis fails (fail closed)."""
    if cache_seconds() <= 0:
        _require_redis()
        return None
    try:
        raw = get_redis_client().get(cache_key(user_id, queries))
    except Exception:
        raise BudgetUnavailable from None
    return json.loads(raw) if raw else None
def write_cache(user_id: str, queries: list[str], items: list[dict[str, Any]]) -> None:
    seconds = cache_seconds()
    if seconds <= 0:
        return
    try:
        get_redis_client().set(cache_key(user_id, queries), json.dumps(items), ex=seconds)
    except Exception:
        logger.warning("web discovery cache write failed")
def _require_redis() -> None:
    try:
        get_redis_client().ping()
    except Exception:
        raise BudgetUnavailable from None
def reserve(user_id: str, calls: int) -> str | None:
    """Reserve cooldown, one user search and `calls` provider calls. Returns a refusal reason or None. Raises BudgetUnavailable."""
    try:
        client = get_redis_client()
        keys = _keys(user_id)
        if settings.web_search_user_cooldown_seconds > 0 and not client.set(keys["cooldown"], "1", nx=True, ex=settings.web_search_user_cooldown_seconds):
            return "cooldown"
        if int(client.incr(keys["user"])) == 1:
            client.expire(keys["user"], KEY_TTL)
        if int(client.get(keys["user"])) > settings.web_search_user_daily_searches:
            client.decr(keys["user"])
            client.delete(keys["cooldown"])
            return "user_limit"
        used = int(client.incrby(keys["global"], calls))
        if used == calls:
            client.expire(keys["global"], KEY_TTL)
        if used > settings.web_search_daily_budget:
            client.decrby(keys["global"], calls)
            client.decr(keys["user"])
            client.delete(keys["cooldown"])
            return "budget_exhausted"
        return None
    except Exception:
        raise BudgetUnavailable from None
@dataclass
class SearchOutcome:
    items: list[dict[str, Any]]
    reason: str | None = None
    cached: bool = False
def run_search(db: Session, user: User, provider: WebSearchProvider, queries: list[str]) -> SearchOutcome:
    """Cache, budget, provider calls. Never fetches a result page."""
    cached = read_cache(user.id, queries)
    if cached is not None:
        return SearchOutcome(cached, None, True)
    refusal = reserve(user.id, len(queries))
    if refusal:
        return SearchOutcome([], refusal)
    hits: list[WebHit] = []
    failed = 0
    for query in queries:
        try:
            hits.extend(provider.search(query, MAX_ITEMS))
        except ProviderError as exc:
            failed += 1
            logger.warning("web discovery provider failed: %s", exc)
    items = filter_hits(hits)
    db.add(WebDiscoveryLog(user_id=user.id, provider=provider.name, queries=queries, result_count=len(items)))
    db.commit()
    if failed == len(queries):
        return SearchOutcome([], "provider_error")
    register_candidates(db, items)
    write_cache(user.id, queries, items)
    return SearchOutcome(items)
