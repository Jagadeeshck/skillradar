from __future__ import annotations

from app.services.benefits import extract_benefits


def test_benefit_needs_two_jobs_or_a_fifth_of_jobs():
    texts = ["We offer a pension scheme."] + ["Build things."] * 9
    assert extract_benefits(texts) == []  # 1 of 10 jobs = 10%
    two = ["Pension and 30 days holiday."] * 2 + ["Build things."] * 18
    assert {b["key"] for b in extract_benefits(two)} == {"pension", "leave"}
    fifth = ["Great equity package."] + ["Build things."] * 4
    assert [b["key"] for b in extract_benefits(fifth)] == ["equity"]


def test_counts_evidence_and_taxonomy():
    texts = [
        "Intro text. We are remote-first and offer unlimited holiday. More text.",
        "Competitive salary, 5% pension contribution and private medical insurance.",
        "Learning budget of 1000 per year. Enhanced parental leave. Annual bonus.",
        "Stock options and flexible working hours.",
    ]
    found = {b["key"]: b for b in extract_benefits(texts)}
    assert found["remote_policy"]["jobs"] == 1 and found["remote_policy"]["share"] == 0.25
    assert "remote-first" in found["remote_policy"]["evidence"]
    assert {"pension", "leave", "health", "learning_budget", "parental_leave", "bonus", "equity", "flexible_hours"} == set(found) - {"remote_policy"}
    assert all(len(b["evidence"]) <= 160 for b in found.values())


def test_evidence_never_contains_contact_details():
    text = "Email jobs@example.com or visit https://x.example.org about our pension plan on +44 20 7946 0958."
    (item,) = extract_benefits([text, text])
    assert "@" not in item["evidence"] and "https" not in item["evidence"] and "7946" not in item["evidence"]


def test_empty_input():
    assert extract_benefits([]) == []
    assert extract_benefits([None, ""]) == []
