"""Check every learning resource URL in the seed file. Usage: python -m app.scripts.verify_resource_urls [--no-db]

HEAD first, GET when the server answers 405/403/501. Redirects are followed, 1 second between requests.
With a reachable database the matching rows get link_ok and link_checked_at. Exit code is non-zero on any failure.
"""
from __future__ import annotations

import sys
import time
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from app.core.config import settings
from app.services.learning import load_seed_entries

TIMEOUT = 10.0
DELAY_SECONDS = 1.0
RETRY_WITH_GET = {403, 405, 501}


def check_url(client: httpx.Client, url: str) -> tuple[bool, str]:
    try:
        response = client.head(url)
        if response.status_code in RETRY_WITH_GET:
            response = client.get(url)
    except httpx.HTTPError as exc:
        return False, exc.__class__.__name__
    return response.status_code < 400, str(response.status_code)


def _record(results: dict[tuple[str, str], bool]) -> None:
    from app.db.session import SessionLocal
    from app.models import LearningResource

    db = SessionLocal()
    try:
        now = datetime.now(UTC)
        for (skill, url), ok in results.items():
            row = db.query(LearningResource).filter(LearningResource.skill_name == skill, LearningResource.url == url).first()
            if row is not None:
                row.link_ok = ok
                row.link_checked_at = now
        db.commit()
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    entries = load_seed_entries()
    results: dict[tuple[str, str], bool] = {}
    failures: list[str] = []
    headers = {"User-Agent": settings.ingestion_user_agent, "Accept": "text/html,*/*;q=0.8"}
    with httpx.Client(headers=headers, follow_redirects=True, timeout=TIMEOUT) as client:
        for entry in entries:
            ok, detail = check_url(client, entry["url"])
            results[(entry["skill_name"], entry["url"])] = ok
            print(f"{'OK  ' if ok else 'FAIL'} {detail:>18} {entry['skill_name']:16} {urlsplit(entry['url']).netloc}")
            if not ok:
                failures.append(f"{entry['skill_name']} {entry['url']}")
            time.sleep(DELAY_SECONDS)
    print(f"urls={len(entries)} ok={len(entries) - len(failures)} failed={len(failures)}")
    for item in failures:
        print(f"failed: {item}")
    if "--no-db" not in args:
        try:
            _record(results)
        except Exception as exc:  # noqa: BLE001 - verification must work without a database
            print(f"link status not stored: {exc.__class__.__name__}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
