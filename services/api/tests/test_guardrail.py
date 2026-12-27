from __future__ import annotations

import pytest
from doc_helpers import sample_content

from app.services import rewrite
from app.services.guardrail import build_source_facts, check_generated, experience_years


@pytest.fixture
def facts():  # type: ignore[no-untyped-def]
    return build_source_facts(sample_content())


def _values(result, kind=None):  # type: ignore[no-untyped-def]
    return {v["value"] for v in result.violations if kind is None or v["kind"] == kind}


@pytest.mark.parametrize(
    ("text", "kind", "value"),
    [
        ("Led platform work at Initech for two teams", "proper_noun", "Initech"),
        ("Streamed events with Kafka", "skill", "Kafka"),
        ("Streamed events with Kafka", "tech_term", "kafka"),
        ("Rewrote the tooling in Rust", "tech_term", "rust"),
        ("Migrated 12 services in 2019", "year", "2019"),
        ("Started in Mar 2020 on the platform", "month_year", "Mar 2020"),
        ("Cut costs by 45%", "percentage", "45%"),
        ("Cut costs by £40,000", "currency", "£40,000"),
        ("Managed 37 engineers", "number", "37"),
        ("Completed an MSc alongside the role", "degree", "MSc"),
        ("Worked as a Principal Engineer", "job_title", "Principal Engineer"),
        ("Promoted to engineering manager", "job_title", "manager"),
        ("Chartered engineer delivering services", "qualification", "chartered"),
        ("Certified in cloud security", "qualification", "certified"),
        ("Fluent in German", "qualification", "fluent in german"),
    ],
)
def test_fabrication_is_flagged(facts, text, kind, value) -> None:  # type: ignore[no-untyped-def]
    result = check_generated(text, facts)
    assert not result.ok
    assert value in _values(result, kind)


def test_facts_from_the_source_are_allowed(facts) -> None:  # type: ignore[no-untyped-def]
    for text in (
        "Migrated 12 services to Kubernetes",
        "Managed FastAPI services handling 2 million requests a day",
        "Reduced cloud costs by £30,000 a year",
        "Started in Mar 2021 as a Senior Backend Engineer",
        "Studied for a BSc at Example University in 2017",
    ):
        assert check_generated(text, facts).ok, text


def test_allow_list_admits_job_company_and_title(facts) -> None:  # type: ignore[no-untyped-def]
    text = "I am applying for the Staff Engineer role at Globex"
    assert not check_generated(text, facts).ok
    assert check_generated(text, facts, allow=["Globex", "Staff Engineer"]).ok


def test_clean_rules_rewrite_has_no_violations() -> None:
    content = sample_content()
    suggestions, _ = rewrite.generate_suggestions(content, variant="en-GB")
    assert suggestions
    assert all(s["status"] == "pending" and s["guardrail"]["ok"] for s in suggestions)


def test_mutation_injected_employer_and_skill_are_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rewrite, "rules_bullet", lambda text, ended, variant: ("Led the Initech migration to Kafka", ["injected"]))
    suggestions, _ = rewrite.generate_suggestions(sample_content(), variant="en-GB")
    bullets = [s for s in suggestions if s["path"].startswith("experience")]
    assert bullets and all(s["status"] == "blocked" for s in bullets)
    kinds = {(v["kind"], v["value"]) for v in bullets[0]["guardrail"]["violations"]}
    assert ("proper_noun", "Initech") in kinds and ("skill", "Kafka") in kinds


def test_experience_years_merges_overlaps() -> None:
    content = {"experience": [{"start": "Jan 2015", "end": "Dec 2017"}, {"start": "Jan 2016", "end": "Dec 2016"}, {"start": "Jan 2019", "end": "Dec 2019"}]}
    assert round(experience_years(content), 1) == 3.9 or round(experience_years(content), 1) == 3.8
