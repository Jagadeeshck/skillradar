"""Upsert the learning resource catalog from the seed file. Usage: python -m app.scripts.seed_learning_resources"""
from __future__ import annotations

from app.db.session import SessionLocal
from app.services.learning import seed_resources


def main() -> None:
    db = SessionLocal()
    try:
        created, updated = seed_resources(db)
        print(f"created={created} updated={updated}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
