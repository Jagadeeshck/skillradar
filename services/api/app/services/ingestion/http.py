from __future__ import annotations
import threading
import time
from typing import Any
from urllib.parse import urlsplit
import httpx
from app.core.config import settings
HTTP_TIMEOUT_SECONDS = 10.0
MAX_RETRIES = 2
MAX_RETRY_AFTER_SECONDS = 30.0
RETRY_STATUSES = {429, 500, 502, 503, 504}
_last_request_at: dict[str, float] = {}
_lock = threading.Lock()
class IngestionHttpError(RuntimeError):
    """Fetch failure. The message holds host and status only, never the URL path or query string."""
def _sleep(seconds: float) -> None:
    time.sleep(seconds)
def _wait_for_host(host: str) -> None:
    delay = max(0.0, float(settings.ingestion_request_delay_seconds))
    if delay <= 0:
        return
    with _lock:
        previous = _last_request_at.get(host)
        wait = delay - (time.monotonic() - previous) if previous is not None else 0.0
        if wait > 0:
            _sleep(wait)
        _last_request_at[host] = time.monotonic()
def _retry_after_seconds(response: Any, attempt: int) -> float:
    headers = getattr(response, "headers", None) or {}
    raw = headers.get("Retry-After") if hasattr(headers, "get") else None
    try:
        return min(max(float(raw), 0.0), MAX_RETRY_AFTER_SECONDS)
    except (TypeError, ValueError):
        return min(2.0 ** attempt, MAX_RETRY_AFTER_SECONDS)
def get_json(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = HTTP_TIMEOUT_SECONDS,
) -> Any:
    """GET a JSON document politely: User-Agent, per-host spacing, retry on 429/5xx (max 2)."""
    host = urlsplit(url).netloc
    request_headers = {"User-Agent": settings.ingestion_user_agent, "Accept": "application/json", **(headers or {})}
    attempt = 0
    while True:
        _wait_for_host(host)
        try:
            response = httpx.get(url, params=params, headers=request_headers, timeout=timeout)
        except httpx.HTTPError as exc:
            raise IngestionHttpError(f"Request to {host} failed: {exc.__class__.__name__}") from None
        status = getattr(response, "status_code", 200)
        if status in RETRY_STATUSES and attempt < MAX_RETRIES:
            _sleep(_retry_after_seconds(response, attempt))
            attempt += 1
            continue
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError:
            raise IngestionHttpError(f"Request to {host} returned HTTP {status}") from None
        try:
            return response.json()
        except ValueError:
            raise IngestionHttpError(f"Response from {host} was not valid JSON") from None
