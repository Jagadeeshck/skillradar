from __future__ import annotations

import pytest
from doc_helpers import sample_content

from app.services import screening
from app.services.screening import ScreeningContext, draft_answers


def ctx(**overrides) -> ScreeningContext:  # type: ignore[no-untyped-def]
    values = {
        "content": sample_content(),
        "job_title": "Backend Engineer",
        "company": "Acme",
        "country_code": "GB",
        "job_skills": [(3, "Python"), (2, "Docker"), (1, "Rust")],
        "profile": {},
        "needs_sponsorship": False,
        "salary_floor": None,
        "currency": "GBP",
        "work_modes": [],
    }
    values.update(overrides)
    return ScreeningContext(**values)


def by_key(answers):  # type: ignore[no-untyped-def]
    return {a["key"]: a for a in answers}


def test_every_bank_question_gets_an_entry_and_never_answer_keys_are_absent():
    answers = draft_answers(ctx())
    assert [a["key"] for a in answers] == [q["key"] for q in screening.load_bank()["questions"]]
    assert not {a["key"] for a in answers} & set(screening.never_answer_keys())


def test_missing_facts_are_never_guessed():
    answers = by_key(draft_answers(ctx()))
    for key in ("right_to_work", "notice_period", "earliest_start", "salary_expectation", "relocation", "work_mode_preference"):
        assert answers[key]["answer"] is None
        assert answers[key]["needs_input"] is True


def test_cv_answers_come_from_the_base_cv():
    answers = by_key(draft_answers(ctx()))
    assert answers["current_title"]["answer"] == "Senior Backend Engineer"
    assert answers["current_employer"]["answer"] == "Acme Synthetic Ltd"
    assert answers["years_experience"]["answer"].endswith("years")
    assert answers["key_skills_for_role"]["answer"] == "My relevant skills for this role are Python and Docker."
    assert "Rust" not in answers["key_skills_for_role"]["answer"]
    assert answers["why_this_role"]["answer"].startswith("I am interested in the Backend Engineer role at Acme")
    for key in ("current_title", "current_employer", "years_experience", "key_skills_for_role", "why_this_role"):
        assert answers[key]["guardrail"]["checked"] is True and answers[key]["guardrail"]["ok"] is True


def test_profile_and_preference_answers_are_used_as_typed():
    answers = by_key(
        draft_answers(
            ctx(
                profile={"right_to_work": {"GB": "Yes, UK citizen"}, "notice_period": "1 month", "willing_to_relocate": False, "links": ["https://example.test/me"]},
                needs_sponsorship=True,
                salary_floor=60000,
                work_modes=["remote", "hybrid"],
            )
        )
    )
    assert answers["right_to_work"]["answer"] == "Yes, UK citizen"
    assert answers["right_to_work"]["source"] == "profile"
    assert answers["notice_period"]["answer"] == "1 month"
    assert answers["relocation"]["answer"] == "No"
    assert answers["requires_sponsorship"]["answer"] == "Yes"
    assert answers["salary_expectation"]["answer"] == "GBP 60,000 minimum per year"
    assert answers["work_mode_preference"]["answer"] == "remote, hybrid"
    assert answers["profile_links"]["answer"] == "https://example.test/me"


def test_right_to_work_is_per_country():
    answers = by_key(draft_answers(ctx(country_code="DE", profile={"right_to_work": {"GB": "Yes"}})))
    assert answers["right_to_work"]["needs_input"] is True


def test_free_text_answers_need_shared_skills():
    answers = by_key(draft_answers(ctx(job_skills=[(3, "Rust")])))
    assert answers["key_skills_for_role"]["needs_input"] is True
    assert answers["why_this_role"]["needs_input"] is True


def test_fabricated_employer_in_an_answer_is_blocked(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(screening.BUILDERS, "why_this_role", lambda c: ("Initech built the pipeline and I led it.", True))
    answers = by_key(draft_answers(ctx(), known_names=frozenset({"initech"})))
    assert answers["why_this_role"]["answer"] is None
    assert answers["why_this_role"]["needs_input"] is True
    assert answers["why_this_role"]["guardrail"]["ok"] is False
    assert any(v["kind"] == "employer" for v in answers["why_this_role"]["guardrail"]["violations"])


def test_fabricated_skill_in_an_answer_is_blocked(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(screening.BUILDERS, "key_skills_for_role", lambda c: ("My relevant skills are Kafka.", True))
    answers = by_key(draft_answers(ctx()))
    assert answers["key_skills_for_role"]["answer"] is None
