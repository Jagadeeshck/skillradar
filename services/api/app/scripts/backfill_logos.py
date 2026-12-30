"""Fetch company logos from each company's own website and cache them in the database.
Usage: python -m app.scripts.backfill_logos [--limit 25] [--force] [--queue]
Without --queue it runs in this process. With --queue it sends the Celery task skillradar.backfill_company_logos.
Empty websites are first filled from the board registry. Companies whose last attempt failed are skipped until their backoff (1, 2, 4... days, max 30) has passed.
"""
from __future__ import annotations

import argparse
import json

from app.db.session import SessionLocal
from app.services.company_boards import apply_registry_websites
from app.services.logo_fetch import backfill_logos


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=25, help="Maximum companies to fetch in this run")
    parser.add_argument("--force", action="store_true", help="Ignore the backoff and refresh interval")
    parser.add_argument("--queue", action="store_true", help="Send the work to the Celery worker instead of running it here")
    args = parser.parse_args()
    if args.queue:
        from app.workers.tasks import backfill_company_logos

        backfill_company_logos.delay(limit=args.limit, force=args.force)
        print("queued skillradar.backfill_company_logos")
        return
    db = SessionLocal()
    try:
        apply_registry_websites(db)
        print(json.dumps(backfill_logos(db, limit=args.limit, force=args.force)))
    finally:
        db.close()


if __name__ == "__main__":
    main()
