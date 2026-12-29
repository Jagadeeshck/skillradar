from __future__ import annotations

import argparse
import sys

from app.db.migrate import MigrationRefused, check, upgrade_or_adopt
from app.db.session import engine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bring the database schema to Alembic head (adopts a create_all-era database).")
    parser.add_argument("--check", action="store_true", help="report what would happen without changing anything")
    args = parser.parse_args(argv)
    try:
        result = check(engine) if args.check else upgrade_or_adopt(engine)
    except MigrationRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
