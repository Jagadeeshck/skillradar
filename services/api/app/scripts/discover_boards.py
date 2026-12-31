"""Find public ATS boards with SkillRadar's own free discovery and save validated ones for admin review.

Usage: python -m app.scripts.discover_boards [--no-homepages] [--common-crawl N] [--guess] [--wikidata N] [--max-companies N] [--max-probes N] [--dry-run]

Nothing is enabled: every new board is saved disabled with review_status=pending. Approve at POST /admin/discovered-boards/{id}/approve.
Run it by hand or from a scheduler you control; it is not started automatically.
"""
from __future__ import annotations
import argparse
import sys
from app.core.config import settings
from app.db.session import SessionLocal
from app.services.web_discovery.own_discovery import gather, validate_and_register


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-homepages", action="store_true", help="skip reading company homepages and careers pages")
    parser.add_argument("--common-crawl", type=int, default=0, metavar="N", help=f"look up to N URLs per ATS host in the latest Common Crawl index (suggested {settings.own_discovery_common_crawl_per_host})")
    parser.add_argument("--guess", action="store_true", help="try slugs derived from company names against the ATS public endpoints")
    parser.add_argument("--wikidata", type=int, default=0, metavar="N", help="add up to N UK/EU companies with an official website from Wikidata (CC0)")
    parser.add_argument("--max-companies", type=int, default=settings.own_discovery_max_companies)
    parser.add_argument("--max-probes", type=int, default=settings.own_discovery_max_probes)
    parser.add_argument("--dry-run", action="store_true", help="probe and report, save nothing")
    args = parser.parse_args(argv)
    db = SessionLocal()
    try:
        candidates = gather(db, homepages=not args.no_homepages, common_crawl=args.common_crawl, guess=args.guess, wikidata=args.wikidata, max_companies=args.max_companies)
        report = validate_and_register(db, candidates, max_probes=args.max_probes, dry_run=args.dry_run)
    finally:
        db.close()
    print(f"candidates={report.candidates} existing={report.skipped_existing} probed={report.probed} not_public={report.not_public} registered={report.registered} dry_run={args.dry_run}")
    for source, count in sorted(report.by_source.items()):
        print(f"  {source}: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
