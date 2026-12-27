"""Offline validation of app/data/interview_bank.json (no database, no network)."""
from __future__ import annotations
from collections import Counter
from app.services.classifier import SKILL_CATALOG
from app.services.interview import load_bank, question_index
from app.services.resume_parser import ROLE_FAMILIES
def _points_ok(points: list) -> bool:
    return 3 <= len(points) <= 4 and all(isinstance(p, list) and p and all(isinstance(s, str) and s == s.lower() and s.strip() for s in p) for p in points)
def test_bank_file_is_valid_offline():
    bank = load_bank()
    assert set(bank) == {"version", "technical", "generic", "behavioural"}
    keys = [item["key"] for item in [*bank["technical"], *bank["generic"], *bank["behavioural"]]]
    assert len(keys) == len(set(keys))
    assert all(len(key) <= 60 for key in keys)
    per_skill = Counter(item["skill"] for item in bank["technical"])
    for skill in SKILL_CATALOG:
        assert per_skill[skill] >= 3, skill
    assert set(per_skill) <= set(SKILL_CATALOG)
    for item in [*bank["technical"], *bank["generic"]]:
        assert item["question"].strip().endswith(("?", ".")), item["key"]
        assert _points_ok(item["expected_points"]), item["key"]
    assert {item["role_family"] for item in bank["generic"]} == set(ROLE_FAMILIES)
    assert Counter(item["role_family"] for item in bank["generic"]).most_common()[-1][1] >= 2
def test_eight_behavioural_competencies():
    behavioural = load_bank()["behavioural"]
    assert len(behavioural) == 8
    for item in behavioural:
        assert item["prompt"].startswith("Tell me about a time you ")
        assert item["keywords"] and all(k == k.lower() for k in item["keywords"])
def test_question_index_kinds():
    index = question_index()
    assert index["python-1"]["kind"] == "technical"
    assert index["star-teamwork"]["kind"] == "behavioural"
