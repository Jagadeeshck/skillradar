from __future__ import annotations

from app.api.routes import seed_jobs
from app.db.session import SessionLocal


def main() -> None:
    db = SessionLocal()
    try:
        jobs = seed_jobs(db)
        print(f"Seeded {len(jobs)} jobs")
    finally:
        db.close()


if __name__ == "__main__":
    main()
