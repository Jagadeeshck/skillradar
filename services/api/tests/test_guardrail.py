from __future__ import annotations

import pytest
from doc_helpers import sample_content

from app.services import rewrite
from seeker_helpers import make_job
from app.services.guardrail import build_source_facts, check_generated, experience_years, known_company_names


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


KNOWN = frozenset({"initech", "acme synthetic ltd", "example labs", "globex", "bright data systems", "stripe", "apple", "wise"})


@pytest.mark.parametrize(
    ("text", "kind", "value"),
    [
        ("Initech built the pipeline.", "proper_noun", "Initech"),
        ("Kafka was used to stream the events.", "skill", "Kafka"),
        ("Kafka was used to stream the events.", "proper_noun", "Kafka"),
        ("Hooli shipped the platform.", "proper_noun", "Hooli"),
    ],
)
def test_sentence_initial_fabrication_is_flagged(facts, text, kind, value) -> None:  # type: ignore[no-untyped-def]
    result = check_generated(text, facts)
    assert not result.ok and value in _values(result, kind)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Initech built the pipeline.", "Initech"),
        ("worked at initech on data", "initech"),
        ("Led the INITECH migration", "INITECH"),
        ("migrated services for bright data systems last year", "bright data systems"),
        ("Rebuilt billing for Stripe", "Stripe"),
        ("rebuilt billing for stripe", "stripe"),
        ("Moved the team from Apple to the platform group", "Apple"),
    ],
)
def test_known_employer_not_in_cv_is_flagged(facts, text, value) -> None:  # type: ignore[no-untyped-def]
    result = check_generated(text, facts, known_names=KNOWN)
    assert not result.ok and value in _values(result, "employer")


@pytest.mark.parametrize("text", ["worked at initech on data", "rebuilt billing for stripe"])
def test_lowercase_employer_needs_known_names(facts, text) -> None:  # type: ignore[no-untyped-def]
    assert check_generated(text, facts).ok  # documented limit: no known_names, lower case unknown word
    assert not check_generated(text, facts, known_names=KNOWN).ok


@pytest.mark.parametrize(
    "text",
    [
        "Worked at Acme Synthetic Ltd on the platform",
        "worked at example labs on the release process",
        "Thank you for considering my application.",
        "Please let me know if you need anything else from me.",
        "I would welcome the chance to discuss how I can contribute.",
        "We shipped the Kubernetes migration.",
        "Managed the on-call rota",
        "Dear Hiring Team,",
        "Yours faithfully,\nAlex Example",
    ],
)
def test_own_employer_and_common_starters_are_allowed(facts, text) -> None:  # type: ignore[no-untyped-def]
    result = check_generated(text, facts, allow=["Hiring Team"], known_names=KNOWN)
    assert result.ok, result.violations


def test_job_company_in_allow_is_not_an_employer_violation(facts) -> None:  # type: ignore[no-untyped-def]
    text = "I am applying for the role at Globex"
    assert "Globex" in _values(check_generated(text, facts, known_names=KNOWN), "employer")
    assert check_generated(text, facts, allow=["Globex"], known_names=KNOWN).ok


@pytest.mark.parametrize("text", ["I want a wise approach to testing", "Wise choices kept the apple cart steady", "Plan the apple harvest with care"])
def test_ordinary_english_company_names_are_only_flagged_when_capitalised_mid_sentence(facts, text) -> None:  # type: ignore[no-untyped-def]
    assert "employer" not in {v["kind"] for v in check_generated(text, facts, known_names=KNOWN).violations}


def test_capitalised_ordinary_word_company_mid_sentence_is_flagged(facts) -> None:  # type: ignore[no-untyped-def]
    assert "Wise" in _values(check_generated("Integrated payments with Wise", facts, known_names=KNOWN), "employer")


def test_known_company_names_are_normalised(db_session) -> None:  # type: ignore[no-untyped-def]
    make_job(db_session, company="Initech, Ltd.")
    assert "initech ltd" in known_company_names(db_session)


@pytest.mark.parametrize("known_names", [None, KNOWN])
def test_mutation_sentence_initial_initech_is_blocked(monkeypatch: pytest.MonkeyPatch, known_names) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(rewrite, "rules_bullet", lambda text, ended, variant: ("Initech built the pipeline.", ["injected"]))
    suggestions, _ = rewrite.generate_suggestions(sample_content(), variant="en-GB", known_names=known_names)
    bullets = [s for s in suggestions if s["path"].startswith("experience")]
    assert bullets and all(s["status"] == "blocked" for s in bullets)


def test_mutation_lowercase_initech_is_blocked_with_known_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rewrite, "rules_bullet", lambda text, ended, variant: ("worked at initech on data", ["injected"]))
    suggestions, _ = rewrite.generate_suggestions(sample_content(), variant="en-GB", known_names=KNOWN)
    bullets = [s for s in suggestions if s["path"].startswith("experience")]
    assert bullets and all(s["status"] == "blocked" for s in bullets)
    assert ("employer", "initech") in {(v["kind"], v["value"]) for v in bullets[0]["guardrail"]["violations"]}


def test_rules_suggestions_still_pass_with_known_names() -> None:
    suggestions, _ = rewrite.generate_suggestions(sample_content(), variant="en-GB", known_names=KNOWN)
    assert suggestions and all(s["status"] == "pending" and s["guardrail"]["ok"] for s in suggestions)
ORDINARY = frozenset({"bright", "target", "square", "apple", "wise", "stripe"})
@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Joined Bright to lead the data team", "Bright"),
        ("worked at bright on data", "bright"),
        ("Left target for a smaller team", "target"),
        ("Moved from Square to the platform group", "Square"),
        ("Bright Ltd hired me to run the platform", "Bright Ltd"),
        ("Led work at apple", "apple"),
    ],
)
def test_invented_ordinary_word_employer_is_flagged_in_any_case_or_position(facts, text, value) -> None:  # type: ignore[no-untyped-def]
    known = ORDINARY | {"bright ltd"}
    result = check_generated(text, facts, known_names=known)
    assert any(v.lower() == value.lower() for v in _values(result, "employer")), result.violations
@pytest.mark.parametrize("text", ["Bright ideas shaped the plan", "Target audience research guided the work", "Look at the square footage", "Aim at a wise target"])
def test_ordinary_words_without_employer_context_still_pass(facts, text) -> None:  # type: ignore[no-untyped-def]
    assert "employer" not in {v["kind"] for v in check_generated(text, facts, known_names=ORDINARY).violations}
def test_ordinary_word_employer_from_source_facts_passes() -> None:
    content = sample_content()
    content["experience"][0]["employer"] = "Bright"
    source = build_source_facts(content)
    for text in ("Joined Bright to lead the data team", "worked at bright on data", "Bright hired me to run the platform"):
        assert "employer" not in {v["kind"] for v in check_generated(text, source, known_names=ORDINARY).violations}, text
