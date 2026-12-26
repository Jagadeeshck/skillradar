from __future__ import annotations

import argparse
import sys

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import User

ROLES = ("job_seeker", "recruiter", "admin")


def grant_role(db: Session, user_id: str, role: str) -> bool:
    """Set users.role for an existing user. Returns False when the user does not exist."""
    user = db.get(User, user_id)
    if user is None:
        return False
    user.role = role
    db.commit()
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Grant a role to an existing registered user.")
    parser.add_argument("user_id")
    parser.add_argument("role", choices=ROLES)
    args = parser.parse_args(argv)
    db = SessionLocal()
    try:
        if not grant_role(db, args.user_id, args.role):
            print("user not found", file=sys.stderr)
            return 1
    finally:
        db.close()
    print(f"role set to {args.role}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
