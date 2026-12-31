"""Print the aggregated job-fit feedback (no user ids, cells under three users suppressed) as JSON or CSV for offline tuning."""
from __future__ import annotations

import argparse
import csv
import json
import sys

from app.db.session import SessionLocal
from app.services.job_feedback import feedback_aggregate

COLUMNS = ("verdict", "reason", "role_family", "seniority", "votes")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export aggregated job-fit feedback.")
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    args = parser.parse_args(argv)
    db = SessionLocal()
    try:
        result = feedback_aggregate(db)
    finally:
        db.close()
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(result["items"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
