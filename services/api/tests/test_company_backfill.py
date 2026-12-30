from __future__ import annotations

from company_helpers import add_job

from app.models import Company, Job
from app.scripts.backfill_companies import backfill


def _legacy(db):  # type: ignore[no-untyped-def]
    """Rows as they exist before migration 0013: no normalized_name, default origin, duplicate variants."""
    a, b, c = Company(name="Elastic"), Company(name="Elastic N.V."), Company(name="Demo Only")
    db.add_all([a, b, c])
    db.flush()
    rows = [
        Job(company_id=a.id, source="greenhouse", title="A", description="d", status="open", country_code="GB"),
        Job(company_id=b.id, source="lever", title="B", description="d", status="open", country_code="GB"),
        Job(company_id=b.id, source="lever", title="C", description="d", status="open", country_code="DE"),
        Job(company_id=c.id, source="manual", title="D", description="d", status="open"),
    ]
    db.add_all(rows)
    db.commit()
    return a.id, b.id, c.id


def test_dry_run_reports_and_writes_nothing(db_session):
    a, b, c = _legacy(db_session)
    result = backfill(db_session, apply=False)
    db_session.rollback()
    assert result["applied"] is False and result["merged"] == 0
    assert result["would_change"]["normalized_name"] == 3
    assert result["duplicate_groups"] == [{"normalized_name": "elastic", "ids": [a, b], "names": ["Elastic", "Elastic N.V."]}]
    assert db_session.query(Company).count() == 3
    assert all(company.normalized_name is None and company.origin == "demo" for company in db_session.query(Company))
    assert db_session.query(Job).filter(Job.company_id == b).count() == 2


def test_apply_merges_duplicates_and_recomputes_origin(db_session):
    a, b, c = _legacy(db_session)
    result = backfill(db_session, apply=True)
    db_session.commit()
    assert result["merged"] == 1
    companies = {company.name: company for company in db_session.query(Company)}
    assert set(companies) == {"Elastic", "Demo Only"}
    assert companies["Elastic"].id == a and companies["Elastic"].origin == "live" and companies["Elastic"].normalized_name == "elastic"
    assert companies["Elastic"].hq_country == "GB"
    assert db_session.query(Job).filter(Job.company_id == a).count() == 3
    assert companies["Demo Only"].origin == "demo"
    assert backfill(db_session, apply=True)["merged"] == 0


def test_mock_origin_is_computed(db_session):
    add_job(db_session, "Mockery", source="mock_indeed")
    company = db_session.query(Company).one()
    company.origin = "demo"
    db_session.commit()
    backfill(db_session, apply=True)
    assert db_session.query(Company).one().origin == "mock"


def test_backfill_fills_missing_website_from_registry_without_overwriting(db_session):
    db_session.add_all([Company(name="Monzo"), Company(name="Wise", website="https://custom.example"), Company(name="Unlisted Synthetic")])
    db_session.commit()
    assert backfill(db_session, apply=False)["would_change"]["website"] == 1
    db_session.rollback()
    assert backfill(db_session, apply=True)["changed"]["website"] == 1
    db_session.commit()
    assert {c.name: c.website for c in db_session.query(Company)} == {"Monzo": "https://monzo.com", "Wise": "https://custom.example", "Unlisted Synthetic": None}
