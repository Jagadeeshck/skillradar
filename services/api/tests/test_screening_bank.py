"""Offline validation of app/data/screening_questions.json (no database, no network)."""
from __future__ import annotations

from app.services.screening import BUILDERS, SOURCES, load_bank

EXPECTED_KEYS = {
    "right_to_work", "requires_sponsorship", "notice_period", "earliest_start", "salary_expectation", "relocation",
    "work_mode_preference", "years_experience", "current_title", "current_employer", "key_skills_for_role", "why_this_role", "profile_links",
}
NEVER = {"diversity", "eeo", "disability", "veteran", "criminal_record", "clearance"}


def test_bank_has_exactly_the_planned_questions():
    bank = load_bank()
    keys = [q["key"] for q in bank["questions"]]
    assert len(keys) == len(set(keys))
    assert set(keys) == EXPECTED_KEYS


def test_every_question_is_well_formed():
    for question in load_bank()["questions"]:
        assert question["builder"] in BUILDERS
        assert question["source"] in SOURCES
        assert question["label"].strip()
        patterns = question["label_patterns"]
        assert patterns and all(p == p.lower() and p.strip() for p in patterns)


def test_never_answer_categories_are_listed_and_not_answerable():
    bank = load_bank()
    never = {q["key"] for q in bank["never_answer"]}
    assert never == NEVER
    assert never.isdisjoint({q["key"] for q in bank["questions"]})
    for entry in bank["never_answer"]:
        assert entry["label_patterns"] and all(p == p.lower() for p in entry["label_patterns"])


def test_no_pattern_is_claimed_by_both_lists():
    bank = load_bank()
    answerable = {p for q in bank["questions"] for p in q["label_patterns"]}
    refused = {p for q in bank["never_answer"] for p in q["label_patterns"]}
    assert answerable.isdisjoint(refused)
