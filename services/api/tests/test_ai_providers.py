from __future__ import annotations

import json
import logging

import httpx

from app.ai.embeddings import HashingFakeEmbeddings, build_embedding_text
from app.ai.gemini import GeminiProvider
from app.ai.ollama import OllamaProvider
from app.ai.redact import redact_text
from app.services.resume_parser import BasicResumeParser, StructuredResumeParser

PII_RESUME = """Alex Example
alex.example@example.test | +1 (555) 010-0199 | https://linkedin.com/in/alex-example
12 Synthetic Street, Testville
Senior Backend Engineer, Acme Synthetic Corp, Jan 2016 - Present
Built Python, Kubernetes, Terraform, AWS and PostgreSQL services.
Bachelor of Science in Computer Science, Example University
"""
THIN_RESUME = "Alex Example\nalex.example@example.test\nWorked on various projects and kept things running.\n"
GOOD_JSON = {"skills": ["python", "Kubernetes", "NotARealSkill"], "titles": ["Senior Backend Engineer"], "years_experience": 10, "education": [], "seniority": "Senior"}


def _ollama(handler) -> OllamaProvider:  # type: ignore[no-untyped-def]
    return OllamaProvider("http://ollama.test", "m", 5, transport=httpx.MockTransport(handler))


def _ollama_ok(payload: dict):  # type: ignore[no-untyped-def]
    return lambda request: httpx.Response(200, json={"message": {"content": json.dumps(payload)}})


def _gemini_ok(payload: dict, seen: list[httpx.Request]):  # type: ignore[no-untyped-def]
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]})

    return handler


def test_redact_removes_email_phone_url_and_street() -> None:
    redacted = redact_text(PII_RESUME)
    for secret in ("alex.example@example.test", "555", "linkedin.com", "Synthetic Street"):
        assert secret not in redacted
    assert "Jan 2016 - Present" in redacted and "Kubernetes" in redacted


def test_ollama_down_falls_back_to_rules() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    result = StructuredResumeParser(_ollama(down)).analyse(PII_RESUME)
    assert result.parser == "rules"
    assert "Kubernetes" in {s.name for s in result.extracted_skills}


def test_invalid_json_and_schema_fall_back_to_rules() -> None:
    bad_text = lambda request: httpx.Response(200, json={"message": {"content": "not json"}})  # noqa: E731
    bad_schema = _ollama_ok({"skills": "python", "years_experience": 999})
    assert StructuredResumeParser(_ollama(bad_text)).analyse(PII_RESUME).parser == "rules"
    assert StructuredResumeParser(_ollama(bad_schema)).analyse(PII_RESUME).parser == "rules"


def test_ollama_result_merges_catalog_skills_only() -> None:
    result = StructuredResumeParser(_ollama(_ollama_ok(GOOD_JSON))).analyse(PII_RESUME)
    names = {s.name for s in result.extracted_skills}
    assert result.parser == "ollama"
    assert "NotARealSkill" not in names and {"Python", "Kubernetes"} <= names
    assert result.years_experience == 10


def test_ollama_request_uses_json_format_and_zero_temperature_with_redacted_text() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": json.dumps(GOOD_JSON)}})

    StructuredResumeParser(_ollama(handler)).analyse(PII_RESUME)
    body = seen[0]
    assert body["options"]["temperature"] == 0 and body["stream"] is False and isinstance(body["format"], dict)
    assert "alex.example@example.test" not in json.dumps(body)


def test_high_confidence_does_not_call_fallback() -> None:
    calls: list[httpx.Request] = []
    gemini = GeminiProvider("key", "g", 5, transport=httpx.MockTransport(_gemini_ok(GOOD_JSON, calls)))
    result = StructuredResumeParser(_ollama(_ollama_ok(GOOD_JSON)), gemini, threshold=0.3).analyse(PII_RESUME)
    assert result.confidence >= 0.3 and calls == []


def test_low_confidence_calls_fallback_with_redacted_text() -> None:
    calls: list[httpx.Request] = []
    gemini = GeminiProvider("secret-key", "g", 5, transport=httpx.MockTransport(_gemini_ok(GOOD_JSON, calls)))
    llm = _ollama_ok({"skills": [], "titles": [], "years_experience": None, "education": [], "seniority": None})
    result = StructuredResumeParser(_ollama(llm), gemini, threshold=0.6).analyse(PII_RESUME + THIN_RESUME)
    assert len(calls) == 1
    sent = calls[0].content.decode()
    assert "alex.example@example.test" not in sent and "555" not in sent and "linkedin.com" not in sent
    assert calls[0].headers["x-goog-api-key"] == "secret-key" and "secret-key" not in str(calls[0].url)
    assert result.parser in {"gemini", "rules", "ollama"}


def test_fallback_disabled_is_never_called_and_fallback_failure_keeps_local() -> None:
    low = _ollama_ok({"skills": [], "titles": []})
    only_local = StructuredResumeParser(_ollama(low), None, threshold=0.99).analyse(THIN_RESUME)
    assert only_local.parser in {"ollama", "rules"}

    def boom(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    gemini = GeminiProvider("k", "g", 5, transport=httpx.MockTransport(boom))
    result = StructuredResumeParser(_ollama(low), gemini, threshold=0.99).analyse(THIN_RESUME)
    assert result.parser == only_local.parser


def test_no_pii_in_logs_on_provider_failure(caplog) -> None:  # type: ignore[no-untyped-def]
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused for alex.example@example.test")

    caplog.set_level(logging.DEBUG)
    StructuredResumeParser(_ollama(down)).analyse(PII_RESUME)
    rendered = "\n".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "alex.example@example.test" not in rendered and "Acme Synthetic" not in rendered
    assert "ConnectError" in rendered or "AIProviderError" in rendered


def test_embedding_input_is_only_skills_titles_seniority() -> None:
    analysis = BasicResumeParser().analyse(PII_RESUME)
    text = build_embedding_text([s.name for s in analysis.extracted_skills], analysis.titles, analysis.seniority)
    embedder = HashingFakeEmbeddings()
    vectors = embedder.embed([text])
    assert len(vectors[0]) == embedder.dim
    for private in ("alex.example", "555", "Synthetic Street", "Example University"):
        assert private not in embedder.inputs[0]
    assert "Kubernetes" in embedder.inputs[0]
