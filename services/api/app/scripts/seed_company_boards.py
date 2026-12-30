"""Seed the company_boards table from the JSON file when it is empty, and fill missing companies.website from the registry. Usage: python -m app.scripts.seed_company_boards"""
from __future__ import annotations

from app.db.session import SessionLocal
from app.services.company_boards import apply_registry_websites, seed_if_empty


def main() -> None:
    db = SessionLocal()
    try:
        print(f"seeded={seed_if_empty(db)} websites_set={apply_registry_websites(db)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
