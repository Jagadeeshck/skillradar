from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from typing import Any

from app.services.cache import get_redis_client

logger = logging.getLogger(__name__)

VERSION_KEY = "skillradar:insights:data_version"
# Bump when a cached payload shape changes, so entries written by older code are never read.
SCHEMA_VERSION = "v2"
TTL_SECONDS: dict[str, int] = {
    "overview": 600,
    "hot-jobs": 600,
    "remote-jobs": 600,
    "contract-jobs": 600,
    "top-companies": 1800,
    "trends-skills": 3600,
    "trends-roles": 3600,
    "salaries": 3600,
}


def params_digest(params: dict[str, Any]) -> str:
    return hashlib.sha1(json.dumps(params, sort_keys=True, default=str).encode("utf-8")).hexdigest()  # noqa: S324 (cache key, not security)


def cache_key(version: str, endpoint: str, params: dict[str, Any]) -> str:
    return f"skillradar:insights:{version}:{endpoint}:{params_digest(params)}"


def bump_version() -> None:
    """Invalidate every cached insight by moving the data version. Fails open."""
    try:
        get_redis_client().incr(VERSION_KEY)
    except Exception as exc:
        logger.warning("insights cache version bump skipped: %s", exc.__class__.__name__)


def get_or_compute(endpoint: str, params: dict[str, Any], compute: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Return a cached JSON payload or compute it. Redis errors never fail the request."""
    key: str | None = None
    client = None
    try:
        client = get_redis_client()
        version = client.get(VERSION_KEY) or "0"
        key = cache_key(f"{SCHEMA_VERSION}.{version}", endpoint, params)
        cached = client.get(key)
        if cached:
            return json.loads(cached)
    except Exception as exc:
        logger.warning("insights cache read skipped: %s", exc.__class__.__name__)
        key = None
    payload = compute()
    if key and client is not None:
        try:
            client.set(key, json.dumps(payload, default=str), ex=TTL_SECONDS.get(endpoint, 600))
        except Exception as exc:
            logger.warning("insights cache write skipped: %s", exc.__class__.__name__)
    return payload
