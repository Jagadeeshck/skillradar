"""Real-network smoke run. Usage: DATABASE_URL=<scratch db> python -m app.scripts.live_smoke [greenhouse board_id company_name]

Ingests one public ATS board (default Monzo on Greenhouse) and, when ADZUNA keys exist, one Adzuna GB page.
Run it against a scratch database, never the compose database. Descriptions are not printed.
"""
from __future__ import annotations

import sys
from urllib.parse import urlsplit

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import Company, Job
from app.services.ingestion.providers.adzuna import is_configured as adzuna_configured
from app.services.ingestion.service import run_ingestion


def _print_run(label: str, run) -> None:  # type: ignore[no-untyped-def]
    print(f"{label}: status={run.status} found={run.jobs_found} created={run.jobs_created} updated={run.jobs_updated} error={run.error_message or '-'}")


def _print_samples(db, source: str) -> None:  # type: ignore[no-untyped-def]
    with_salary = db.query(Job).filter(Job.source == source, Job.salary_min_annual.isnot(None)).count()
    total = db.query(Job).filter(Job.source == source).count()
    print(f"{source}: stored={total} with_salary={with_salary}")
    rows = db.query(Job, Company.name).join(Company, Company.id == Job.company_id).filter(Job.source == source)
    samples = rows.filter(Job.salary_min_annual.isnot(None)).limit(2).all() + rows.filter(Job.salary_min_annual.is_(None)).limit(1).all()
    for job, company in samples:
        annual = f"{job.salary_min_annual}-{job.salary_max_annual} {job.currency}/yr (stated {job.salary_min}-{job.salary_max} per {job.salary_period})" if job.salary_min_annual else "none"
        print(f"  - {job.title} | {company} | region={job.region} | work_mode={job.work_mode} | employment={job.employment_type} | salary={annual}")


def main() -> int:
    database = urlsplit(settings.database_url).path.lstrip("/")
    if database == "skillradar":
        print("Refusing to run against the default database. Point DATABASE_URL at a scratch database.")
        return 2
    args = sys.argv[1:]
    board, company = (args[0], args[1]) if len(args) >= 2 else ("monzo", "Monzo")
    db = SessionLocal()
    try:
        run = run_ingestion(db, "greenhouse", {"provider": "greenhouse", "board_token": board, "company_name": company})
        _print_run(f"greenhouse/{board}", run)
        _print_samples(db, "greenhouse")
        if adzuna_configured():
            run = run_ingestion(db, "adzuna", {"provider": "adzuna", "countries": ["gb"], "max_pages": 1})
            _print_run("adzuna/gb", run)
            _print_samples(db, "adzuna")
        else:
            print("adzuna: not configured (no keys), unverified")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
