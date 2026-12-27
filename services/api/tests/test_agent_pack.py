from __future__ import annotations

import logging

import pytest
from agent_helpers import NOW, application_count, live_job, seeker

from app.models import AgentShortlistItem, Company, ResumeDocument
from app.services import agent_shortlist as svc
from app.services import letters

FORBIDDEN_IN_LOGS = ("Alex Example", "Acme Synthetic", "Example Labs", "alex.example@example.test", "FastAPI services", "Terraform", "Immediate start", "Backend Engineer")


def first_item(db, user):  # type: ignore[no-untyped-def]
    return db.query(AgentShortlistItem).filter(AgentShortlistItem.user_id == user.id).order_by(AgentShortlistItem.rank).first()


def build(db, make_user, **prefs):  # type: ignore[no-untyped-def]
    user = seeker(db, make_user, **prefs)
    job = live_job(db)
    svc.run_for_user(db, user, NOW)
    return user, job, first_item(db, user)


def test_pack_has_every_part_and_passes_the_guardrail(db_session, make_user):
    user, job, item = build(db_session, make_user)
    pack = item.pack
    assert pack.cover_letter["body"].startswith("Dear Hiring Team,") and pack.cover_letter["guardrail"]["ok"] is True
    assert pack.recruiter_email["body"] and pack.recruiter_email["subject"] == f"Application for {job.title}"
    assert pack.interview_link == f"/interview?job_id={job.id}"
    assert pack.mode == "rules"
    assert len(pack.screening_answers) == 13
    assert pack.guardrail["ok"] is True and pack.guardrail["blocked"] == []
    assert "cv" not in pack.guardrail["needs_input"]
    assert "screening:right_to_work" in pack.guardrail["needs_input"]
    assert application_count(db_session, user) == 0


def test_pack_reuses_the_tailored_cv_row_for_the_job(db_session, make_user):
    user, job, item = build(db_session, make_user)
    document = db_session.get(ResumeDocument, item.pack.resume_document_id)
    assert document.kind == "tailored" and document.target_job_id == job.id and document.user_id == user.id
    assert document.content["skills"][:2] == ["Python", "Docker"]
    assert db_session.query(ResumeDocument).filter(ResumeDocument.target_job_id == job.id).count() == 1


def test_pack_builds_a_base_cv_from_the_profile_when_none_exists(db_session, make_user):
    from seeker_helpers import make_resume

    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Docker"))
    job = live_job(db_session)
    svc.run_for_user(db_session, user, NOW)
    item = first_item(db_session, user)
    assert item is not None and item.pack.resume_document_id is not None
    assert db_session.query(ResumeDocument).filter(ResumeDocument.user_id == user.id, ResumeDocument.kind == "base").count() == 1
    assert item.job_id == job.id


@pytest.mark.parametrize("kind", ["cover_letter", "recruiter_email"])
def test_fabricated_employer_in_a_letter_is_blocked(db_session, make_user, monkeypatch: pytest.MonkeyPatch, kind):
    db_session.add(Company(name="Initech"))
    db_session.commit()
    template = lambda ctx: ("Application", "Dear Hiring Team,\n\nInitech built the pipeline I maintained.\n\nYours faithfully,\nAlex Example")  # noqa: E731
    monkeypatch.setitem(letters._TEMPLATES, kind, template)
    _, _, item = build(db_session, make_user)
    part = getattr(item.pack, kind)
    assert part["body"] == "" and part["subject"] == "" and part["guardrail"]["ok"] is False
    assert kind in item.pack.guardrail["blocked"] and kind in item.pack.guardrail["needs_input"]
    assert item.pack.guardrail["ok"] is False
    other = "recruiter_email" if kind == "cover_letter" else "cover_letter"
    assert getattr(item.pack, other)["body"]


def test_fabricated_employer_in_a_screening_answer_is_blocked(db_session, make_user, monkeypatch: pytest.MonkeyPatch):
    from app.services import screening

    db_session.add(Company(name="Initech"))
    db_session.commit()
    monkeypatch.setitem(screening.BUILDERS, "why_this_role", lambda c: ("Initech built the pipeline and I led it.", True))
    _, _, item = build(db_session, make_user)
    answer = next(a for a in item.pack.screening_answers if a["key"] == "why_this_role")
    assert answer["answer"] is None and answer["needs_input"] is True
    assert "screening:why_this_role" in item.pack.guardrail["blocked"]


def test_rules_mode_never_calls_a_provider(db_session, make_user, monkeypatch: pytest.MonkeyPatch):
    def boom():  # type: ignore[no-untyped-def]
        raise AssertionError("provider requested in rules mode")

    monkeypatch.setattr("app.services.agent_pack.get_llm_provider", boom)
    monkeypatch.setattr("app.services.agent_pack.get_fallback_provider", boom)
    _, _, item = build(db_session, make_user, use_ai=True)
    assert item.pack.mode == "rules"


def test_logs_never_contain_cv_text_names_employers_or_answers(db_session, make_user, caplog):
    caplog.set_level(logging.DEBUG)
    user = seeker(db_session, make_user, profile_answers={"notice_period": "Immediate start"})
    live_job(db_session)
    svc.run_for_user(db_session, user, NOW)
    text = "\n".join(f"{r.getMessage()} {getattr(r, 'ecs', '')}" for r in caplog.records if r.name.startswith("skillradar"))
    assert "agent_pack.built" in text and "agent_shortlist.run" in text
    for forbidden in FORBIDDEN_IN_LOGS:
        assert forbidden not in text, forbidden
    assert user.id not in text
