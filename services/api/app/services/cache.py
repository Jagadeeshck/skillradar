from __future__ import annotations

from redis import Redis

from app.core.apm import capture_span
from app.core.config import settings


def get_redis_client() -> Redis:
    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1,
    )


def redis_ping() -> bool:
    with capture_span("redis.ping", "cache.redis", labels={"redis.operation": "ping"}):
        return bool(get_redis_client().ping())


def redis_set_demo_key(key: str, value: str, ttl_seconds: int = 60) -> None:
    with capture_span("redis.set", "cache.redis", labels={"redis.operation": "set"}):
        get_redis_client().set(name=_demo_key(key), value=value, ex=ttl_seconds)


def redis_get_demo_key(key: str) -> str | None:
    with capture_span("redis.get", "cache.redis", labels={"redis.operation": "get"}):
        value = get_redis_client().get(_demo_key(key))
    return str(value) if value is not None else None


def _demo_key(key: str) -> str:
    safe_key = "".join(
        character if character.isalnum() or character in {"-", "_", ":"} else "_"
        for character in key
    )
    return f"skillradar:apm-demo:{safe_key[:80]}"
