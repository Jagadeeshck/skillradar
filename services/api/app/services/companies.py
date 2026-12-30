"""Company identity: one row per real employer, matched on a normalized name (exact comparison, never LIKE)."""
from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Company

ORIGINS = ("live", "mock", "demo", "imported")
LEGAL_SUFFIXES = frozenset({"ltd", "limited", "gmbh", "nv", "bv", "plc", "inc", "sa", "ag", "llc"})
_SEPARATORS = re.compile(r"[^\w]+", re.UNICODE)


def normalize_company_name(name: str | None) -> str:
    """Casefold, drop dots/commas/apostrophes, turn other punctuation into spaces and strip trailing legal suffixes."""
    text = (name or "").casefold().replace("&", " and ")
    text = re.sub(r"[.,'’`]", "", text)
    tokens = [token for token in _SEPARATORS.sub(" ", text).split() if token]
    while len(tokens) > 1 and tokens[-1] in LEGAL_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def _fill_registry_website(company: Company, key: str) -> None:
    """Take the homepage from the board registry when the company has none. An existing value is never replaced."""
    if (company.website or "").strip():
        return
    from app.services.company_boards import registry_websites

    site = registry_websites().get(key)
    if site:
        company.website = site


def get_or_create_company(db: Session, name: str, origin: str = "demo") -> Company:
    """Return the company matching the normalized name, creating it when missing. A live job upgrades origin to live."""
    display = name.strip()
    key = normalize_company_name(display) or display.casefold()
    company = db.scalars(
        select(Company)
        .where((Company.normalized_name == key) | (func.lower(Company.name) == display.casefold()))
        .order_by(Company.id)
        .limit(1)
    ).first()
    if company is None:
        company = Company(name=display, normalized_name=key, origin=origin if origin in ORIGINS else "demo")
        _fill_registry_website(company, key)
        db.add(company)
        db.flush()
        return company
    if company.normalized_name != key and company.normalized_name is None:
        company.normalized_name = key
    if origin == "live" and company.origin != "live":
        company.origin = "live"
    _fill_registry_website(company, key)
    return company
