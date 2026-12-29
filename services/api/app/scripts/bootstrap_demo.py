from __future__ import annotations

import sys

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.demo_bootstrap import PASSWORD_DIFFERS, UnsafeEnvironment, run_bootstrap


def main() -> int:
    """Create the local demo admin, job seeker and recruiter. Prints emails, roles and statuses only."""
    db = SessionLocal()
    try:
        try:
            summary = run_bootstrap(settings, db)
        except UnsafeEnvironment as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
    finally:
        db.close()
    for entry in summary["accounts"]:
        detail = f" ({entry['note']})" if entry["note"] else ""
        print(f"{entry['email']} role={entry['role']} supabase={entry['supabase']} api={entry['api'] or '-'}{detail}")
    if summary["failures"]:
        print(f"{summary['failures']} account(s) failed", file=sys.stderr)
        return 1
    if any(entry["supabase"] == PASSWORD_DIFFERS for entry in summary["accounts"]):
        print("note: an existing account has another password; set it in Supabase or sign in with that password", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
