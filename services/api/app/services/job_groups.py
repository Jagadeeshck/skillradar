"""Group duplicate postings of one job (same company, title and description, different locations) into one result.
The best-ranked posting is the representative and keeps its own job id and apply URL; every posting, the
representative included, is listed in `locations` with its own job id.
"""
from __future__ import annotations
import hashlib
import re
from collections.abc import Callable, Sequence
from typing import Any, TypeVar
from app.models import Job
T = TypeVar("T")
JACCARD_THRESHOLD = 0.9
SHINGLE = 3
DESCRIPTION_CHARS = 2000
PREFIX_CHARS = 600
_NON_WORD = re.compile(r"[^a-z0-9+#]+")
def normalize(text: str | None) -> str:
    return _NON_WORD.sub(" ", (text or "").lower()).strip()
def fingerprint(description: str | None) -> tuple[str, frozenset[str]]:
    """(hash of the first normalized characters, set of token shingles) for a description."""
    normalized = normalize(description)[:DESCRIPTION_CHARS]
    tokens = normalized.split()
    shingles = frozenset(" ".join(tokens[i : i + SHINGLE]) for i in range(max(len(tokens) - SHINGLE + 1, 1))) if tokens else frozenset()
    return hashlib.sha1(normalized[:PREFIX_CHARS].encode("utf-8")).hexdigest(), shingles  # noqa: S324 - not a security use
def _similar(a: tuple[str, frozenset[str]], b: tuple[str, frozenset[str]]) -> bool:
    if a[0] == b[0]:
        return True
    union = len(a[1] | b[1])
    return bool(union) and len(a[1] & b[1]) / union >= JACCARD_THRESHOLD
def job_location(job: Job) -> dict[str, Any]:
    return {"job_id": job.id, "city": job.city, "country_code": job.country_code, "work_mode": job.work_mode, "apply_url": job.apply_url}
def group_duplicates(items: Sequence[T], job_of: Callable[[T], Job] = lambda item: item.job) -> list[tuple[T, list[dict[str, Any]]]]:  # type: ignore[attr-defined]
    """Items must be best first. Returns (representative, locations) in order of each group's best item."""
    groups: list[tuple[T, tuple[str, frozenset[str]], list[dict[str, Any]]]] = []
    buckets: dict[tuple[int | None, str], list[int]] = {}
    for item in items:
        job = job_of(item)
        key = (job.company_id, normalize(job.title))
        print_ = fingerprint(job.description)
        target = next((i for i in buckets.get(key, []) if _similar(groups[i][1], print_)), None)
        if target is None:
            buckets.setdefault(key, []).append(len(groups))
            groups.append((item, print_, [job_location(job)]))
        else:
            groups[target][2].append(job_location(job))
    return [(item, locations) for item, _, locations in groups]
