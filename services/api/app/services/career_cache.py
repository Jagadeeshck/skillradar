"""Per-user 60 second cache of the career roles response, same shape as profile_overview's cache."""
from __future__ import annotations
from collections import OrderedDict
from typing import Any
CACHE_SECONDS = 60
CACHE_MAX = 256
_cache: OrderedDict[tuple[str, int | None, str], tuple[float, dict[str, Any]]] = OrderedDict()
def clear_cache() -> None:
    _cache.clear()
def invalidate(user_id: str) -> None:
    for key in [k for k in _cache if k[0] == user_id]:
        del _cache[key]
def cached(user_id: str, resume_id: int | None, signature: str, now: float) -> dict[str, Any] | None:
    key = (user_id, resume_id, signature)
    hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_SECONDS:
        _cache.move_to_end(key)
        return hit[1]
    return None
def store(user_id: str, resume_id: int | None, signature: str, now: float, value: dict[str, Any]) -> None:
    for key in [k for k, (stamp, _) in _cache.items() if now - stamp >= CACHE_SECONDS]:
        del _cache[key]
    _cache[(user_id, resume_id, signature)] = (now, value)
    _cache.move_to_end((user_id, resume_id, signature))
    while len(_cache) > CACHE_MAX:
        _cache.popitem(last=False)
