from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Company, CompanyBoard
from app.schemas.company_boards import CompanyBoardSeedEntry
from app.services.ingestion.http import get_json
from app.services.ingestion.providers._http_ats import BOARD_ID_RE

BOARD_PROVIDERS = ("greenhouse", "lever", "ashby", "smartrecruiters", "workable")
REGION_HINTS = ("uk", "eu", "global")
SEED_FILE = Path(__file__).resolve().parent.parent / "data" / "company_boards.json"

_URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs",
    "lever": "https://api.lever.co/v0/postings/{board_id}",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{board_id}",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{board_id}/postings",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{board_id}",
}
_PARAMS: dict[str, dict[str, Any] | None] = {
    "greenhouse": None,
    "lever": {"mode": "json"},
    "ashby": None,
    "smartrecruiters": {"limit": 1},
    "workable": None,
}


def is_valid_board_id(value: str) -> bool:
    return bool(BOARD_ID_RE.match(value or ""))


def public_url(provider: str, board_id: str) -> str:
    if provider not in _URLS or not is_valid_board_id(board_id):
        raise ValueError("unsupported provider or invalid board_id")
    return _URLS[provider].format(board_id=board_id)


def ingestion_config(board: CompanyBoard) -> dict[str, Any]:
    config: dict[str, Any] = {"provider": board.provider, "board_id": board.board_id, "board_key": f"{board.provider}:{board.board_id}", "company_name": board.company_name, "region_hint": board.region_hint}
    if board.provider == "greenhouse":
        config["board_token"] = board.board_id
    elif board.provider == "lever":
        config["company"] = board.board_id
    return config


def count_jobs(provider: str, payload: Any) -> int:
    if provider in ("lever",):
        return len(payload) if isinstance(payload, list) else 0
    if provider == "smartrecruiters":
        return int(payload.get("totalFound") or 0) if isinstance(payload, dict) else 0
    jobs = payload.get("jobs") if isinstance(payload, dict) else None
    return len(jobs) if isinstance(jobs, list) else 0


def probe_board(provider: str, board_id: str) -> tuple[str, int]:
    """Call the public endpoint once. Returns (status, job_count); status is 'public' or an error class name."""
    try:
        payload = get_json(public_url(provider, board_id), params=_PARAMS.get(provider))
    except Exception as exc:  # noqa: BLE001 - only the class name is kept
        return exc.__class__.__name__, 0
    count = count_jobs(provider, payload)
    return ("public" if count > 0 else "empty"), count


def verify_board(db: Session, board: CompanyBoard) -> CompanyBoard:
    status, count = probe_board(board.provider, board.board_id)
    board.last_status = status
    board.last_job_count = count
    if status == "public":
        board.verified_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(board)
    return board


def load_seed_entries() -> list[dict[str, Any]]:
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return [CompanyBoardSeedEntry.model_validate(item).model_dump() for item in data] if isinstance(data, list) else []


def registry_websites() -> dict[str, str]:
    """Registry homepages keyed by normalized company name (entries without a verified website are left out)."""
    from app.services.companies import normalize_company_name

    sites: dict[str, str] = {}
    for entry in load_seed_entries():
        parsed = CompanyBoardSeedEntry.model_validate(entry)
        if parsed.website:
            sites.setdefault(normalize_company_name(parsed.company_name) or parsed.company_name.casefold(), parsed.website)
    return sites


def apply_registry_websites(db: Session) -> int:
    """Set companies.website from the registry where it is NULL or blank. A non-empty value is never overwritten."""
    from app.services.companies import normalize_company_name

    sites = registry_websites()
    changed = 0
    for company in db.scalars(select(Company)):
        if (company.website or "").strip():
            continue
        site = sites.get(company.normalized_name or normalize_company_name(company.name))
        if site:
            company.website = site
            changed += 1
    db.commit()
    return changed


def seed_if_empty(db: Session) -> int:
    if db.query(CompanyBoard.id).first() is not None:
        return 0
    created = 0
    for entry in load_seed_entries():
        db.add(
            CompanyBoard(
                provider=entry["provider"],
                board_id=entry["board_id"],
                company_name=entry["company_name"],
                region_hint=entry.get("region_hint"),
                enabled=bool(entry.get("enabled", True)),
                notes=entry.get("notes"),
                verified_at=datetime.now(timezone.utc) if entry.get("verified") else None,
            )
        )
        created += 1
    db.commit()
    return created
