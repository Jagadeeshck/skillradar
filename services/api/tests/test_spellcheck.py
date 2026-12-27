from __future__ import annotations
from app.services.spellcheck import check_text, classify_variant
def _words(issues, kind=None):
    return {i.word.lower() for i in issues if kind is None or i.kind == kind}
def test_colour_accepted_in_gb_and_reported_as_variant_in_us() -> None:
    text = "The colour scheme was reviewed and the team organised the behaviour tests."
    gb = check_text(text, "en-GB")
    assert not _words(gb, "spelling") and not _words(gb, "variant")
    us = check_text(text, "en-US")
    assert {"colour", "organised", "behaviour"} <= _words(us, "variant")
    assert not _words(us, "spelling")
    colour = next(i for i in us if i.word == "colour")
    assert colour.suggestions == ["color"] and text[colour.offset : colour.offset + colour.length] == "colour"
def test_us_spelling_reported_in_gb() -> None:
    gb = check_text("We optimize the center and analyze data for the organization.", "en-GB")
    variants = {i.word.lower(): i.suggestions for i in gb if i.kind == "variant"}
    assert variants["optimize"] == ["optimise"] and variants["center"] == ["centre"] and variants["analyze"] == ["analyse"]
    assert variants["organization"] == ["organisation"]
    assert not _words(check_text("We optimize the center.", "en-US"))
def test_size_and_prize_are_not_variants() -> None:
    assert classify_variant("size") is None and classify_variant("prize") is None
def test_typos_flagged_with_suggestions() -> None:
    issues = check_text("Fixed teh bug and did not recieve feedback.", "en-GB")
    spelling = {i.word: i.suggestions for i in issues if i.kind == "spelling"}
    assert "the" in spelling["teh"] and "receive" in spelling["recieve"]
    assert all(len(s) <= 3 for s in spelling.values())
def test_taxonomy_and_tech_terms_not_flagged() -> None:
    text = "Deployed Kubernetes and FastAPI services with Terraform, dbt, OpenSearch and a Dockerfile in a multi-region setup."
    assert check_text(text, "en-GB") == []
def test_extra_terms_and_skipped_tokens() -> None:
    text = "Built zorbflux tooling, see https://example.test/page, mail a@example.test, used node.js and C++ plus iPhone and NASA."
    flagged = _words(check_text(text, "en-GB"), "spelling")
    assert "zorbflux" in flagged
    assert not _words(check_text(text, "en-GB", extra_terms=["Zorbflux"]), "spelling")
    assert not flagged & {"example", "node.js", "iphone", "nasa"}
def test_proper_nouns_mid_sentence_skipped() -> None:
    assert not _words(check_text("Worked with Zxqvile and Brontavia on payments.", "en-GB"), "spelling")
def test_repeated_word_and_articles() -> None:
    issues = check_text("We shipped the the release as a engineer and an developer, a university, an hour.", "en-GB")
    messages = [i.message for i in issues if i.kind == "grammar"]
    assert "Repeated word 'the'." in messages
    assert "Use 'an' before 'engineer'." in messages and "Use 'a' before 'developer'." in messages
    assert not any("university" in m or "hour" in m for m in messages)
def test_first_person_double_space_and_passive() -> None:
    issues = check_text("I was responsible for  releases and my team.", "en-GB")
    messages = " ".join(i.message for i in issues)
    assert "first-person" in messages and "Use a single space." in messages and "Passive wording" in messages
    assert not any(i.word == "I" for i in check_text("Tuned I/O for disks.", "en-GB"))
def test_lowercase_sentence_start() -> None:
    issues = check_text("- built the pipeline for billing\nShipped it. then monitored it closely", "en-GB")
    assert [i.word for i in issues if i.message.startswith("Start the sentence")] == ["built", "then"]
def test_tense_per_role() -> None:
    structure = {"experience": [{"current": False, "bullets": ["Manage a team of four", "Led the migration"]}, {"current": True, "bullets": ["Manage releases", "Lead standups", "Built dashboards"]}]}
    text = "Manage a team of four\nLed the migration\nManage releases\nLead standups\nBuilt dashboards"
    grammar = [i for i in check_text(text, "en-GB", structure=structure) if i.kind == "grammar" and ("past tense" in i.message or "present tense" in i.message)]
    assert any(i.word == "Manage" and i.suggestions == ["Managed"] for i in grammar)
    assert any(i.word == "Built" for i in grammar)
def test_invalid_variant_rejected() -> None:
    import pytest
    with pytest.raises(ValueError):
        check_text("text", "fr-FR")
