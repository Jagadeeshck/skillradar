from __future__ import annotations
import pytest
from doc_helpers import sample_content
from seeker_helpers import make_job
from app.services import letters
from app.services.guardrail import build_source_facts, check_generated
from app.services.letters import LetterGuardrailError, generate_letter, letter_context
class _Fake:
    name = "fake"
    def __init__(self, reply):
        self.reply = reply
        self.prompts: list[str] = []
    def complete_json(self, prompt, schema):
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply
@pytest.fixture
def job(db_session):
    return make_job(
        db_session, title="Platform Engineer", company="Globex Test Ltd",
        skills=[("Python", True, True), ("Kafka", False, True), ("Kubernetes", False, False)],
    )
@pytest.mark.parametrize("kind", ["cover_letter", "recruiter_email"])
def test_template_passes_guardrail_and_only_uses_held_skills(job, kind):
    content = sample_content()
    subject, body, mode, guardrail = generate_letter(kind, content, job)
    assert mode == "rules" and guardrail == {"ok": True, "violations": []}
    assert "Platform Engineer" in subject and "Globex Test Ltd" in body
    assert "Python" in body and "Kubernetes" in body
    assert "Kafka" not in body
    assert body.startswith("Dear Hiring Team,") and body.rstrip().endswith("Alex Example")
    assert "{{" not in body
def test_context_uses_current_title_years_and_top_skills(job):
    ctx = letter_context(sample_content(), job)
    assert ctx["recent_title"] == "Senior Backend Engineer" and ctx["years"] >= 5
    assert ctx["skills"] == ["Python", "Kubernetes"]
def test_job_without_company_still_generates(db_session):
    job = make_job(db_session, title="Data Engineer", company="Temp")
    job.company = None
    db_session.commit()
    _, body, _, guardrail = generate_letter("cover_letter", sample_content(), job)
    assert guardrail["ok"] and " at " not in body.split("\n\n")[1]
@pytest.mark.parametrize("injected", ["Initech", "Kafka"])
def test_injected_fabrication_is_caught(job, monkeypatch, injected):
    content = sample_content()
    ctx = letter_context(content, job)
    text = f"I led the {injected} migration."
    assert not check_generated(text, build_source_facts(content), allow=letters.allowed_terms(ctx)).ok
    monkeypatch.setitem(letters._TEMPLATES, "cover_letter", lambda c: ("Application", f"Dear Hiring Team,\n\nI led the {injected} migration.\n\nYours faithfully,\nAlex Example"))
    with pytest.raises(LetterGuardrailError) as raised:
        generate_letter("cover_letter", content, job)
    assert raised.value.kinds
    assert injected not in str(raised.value)
def test_fake_llm_with_fabricated_claims_falls_back_to_template(job):
    fabricated = {"subject": "Application", "body": "Dear Hiring Team,\n\nI was CTO at Initech for 12 years and I am a certified Kafka expert with a PhD.\n\nYours faithfully,\n{{NAME}}"}
    fake = _Fake(fabricated)
    subject, body, mode, guardrail = generate_letter("cover_letter", sample_content(), job, use_ai=True, llm=fake)
    assert mode == "rules" and guardrail["ok"] and "Initech" not in body and fake.prompts
def test_valid_ai_letter_is_used_and_name_filled_locally(job):
    reply = {
        "subject": "Application for Platform Engineer",
        "body": "Dear Hiring Team,\n\nI am applying for the Platform Engineer role at Globex Test Ltd. I have experience with Python and Kubernetes.\n\nKind regards,\n{{NAME}}",
    }
    fake = _Fake(reply)
    subject, body, mode, guardrail = generate_letter("cover_letter", sample_content(), job, use_ai=True, llm=fake, names=["Alex Example"])
    assert mode == "ai" and guardrail["ok"] and body.endswith("Alex Example")
    prompt = fake.prompts[0]
    assert "Alex" not in prompt and "Example" not in prompt and "example.test" not in prompt and "Acme" not in prompt
def test_ai_failures_fall_back(job):
    for reply in (RuntimeError("down"), {"subject": "x", "body": "short"}, {"body": "Dear Hiring Team,\n\n" + "x" * 80 + "\n\nKind regards,\n{{NAME}}{{NAME}}"}):
        _, _, mode, _ = generate_letter("cover_letter", sample_content(), job, use_ai=True, llm=_Fake(reply), fallback=_Fake(RuntimeError("down")))
        assert mode == "rules"


@pytest.mark.parametrize("kind", ["cover_letter", "recruiter_email"])
def test_rules_templates_pass_with_known_names(job, kind):
    known = frozenset({"globex test ltd", "acme synthetic ltd", "example labs", "initech"})
    subject, body, mode, guardrail = generate_letter(kind, sample_content(), job, known_names=known)
    assert mode == "rules" and guardrail["ok"], (subject, body)


def test_known_employer_in_letter_is_caught(job, monkeypatch):
    known = frozenset({"initech", "globex test ltd"})
    monkeypatch.setitem(letters._TEMPLATES, "cover_letter", lambda c: ("Application", "Dear Hiring Team,\n\nInitech trained me well.\n\nYours faithfully,\nAlex Example"))
    with pytest.raises(LetterGuardrailError) as raised:
        generate_letter("cover_letter", sample_content(), job, known_names=known)
    assert "employer" in raised.value.kinds or "proper_noun" in raised.value.kinds


def test_letter_names_latest_employer_title_and_one_verbatim_bullet(job):
    content = sample_content()
    _, body, mode, guardrail = generate_letter("cover_letter", content, job)
    assert mode == "rules" and guardrail["ok"]
    assert "Most recently I worked as Senior Backend Engineer at Acme Synthetic Ltd." in body
    assert "Example Labs" not in body
    bullets = content["experience"][0]["bullets"]
    assert sum(b.rstrip(".") in body for b in bullets) == 1
    result = check_generated(body, build_source_facts(content), allow=letters.allowed_terms(letter_context(content, job)))
    assert result.ok and not result.violations


def test_bullet_prefers_a_skill_the_job_asks_for_and_is_cut_at_200(job):
    content = sample_content()
    content["experience"][0]["bullets"] = ["Wrote documentation", "Tuned Kubernetes clusters " + "carefully " * 30]
    ctx = letter_context(content, job)
    assert ctx["recent_bullet"].startswith("Tuned Kubernetes") and len(ctx["recent_bullet"]) <= 200
    _, body, _, guardrail = generate_letter("cover_letter", content, job)
    assert guardrail["ok"] and "Tuned Kubernetes" in body


def test_resume_without_experience_has_no_new_sentence(job):
    content = sample_content()
    content["experience"] = []
    _, body, _, guardrail = generate_letter("cover_letter", content, job)
    assert guardrail["ok"] and "Most recently" not in body and "In that role" not in body


def test_ai_letter_inventing_an_employer_falls_back_to_the_template(job):
    invented = {"subject": "Application", "body": "Dear Hiring Team,\n\nMost recently I worked as Senior Backend Engineer at Initech, where I led the platform.\n\nYours faithfully,\n{{NAME}}"}
    _, body, mode, guardrail = generate_letter("cover_letter", sample_content(), job, use_ai=True, llm=_Fake(invented))
    assert mode == "rules" and guardrail["ok"] and "Initech" not in body and "Acme Synthetic Ltd" in body


def test_unsafe_bullet_is_dropped_but_the_letter_still_generates(job, monkeypatch):
    content = sample_content()
    original = letters.check_letter
    calls = []
    def flaky(subject, body, c, ctx, known_names=None):
        calls.append(ctx.get("recent_bullet"))
        return original(subject, body + (" Initech" if ctx.get("recent_bullet") else ""), c, ctx, known_names)
    monkeypatch.setattr(letters, "check_letter", flaky)
    _, body, _, guardrail = generate_letter("cover_letter", content, job)
    assert calls[0] and calls[-1] is None and "In that role" not in body and guardrail["ok"]
