"""Backfill company identity: normalized_name, origin, hq_country, website (from the board registry, only when empty), and duplicate groups.

Usage: python -m app.scripts.backfill_companies [--apply]
Dry-run by default: prints what would change and writes nothing. With --apply it also merges duplicate
normalized_name groups (jobs move to the lowest company id, the emptied duplicate is deleted).
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import Company, CompanyReview, Job
from app.services.companies import normalize_company_name
from app.services.company_boards import registry_websites
from app.services.job_origin import data_origin


def _origin(sources: Counter[str]) -> str:
    origins = {data_origin(source) for source in sources}
    if "live" in origins:
        return "live"
    if "mock" in origins:
        return "mock"
    return "demo"


def backfill(db: Session, apply: bool = False) -> dict[str, Any]:
    companies = db.scalars(select(Company).order_by(Company.id)).all()
    sources: dict[int, Counter[str]] = defaultdict(Counter)
    countries: dict[int, Counter[str]] = defaultdict(Counter)
    for company_id, source, country in db.execute(select(Job.company_id, Job.source, Job.country_code).where(Job.company_id.is_not(None))):
        sources[company_id][source] += 1
        if country:
            countries[company_id][country] += 1
    groups: dict[str, list[Company]] = defaultdict(list)
    changes = {"normalized_name": 0, "origin": 0, "hq_country": 0, "website": 0}
    websites = registry_websites()
    for company in companies:
        key = normalize_company_name(company.name) or company.name.casefold()
        groups[key].append(company)
        if company.normalized_name != key:
            changes["normalized_name"] += 1
        origin = _origin(sources[company.id])
        if company.origin != origin:
            changes["origin"] += 1
        if company.hq_country is None and countries[company.id]:
            changes["hq_country"] += 1
        registry_site = None if (company.website or "").strip() else websites.get(key)
        if registry_site:
            changes["website"] += 1
        if apply:
            if registry_site:
                company.website = registry_site
            company.normalized_name = key
            company.origin = origin
            if company.hq_country is None and countries[company.id]:
                company.hq_country = countries[company.id].most_common(1)[0][0]
    duplicates = [{"normalized_name": key, "ids": [c.id for c in rows], "names": [c.name for c in rows]} for key, rows in groups.items() if len(rows) > 1]
    merged = 0
    if apply:
        for key, rows in groups.items():
            keeper, extras = rows[0], rows[1:]
            for extra in extras:
                db.execute(update(Job).where(Job.company_id == extra.id).values(company_id=keeper.id))
                db.execute(update(CompanyReview).where(CompanyReview.company_id == extra.id).values(company_id=keeper.id))
                keeper.origin = "live" if "live" in (keeper.origin, extra.origin) else keeper.origin
                for field in ("website", "career_url", "industry", "hq_country", "company_size", "revenue_rank"):
                    if getattr(keeper, field) is None and getattr(extra, field) is not None:
                        setattr(keeper, field, getattr(extra, field))
                db.flush()
                db.delete(extra)
                merged += 1
        db.flush()
    return {"companies": len(companies), "would_change" if not apply else "changed": changes, "duplicate_groups": duplicates, "merged": merged, "applied": apply}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write changes and merge duplicates (default: dry-run)")
    args = parser.parse_args()
    with SessionLocal() as db:
        result = backfill(db, apply=args.apply)
        if args.apply:
            db.commit()
        else:
            db.rollback()
    print(result)


if __name__ == "__main__":
    main()
