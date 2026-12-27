from __future__ import annotations

import hashlib
import logging
import threading
import time

from fastapi import HTTPException, Request, status

from app.core.config import settings
from app.services.cache import get_redis_client

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60
_lock = threading.Lock()
_local_counts: dict[str, int] = {}


def reset_in_process_counters() -> None:
    with _lock:
        _local_counts.clear()


def client_ip(request: Request) -> str:
    """Socket address, or the last X-Forwarded-For entry (added by our own proxy) when trusted."""
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [part.strip() for part in forwarded.split(",") if part.strip()]
        if parts:
            return parts[-1]
    return request.client.host if request.client and request.client.host else "unknown"


def _hit_in_process(key: str, bucket: int) -> int:
    with _lock:
        for stale in [name for name in _local_counts if not name.endswith(f":{bucket}")]:
            del _local_counts[stale]
        _local_counts[key] = _local_counts.get(key, 0) + 1
        return _local_counts[key]


def _hit(key: str, bucket: int) -> int:
    try:
        client = get_redis_client()
        redis_key = f"skillradar:ratelimit:{key}"
        count = int(client.incr(redis_key))
        if count == 1:
            client.expire(redis_key, WINDOW_SECONDS)
        return count
    except Exception as exc:
        logger.warning("rate limit store unavailable, using in-process counters: %s", exc.__class__.__name__)
        return _hit_in_process(key, bucket)


def public_rate_limit(request: Request) -> None:
    """Fixed window per client IP. The IP is hashed before use and never logged."""
    now = int(time.time())
    bucket = now // WINDOW_SECONDS
    key = f"{hashlib.sha256(client_ip(request).encode('utf-8')).hexdigest()[:24]}:{bucket}"
    if _hit(key, bucket) > settings.public_rate_limit_per_minute:
        retry_after = max(1, (bucket + 1) * WINDOW_SECONDS - now)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )
def _failure_key(request: Request, scope: str) -> tuple[str, int]:
    bucket = int(time.time()) // WINDOW_SECONDS
    return f"{scope}:{hashlib.sha256(client_ip(request).encode('utf-8')).hexdigest()[:24]}:{bucket}", bucket
def failures_reached(request: Request, scope: str, limit: int) -> bool:
    """True when this client IP already has `limit` recorded failures in the current window (read only)."""
    key, bucket = _failure_key(request, scope)
    try:
        raw = get_redis_client().get(f"skillradar:ratelimit:{key}")
        return int(raw or 0) >= limit
    except Exception:
        with _lock:
            return _local_counts.get(key, 0) >= limit and key.endswith(f":{bucket}")
def record_failure(request: Request, scope: str) -> None:
    key, bucket = _failure_key(request, scope)
    _hit(key, bucket)
