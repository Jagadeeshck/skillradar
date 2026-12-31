from __future__ import annotations

import pytest
from pydantic import ValidationError
from app.schemas.insights import CountShare, InsightsOverview, TrendItem

from app.services import insights
from insights_helpers import TODAY, salaried, seed_job


def test_compute_trends_ranks_by_share_change() -> None:
    result = insights.compute_trends({"Python": 20, "Go": 12, "Rust": 10}, {"Python": 15, "Go": 3, "Rust": 9}, 100, 100, 5)
    assert result["trend_available"] is True
    assert [i["name"] for i in result["items"]] == ["Go", "Python", "Rust"]
    assert result["items"][0]["change_pp"] == 9.0
    assert result["items"][0]["relative_growth"] == 3.0


def test_compute_trends_needs_10_current_jobs() -> None:
    result = insights.compute_trends({"Python": 20, "Go": 9}, {"Python": 10, "Go": 1}, 100, 100, 5)
    assert [i["name"] for i in result["items"]] == ["Python"]


def test_compute_trends_falls_back_without_history() -> None:
    result = insights.compute_trends({"Go": 3, "Python": 8}, {"Python": 5}, 40, 29, 5)
    assert result["trend_available"] is False
    assert result["label"] == "Most in demand (trend needs more history)"
    assert [i["name"] for i in result["items"]] == ["Python", "Go"]
    assert result["items"][0]["change_pp"] is None


def test_hot_score_ordering() -> None:
    fresh = insights.hot_score(0, 1.0, True, 50)
    older = insights.hot_score(10, 1.0, True, 50)
    no_salary = insights.hot_score(0, 1.0, False, 50)
    small_company = insights.hot_score(0, 1.0, True, 1)
    assert fresh == pytest.approx(1.0)
    assert fresh > no_salary > older or fresh > older
    assert fresh > small_company
    assert insights.hot_score(14, 0, False, 0) == 0.0
    assert insights.hot_score(30, 0, False, 0) == 0.0


def test_skill_trends_from_database(db_session) -> None:  # type: ignore[no-untyped-def]
    for _ in range(12):
        seed_job(db_session, days_ago=2, skills=["Python"])
    for _ in range(30):
        seed_job(db_session, days_ago=40, skills=["Java"])
    result = insights.skill_trends(db_session, today=TODAY)
    assert result["trend_available"] is True
    assert result["current_jobs_total"] == 12 and result["previous_jobs_total"] == 30
    assert [i["name"] for i in result["items"]] == ["Python"]


def test_skill_trends_insufficient_history(db_session) -> None:  # type: ignore[no-untyped-def]
    for _ in range(3):
        seed_job(db_session, days_ago=2, skills=["Python"])
    result = insights.skill_trends(db_session, today=TODAY)
    assert result["trend_available"] is False
    assert result["items"][0]["name"] == "Python"


def test_role_trends_use_role_family(db_session) -> None:  # type: ignore[no-untyped-def]
    for _ in range(11):
        seed_job(db_session, days_ago=3, role_family="Data Engineering")
    for _ in range(31):
        seed_job(db_session, days_ago=35, role_family="Backend Engineering")
    result = insights.role_trends(db_session, today=TODAY)
    assert result["trend_available"] is True
    assert result["items"][0]["name"] == "Data Engineering"


def test_mock_and_manual_sources_excluded(db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, source="greenhouse", skills=["Python"])
    for source in ("mock_linkedin", "mock_indeed", "manual", "csv_import", "json_import", "global_banks_watchlist"):
        seed_job(db_session, source=source, skills=["Python"])
    result = insights.overview(db_session, today=TODAY)
    assert result["open_jobs"] == 1
    assert result["top_skills"][0]["jobs"] == 1
    assert insights.data_status(db_session)["real_jobs_count"] == 1


def test_closed_jobs_not_counted_in_overview(db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, status="closed")
    assert insights.overview(db_session, today=TODAY)["open_jobs"] == 0


def test_region_and_country_filters(db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, company="UkCo")
    seed_job(db_session, company="DeCo", region="eu", country_code="DE")
    seed_job(db_session, company="NlCo", region="eu", country_code="NL")
    assert insights.overview(db_session, today=TODAY)["open_jobs"] == 3
    assert insights.overview(db_session, region="uk", today=TODAY)["open_jobs"] == 1
    assert insights.overview(db_session, region="eu", today=TODAY)["open_jobs"] == 2
    assert insights.overview(db_session, country="DE", today=TODAY)["open_jobs"] == 1
    assert {i["company"] for i in insights.top_companies(db_session, region="eu")["items"]} == {"DeCo", "NlCo"}


def test_duplicate_sources_not_double_counted(db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, duplicate_sources=[{"source": "adzuna", "external_job_id": "9", "apply_url": "https://x.test"}])
    assert insights.overview(db_session, today=TODAY)["open_jobs"] == 1
    assert insights.top_companies(db_session)["items"][0]["open_jobs"] == 1


def test_event_date_falls_back_to_first_seen_and_is_capped(db_session) -> None:  # type: ignore[no-untyped-def]
    from datetime import datetime, timezone

    seed_job(db_session, title="No posted date", posted_date=None, first_seen_at=datetime(2025, 6, 28, 12, tzinfo=timezone.utc))
    seed_job(db_session, title="Future posted", days_ago=-20)
    titles = {i["title"]: i["posted_date"] for i in insights.hot_jobs(db_session, today=TODAY)["items"]}
    assert titles["No posted date"] == "2025-06-28"
    assert titles["Future posted"] == "2025-06-30"


def test_hot_jobs_ranks_fresh_salaried_first_and_skips_old(db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, title="Old", days_ago=20, skills=["Python"])
    seed_job(db_session, title="Plain", days_ago=1, skills=["Python"])
    seed_job(db_session, title="Salaried", days_ago=1, skills=["Python"], **salaried(70000, 90000))
    items = insights.hot_jobs(db_session, today=TODAY)["items"]
    assert [i["title"] for i in items] == ["Salaried", "Plain"]
    assert items[0]["hot_score"] > items[1]["hot_score"]
    assert items[0]["currency"] == "GBP"


def test_hot_jobs_limit(db_session) -> None:  # type: ignore[no-untyped-def]
    for index in range(4):
        seed_job(db_session, title=f"J{index}")
    assert len(insights.hot_jobs(db_session, limit=2, today=TODAY)["items"]) == 2


def test_remote_and_contract_lists(db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, title="Remote one", work_mode="remote")
    seed_job(db_session, title="Contract one", employment_type="contract")
    seed_job(db_session, title="Plain")
    assert [i["title"] for i in insights.remote_jobs(db_session, today=TODAY)["items"]] == ["Remote one"]
    assert [i["title"] for i in insights.contract_jobs(db_session, today=TODAY)["items"]] == ["Contract one"]


def test_top_companies_counts_remote(db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, company="Big", work_mode="remote")
    seed_job(db_session, company="Big")
    seed_job(db_session, company="Small")
    items = insights.top_companies(db_session)["items"]
    assert items[0] == {"company": "Big", "open_jobs": 2, "remote_jobs": 1}


def _seed_salaries(db, count, currency="GBP", **fields):  # type: ignore[no-untyped-def]
    for index in range(count):
        seed_job(db, **salaried(50000 + index * 10000, currency=currency), **fields)


def test_salary_threshold_at_4_vs_5(db_session) -> None:  # type: ignore[no-untyped-def]
    _seed_salaries(db_session, 4)
    result = insights.salary_stats(db_session)
    assert result["items"][0] == {"group": "Backend Engineering", "currency": "GBP", "sample_size": 4, "status": "insufficient_data", "p25": None, "median": None, "p75": None}
    seed_job(db_session, **salaried(90000))
    item = insights.salary_stats(db_session)["items"][0]
    assert item["status"] == "ok" and item["sample_size"] == 5
    assert item["p25"] == 60000 and item["median"] == 70000 and item["p75"] == 80000


def test_salary_ignores_predicted_and_absent(db_session) -> None:  # type: ignore[no-untyped-def]
    _seed_salaries(db_session, 4)
    seed_job(db_session, **salaried(500000, source="predicted"))
    seed_job(db_session)
    seed_job(db_session, salary_min_annual=60000, salary_max_annual=60000, currency="GBP", salary_source=None)
    item = insights.salary_stats(db_session)["items"][0]
    assert item["sample_size"] == 4 and item["status"] == "insufficient_data"


def test_salary_text_source_counts(db_session) -> None:  # type: ignore[no-untyped-def]
    for _ in range(5):
        seed_job(db_session, **salaried(60000, source="text"))
    assert insights.salary_stats(db_session)["items"][0]["status"] == "ok"


def test_salary_currencies_never_mixed(db_session) -> None:  # type: ignore[no-untyped-def]
    _seed_salaries(db_session, 5, "GBP")
    _seed_salaries(db_session, 5, "EUR", region="eu", country_code="DE")
    items = insights.salary_stats(db_session)["items"]
    assert {(i["currency"], i["sample_size"]) for i in items} == {("GBP", 5), ("EUR", 5)}


def test_salary_default_permanent_only(db_session) -> None:  # type: ignore[no-untyped-def]
    for _ in range(5):
        seed_job(db_session, employment_type="contract", **salaried(80000))
    assert insights.salary_stats(db_session)["items"] == []
    assert insights.salary_stats(db_session, employment_type="contract")["items"][0]["sample_size"] == 5
    assert insights.salary_stats(db_session, employment_type="any")["items"][0]["sample_size"] == 5


def test_salary_group_by_skill_country_and_filters(db_session) -> None:  # type: ignore[no-untyped-def]
    for _ in range(5):
        seed_job(db_session, skills=["Python", "AWS"], **salaried(70000))
    by_skill = {i["group"]: i["sample_size"] for i in insights.salary_stats(db_session, group_by="skill")["items"]}
    assert by_skill == {"Python": 5, "AWS": 5}
    assert insights.salary_stats(db_session, group_by="country")["items"][0]["group"] == "GB"
    filtered = insights.salary_stats(db_session, group_by="skill", skill="AWS")["items"]
    assert {i["group"] for i in filtered} == {"Python", "AWS"}
    assert insights.salary_stats(db_session, role="Data Engineering")["items"] == []


def test_overview_counts(db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, skills=["Python"], work_mode="remote", **salaried(60000))
    seed_job(db_session, employment_type="contract", days_ago=30)
    result = insights.overview(db_session, today=TODAY)
    assert (result["open_jobs"], result["remote_jobs"], result["contract_jobs"], result["new_last_7_days"]) == (2, 1, 1, 1)
    assert result["salary_disclosed_jobs"] == 1 and result["salary_disclosed_share"] == 50.0
    assert result["top_skills"] == [{"name": "Python", "jobs": 1, "share": 50.0}]


def test_adzuna_attribution_in_data_status(db_session) -> None:  # type: ignore[no-untyped-def]
    assert insights.data_status(db_session)["attribution"] == []
    seed_job(db_session, source="adzuna")
    assert insights.data_status(db_session)["attribution"][0]["text"] == "Jobs by Adzuna"


def test_remoteok_attribution_in_data_status(db_session) -> None:  # type: ignore[no-untyped-def]
    assert insights.data_status(db_session)["attribution"] == []
    seed_job(db_session, source="remoteok", status="closed")
    assert insights.data_status(db_session)["attribution"] == []
    seed_job(db_session, source="remoteok")
    assert insights.data_status(db_session)["attribution"] == [{"text": "Jobs via Remote OK", "url": "https://remoteok.com"}]
    seed_job(db_session, source="adzuna")
    assert [a["text"] for a in insights.data_status(db_session)["attribution"]] == ["Jobs by Adzuna", "Jobs via Remote OK"]


def test_source_attribution_for_remoteok() -> None:
    from app.services.job_origin import source_attribution

    assert source_attribution("RemoteOK") == {"text": "Jobs via Remote OK", "url": "https://remoteok.com"}
    assert source_attribution("lever") is None
def test_overview_shares_are_percent_on_0_to_100_scale(db_session) -> None:  # type: ignore[no-untyped-def]
    empty = insights.overview(db_session, today=TODAY)
    assert (empty["remote_share"], empty["contract_share"], empty["salary_disclosed_share"]) == (0.0, 0.0, 0.0)
    seed_job(db_session, skills=["Python"], work_mode="remote", employment_type="contract", **salaried(60000))
    one = insights.overview(db_session, today=TODAY)
    assert (one["remote_share"], one["contract_share"], one["salary_disclosed_share"]) == (100.0, 100.0, 100.0)
    for _ in range(3):
        seed_job(db_session)
    quarter = insights.overview(db_session, today=TODAY)
    assert quarter["open_jobs"] == 4
    assert (quarter["remote_share"], quarter["contract_share"], quarter["salary_disclosed_share"]) == (25.0, 25.0, 25.0)
    assert quarter["top_skills"][0]["share"] == 25.0
    assert InsightsOverview.model_validate({**quarter}).remote_share == 25.0


def test_trend_shares_and_deltas_use_one_scale() -> None:
    result = insights.compute_trends({"Python": 50, "Go": 100, "Rust": 0}, {"Python": 100, "Go": 0}, 100, 100, 5, min_current_jobs=0)
    by_name = {item["name"]: item for item in result["items"]}
    assert (by_name["Go"]["current_share"], by_name["Go"]["previous_share"], by_name["Go"]["change_pp"]) == (100.0, 0.0, 100.0)
    assert (by_name["Python"]["current_share"], by_name["Python"]["change_pp"]) == (50.0, -50.0)
    assert by_name["Rust"]["current_share"] == 0.0
    for item in result["items"]:
        TrendItem.model_validate(item)


def test_share_schemas_reject_values_outside_0_to_100() -> None:
    base = {"name": "Go", "current_jobs": 1, "previous_jobs": 1, "previous_share": 1.0, "change_pp": 0.0}
    TrendItem.model_validate({**base, "current_share": 0})
    TrendItem.model_validate({**base, "current_share": 100})
    for bad in (-0.1, 100.1, 1727.0):
        with pytest.raises(ValidationError):
            TrendItem.model_validate({**base, "current_share": bad})
    with pytest.raises(ValidationError):
        CountShare.model_validate({"name": "Go", "jobs": 1, "share": 1780.0})
