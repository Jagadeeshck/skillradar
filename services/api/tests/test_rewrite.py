from __future__ import annotations

import logging

import pytest
from doc_helpers import sample_content

from app.services.rewrite import apply_at_path, generate_suggestions, get_at_path, order_skills, rules_bullet, rules_summary, strip_name_tokens


@pytest.mark.parametrize(
    ("text", "ended", "variant", "expected"),
    [
        ("Responsible for managing the billing service", True, "en-GB", "Managed the billing service"),
        ("I designed the reporting API", True, "en-GB", "Designed the reporting API"),
        ("Manage the release process", True, "en-GB", "Managed the release process"),
        ("Manage the release process", False, "en-GB", "Manage the release process"),
        ("Organized the support rota", True, "en-GB", "Organised the support rota"),
        ("Organised the support rota", True, "en-US", "Organized the support rota"),
        ("Basically reduced costs", True, "en-GB", "Reduced costs"),
        ("Built a data pipeline", True, "en-GB", "Built a data pipeline"),
    ],
)
def test_rules_bullet(text, ended, variant, expected) -> None:  # type: ignore[no-untyped-def]
    after, reasons = rules_bullet(text, ended, variant)
    assert after == expected
    assert bool(reasons) == (after != text)


def test_rules_summary_uses_only_source_facts() -> None:
    text, reason = rules_summary(sample_content(), None)  # type: ignore[misc]
    assert text.startswith("Senior Backend Engineer with ") and "Docker" in text and "Rebuilt" in reason


def test_rules_summary_none_when_no_facts() -> None:
    assert rules_summary({"experience": [], "skills": []}, None) is None


def test_skills_reorder_moves_target_skills_first_without_adding() -> None:
    target = {"keywords": [{"name": "Kubernetes", "weight": 3}, {"name": "Go", "weight": 2}]}
    ordered = order_skills(["Docker", "Python", "Kubernetes"], target)
    assert ordered[0] == "Kubernetes" and sorted(ordered) == ["Docker", "Kubernetes", "Python"]


def test_metric_tips_are_advice_not_text() -> None:
    suggestions, tips = generate_suggestions(sample_content(), variant="en-GB")
    assert tips and all(t["path"].startswith("experience.") for t in tips)
    assert not any("Add a number" in s["after"] for s in suggestions)


def test_path_helpers_round_trip() -> None:
    content = sample_content()
    assert get_at_path(content, "experience.1.bullets.0") == "Migrated 12 services to Kubernetes"
    updated = apply_at_path(content, "experience.1.bullets.0", "Moved 12 services to Kubernetes")
    assert get_at_path(updated, "experience.1.bullets.0") == "Moved 12 services to Kubernetes"
    assert get_at_path(content, "experience.1.bullets.0") == "Migrated 12 services to Kubernetes"
    assert get_at_path(content, "experience.9.bullets.0") is None
    with pytest.raises(ValueError):
        apply_at_path(content, "contact.email", "x")


class FakeLLM:
    name = "fake"

    def __init__(self, text: str | None = None, error: Exception | None = None) -> None:
        self.text, self.error, self.prompts = text, error, []  # type: ignore[var-annotated]

    def complete_json(self, prompt, schema):  # type: ignore[no-untyped-def]
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return {"text": self.text}


def test_fabricated_ai_text_is_blocked_and_replaced_by_rules() -> None:
    llm = FakeLLM("Led the Initech platform on Kafka and earned an MBA")
    suggestions, _ = generate_suggestions(sample_content(), variant="en-GB", use_ai=True, llm=llm)
    assert llm.prompts
    assert suggestions and all(s["mode"] == "rules" for s in suggestions)
    assert not any("Initech" in s["after"] or "Kafka" in s["after"] for s in suggestions)
    bullet = next(s for s in suggestions if s["path"] == "experience.0.bullets.0")
    assert bullet["after"] == "Managed FastAPI services handling 2 million requests a day"


def test_valid_ai_text_is_used_and_marked() -> None:
    llm = FakeLLM("Managed FastAPI services for 2 million requests a day")
    suggestions, _ = generate_suggestions(sample_content(), variant="en-GB", use_ai=True, llm=llm)
    assert any(s["mode"] == "ai" and s["status"] == "pending" for s in suggestions)


def test_ai_is_not_called_unless_requested() -> None:
    llm = FakeLLM("anything")
    generate_suggestions(sample_content(), variant="en-GB", use_ai=False, llm=llm)
    assert llm.prompts == []


def test_ai_failure_falls_back_and_logs_only_class_and_provider(caplog: pytest.LogCaptureFixture) -> None:
    llm = FakeLLM(error=TimeoutError("Alex Example alex.example@example.test timed out"))
    with caplog.at_level(logging.WARNING, logger="skillradar.ai"):
        suggestions, _ = generate_suggestions(sample_content(), variant="en-GB", use_ai=True, llm=llm)
    assert suggestions and all(s["mode"] == "rules" for s in suggestions)
    assert "TimeoutError" in str(caplog.records[0].__dict__.get("error_class"))
    assert "alex.example" not in caplog.text and "Alex" not in caplog.text


def test_cloud_fallback_receives_no_email_phone_or_name() -> None:
    content = sample_content()
    content["experience"][0]["bullets"].append("Mentored Alex Example (alex.example@example.test, 07700 900123) on Kubernetes, see https://linkedin.com/in/alex-example")
    content["summary"] = "Alex Example, reachable on alex.example@example.test or 07700 900123, builds backend services."
    recorder = FakeLLM("Mentored colleagues on Kubernetes")
    generate_suggestions(content, variant="en-GB", use_ai=True, llm=None, fallback=recorder, names=["Alex Example", "Test User"])
    assert recorder.prompts
    joined = "\n".join(recorder.prompts)
    for secret in ("alex", "07700", "@", "example.test", "linkedin"):
        assert secret not in joined.lower()


def test_strip_name_tokens() -> None:
    assert strip_name_tokens("Mentored Łukasz Nowak daily", ["Łukasz Nowak"]) == "Mentored daily"
