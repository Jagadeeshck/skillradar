"""Import the UK gender pay gap open-data CSV into companies.facts (Open Government Licence v3.0).

Usage: python -m app.scripts.import_pay_gap CSV_PATH [--apply]
Dry-run by default: reports how many employers match existing companies and writes nothing.
"""
from __future__ import annotations

import argparse

from app.db.session import SessionLocal
from app.services.hr_sources import import_gender_pay_gap


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv_path")
    parser.add_argument("--apply", action="store_true", help="write the matched facts (default: dry-run)")
    args = parser.parse_args()
    with SessionLocal() as db:
        result = import_gender_pay_gap(db, args.csv_path)
        if args.apply:
            db.commit()
        else:
            db.rollback()
    print({**result, "applied": args.apply})


if __name__ == "__main__":
    main()
