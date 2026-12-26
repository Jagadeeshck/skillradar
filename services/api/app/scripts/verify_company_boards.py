"""Probe every board in the seed file against its public endpoint. Usage: python -m app.scripts.verify_company_boards"""
from __future__ import annotations

import sys
import time

from app.core.config import settings
from app.services.company_boards import load_seed_entries, probe_board


def main() -> int:
    entries = load_seed_entries()
    public = 0
    failed: list[str] = []
    for entry in entries:
        status, count = probe_board(entry["provider"], entry["board_id"])
        print(f"{entry['provider']:16} {entry['board_id']:28} {status:10} jobs={count}")
        if status == "public":
            public += 1
        else:
            failed.append(f"{entry['provider']}:{entry['board_id']}")
        time.sleep(max(settings.ingestion_request_delay_seconds, 1.0))
    print(f"boards={len(entries)} public={public} not_public={len(failed)}")
    if failed:
        print("not public: " + ", ".join(failed))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
