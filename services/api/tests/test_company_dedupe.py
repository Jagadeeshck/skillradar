from __future__ import annotations

import pytest
from company_helpers import add_job

from app.models import Company
from app.services.companies import get_or_create_company, normalize_company_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Elastic N.V.", "elastic"),
        ("Elastic", "elastic"),
        ("  ACME Ltd  ", "acme"),
        ("Acme Limited", "acme"),
        ("Siemens AG", "siemens"),
        ("Spotify, S.A.", "spotify"),
        ("Foo & Bar GmbH", "foo and bar"),
        ("Limited", "limited"),
        ("Rock-Star (UK) PLC", "rock star uk"),
    ],
)
def test_normalize_company_name(raw, expected):
    assert normalize_company_name(raw) == expected


def test_variants_resolve_to_one_row(db_session):
    first = get_or_create_company(db_session, "Elastic", "live")
    second = get_or_create_company(db_session, "Elastic N.V.", "live")
    assert first.id == second.id
    assert db_session.query(Company).count() == 1


def test_like_wildcards_are_literal(db_session):
    plain = get_or_create_company(db_session, "Acme Co", "live")
    underscore = get_or_create_company(db_session, "Acme_Co", "live")
    percent = get_or_create_company(db_session, "%", "live")
    assert len({plain.id, underscore.id, percent.id}) == 3


def test_origin_upgrades_to_live_but_never_downgrades(db_session):
    company = get_or_create_company(db_session, "Northwind", "demo")
    assert company.origin == "demo"
    assert get_or_create_company(db_session, "Northwind Ltd", "live").origin == "live"
    assert get_or_create_company(db_session, "Northwind", "demo").origin == "live"


def test_legacy_row_without_normalized_name_is_adopted(db_session):
    db_session.add(Company(name="Legacy Corp"))
    db_session.commit()
    company = get_or_create_company(db_session, "legacy corp", "live")
    assert company.normalized_name == "legacy corp"
    assert db_session.query(Company).count() == 1


def test_ingestion_helper_passes_origin_from_source(db_session):
    add_job(db_session, "Mockery Inc", source="mock_indeed")
    add_job(db_session, "Mockery", source="greenhouse")
    company = db_session.query(Company).one()
    assert company.origin == "live"
