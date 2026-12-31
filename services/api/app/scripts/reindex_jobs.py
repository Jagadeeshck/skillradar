"""Rebuild the job search index (jobs-v2, with embeddings) from Postgres and swap the read alias.

Usage: python -m app.scripts.reindex_jobs [--batch 200] [--no-swap] [--dry-run]
Postgres is the source of truth. Only open jobs are indexed and counted. The alias 'jobs' is only swapped when the jobs-v2 document count equals the Postgres job
count. jobs-v1 is never deleted. Safe to re-run.
"""
from __future__ import annotations

import argparse
import sys
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db.session import SessionLocal
from app.models import Job, JobSkill
from app.services.search import JOB_ALIAS, JOB_INDEX_MAPPING, JOB_INDEX_V2, JobSearchIndexer


def _count(client: Any, index: str) -> int:
    return int(client.count(index=index)["count"])


def swap_alias(client: Any) -> list[dict[str, Any]]:
    """Move the alias to jobs-v2 with one _aliases call. Other indices are detached, never deleted."""
    actions: list[dict[str, Any]] = []
    if client.indices.exists_alias(name=JOB_ALIAS):
        for index in client.indices.get_alias(name=JOB_ALIAS):
            if index != JOB_INDEX_V2:
                actions.append({"remove": {"index": index, "alias": JOB_ALIAS}})
    actions.append({"add": {"index": JOB_INDEX_V2, "alias": JOB_ALIAS}})
    client.indices.update_aliases(actions=actions)
    return actions


def reindex(db: Session, indexer: JobSearchIndexer, batch: int = 200, swap: bool = True, dry_run: bool = False) -> dict[str, Any]:
    client = indexer.client
    pg_count = int(db.scalar(select(func.count(Job.id)).where(func.lower(Job.status) == "open")) or 0)
    report: dict[str, Any] = {"postgres_jobs": pg_count, "indexed": 0, "failed": 0, "es_jobs": None, "swapped": False, "status": "ok"}
    if dry_run:
        report.update(status="dry_run", embedder=indexer.embedder is not None, index_exists=bool(client.indices.exists(index=JOB_INDEX_V2)))
        return report
    if not client.indices.exists(index=JOB_INDEX_V2):
        client.indices.create(index=JOB_INDEX_V2, **JOB_INDEX_MAPPING)
    last_id = 0
    while True:
        jobs = (
            db.query(Job)
            .options(joinedload(Job.company), joinedload(Job.skills).joinedload(JobSkill.skill))
            .filter(Job.id > last_id, func.lower(Job.status) == "open")
            .order_by(Job.id)
            .limit(batch)
            .all()
        )
        if not jobs:
            break
        result = indexer.bulk_index(jobs)
        report["indexed"] += result["indexed"]
        report["failed"] += result["failed"]
        last_id = jobs[-1].id
        db.expire_all()
    client.indices.refresh(index=JOB_INDEX_V2)
    report["es_jobs"] = _count(client, JOB_INDEX_V2)
    if report["es_jobs"] != pg_count or report["failed"]:
        report["status"] = "count_mismatch"
        return report
    if swap:
        swap_alias(client)
        report["swapped"] = True
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=int, default=200)
    parser.add_argument("--no-swap", action="store_true", help="build jobs-v2 but leave the alias alone")
    parser.add_argument("--dry-run", action="store_true", help="report counts only, write nothing")
    args = parser.parse_args()
    with SessionLocal() as db:
        report = reindex(db, JobSearchIndexer(), batch=max(1, args.batch), swap=not args.no_swap, dry_run=args.dry_run)
    print(report)
    if report["status"] == "count_mismatch":
        print("Refusing to swap the alias: jobs-v2 count does not match Postgres. Re-run to retry; jobs-v1 is untouched.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
