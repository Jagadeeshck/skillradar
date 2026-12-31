"""Agent prefill from the active resume. Synthetic resumes only; nothing here logs or prints resume text."""
from __future__ import annotations
import re
from datetime import UTC, datetime, timedelta
import pytest
from agent_helpers import NOW, live_job, prefs_row
from doc_helpers import make_document, sample_content
from app.models import AgentShortlistItem, ResumeProfile
from app.services import agent_shortlist as svc
from app.services import resume_library as library
from app.services.agent_shortlist import get_or_create_preferences
from app.services.guardrail import build_source_facts, check_generated
from app.services.resume_source import load_source_content
from app.services.rewrite import content_from_profile
from app.services.screening import ScreeningContext, draft_answers, missing_skills, shared_skills
FOUR = ("current_employer", "key_skills_for_role", "why_this_role", "profile_links")
CV_ONE = """Sam Placeholder
sam.placeholder@example.test | 07700 900000 | Leeds, UK
https://www.linkedin.com/in/sam-placeholder?utm_source=share&trk=abc | github.com/sam-placeholder | https://sam-placeholder.example.test/portfolio?utm_medium=cv
Summary
Platform engineer.
Experience
Platform Engineer, Northwind Synthetic Ltd (Mar 2021 - Present)
- Ran Kubernetes clusters and Terraform modules for 12 teams.
- Built Python tooling.
Skills
Python, Kubernetes
"""
CV_TWO = """Robin Sample
robin.sample@example.test | Bristol, UK
Experience
Data Engineer, Contoso Synthetic plc (Jan 2019 - Present)
- Built Spark pipelines in Python.
Skills
Python, Spark
"""
CV_NO_EMPLOYER = "Pat Example\npat.example@example.test\nSkills\nPython, Kubernetes\n"
def by_key(answers):  # type: ignore[no-untyped-def]
    return {a["key"]: a for a in answers}
def add_resume(db, user, text, skills=(), *, primary=False):  # type: ignore[no-untyped-def]
    profile = ResumeProfile(owner_user_id=user.id, original_filename="cv.txt", extracted_text=text, extracted_skills=list(skills), target_roles=["Backend Engineering"], seniority="Senior", is_primary=primary)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile
def enabled_user(db, make_user):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    row = get_or_create_preferences(db, user.id)
    row.enabled = True
    db.commit()
    return user
def run(db, user):  # type: ignore[no-untyped-def]
    svc.run_for_user(db, user, NOW)
    return db.query(AgentShortlistItem).filter(AgentShortlistItem.user_id == user.id).order_by(AgentShortlistItem.rank).all()
def job(db, **kw):  # type: ignore[no-untyped-def]
    kw.setdefault("skills", (("Python", True, True), ("Kubernetes", False, True), ("Go", False, True)))
    return live_job(db, **kw)
def ctx(content, **kw):  # type: ignore[no-untyped-def]
    values = dict(content=content, job_title="Platform Engineer", company="Acme", country_code="GB", job_skills=[(3, "Python"), (2, "Kubernetes"), (2, "Go"), (1, "Rust")], profile={}, needs_sponsorship=False, salary_floor=None, currency="GBP", work_modes=[])
    values.update(kw)
    return ScreeningContext(**values)
# ---- causes of 'Needs your input' found on the demo seeker and in the owner's data
def test_cause_stale_base_document_of_another_resume_is_not_used(db_session, make_user):
    user = enabled_user(db_session, make_user)
    old = add_resume(db_session, user, CV_TWO)
    make_document(db_session, user, sample_content(), profile=old)  # base CV of the old resume (employer Acme Synthetic Ltd)
    add_resume(db_session, user, CV_ONE, primary=True)
    job(db_session)
    pack = run(db_session, user)[0].pack
    employer = by_key(pack.screening_answers)["current_employer"]
    assert employer["answer"] == "Northwind Synthetic Ltd" and employer["needs_input"] is False
def test_cause_empty_extracted_skills_are_read_from_the_cv_text(db_session, make_user):
    user = enabled_user(db_session, make_user)
    add_resume(db_session, user, CV_ONE.split("Skills")[0], skills=())  # no skills heading and no stored skills
    job(db_session)
    answers = by_key(run(db_session, user)[0].pack.screening_answers)
    assert answers["key_skills_for_role"]["answer"] == "My relevant skills for this role are Python and Kubernetes." or "Kubernetes" in answers["key_skills_for_role"]["answer"]
    assert answers["key_skills_for_role"]["needs_input"] is False
def test_cause_links_are_found_classified_and_cleaned(db_session, make_user):
    user = enabled_user(db_session, make_user)
    add_resume(db_session, user, CV_ONE)
    job(db_session)
    links = by_key(run(db_session, user)[0].pack.screening_answers)["profile_links"]
    assert links["needs_input"] is False
    assert links["evidence"] == [
        {"kind": "linkedin", "text": "https://www.linkedin.com/in/sam-placeholder"},
        {"kind": "github", "text": "github.com/sam-placeholder"},
        {"kind": "portfolio", "text": "https://sam-placeholder.example.test/portfolio"},
    ]
    assert links["answer"] == ", ".join(e["text"] for e in links["evidence"]) and "utm_" not in links["answer"] and "trk" not in links["answer"]
def test_cause_guardrail_rejection_of_an_invented_employer_leaves_the_answer_empty(monkeypatch: pytest.MonkeyPatch):
    from app.models import Company
    from app.services import screening
    monkeypatch.setitem(screening.BUILDERS, "current_employer", lambda c: ("Initech", True))
    answers = by_key(draft_answers(ctx(sample_content()), frozenset({"initech"})))
    assert answers["current_employer"]["answer"] is None and answers["current_employer"]["needs_input"] is True
    assert answers["current_employer"]["guardrail"]["ok"] is False and Company is not None
def test_stale_base_cv_is_rebuilt_from_the_resume_and_an_edited_one_is_kept(db_session, make_user):
    user = enabled_user(db_session, make_user)
    profile = add_resume(db_session, user, CV_ONE)
    old = content_from_profile(profile)
    old["skills"], old["contact"]["links"] = [], []  # what an older parse stored
    document = make_document(db_session, user, old, profile=profile)
    profile.updated_at = document.updated_at + timedelta(hours=1)
    db_session.commit()
    content, _ = load_source_content(db_session, user)
    assert "Kubernetes" in content["skills"] and content["contact"]["links"]
    edited = dict(old, summary="Edited by the user.")
    document.content = edited
    db_session.commit()
    assert load_source_content(db_session, user)[0]["summary"] == "Edited by the user."
# ---- screening answers
def test_current_employer_carries_title_and_dates_as_evidence():
    content = content_from_profile(ResumeProfile(extracted_text=CV_ONE, extracted_skills=[]))
    answer = by_key(draft_answers(ctx(content)))["current_employer"]
    assert answer["answer"] == "Northwind Synthetic Ltd"
    assert answer["evidence"] == [
        {"kind": "employer", "text": "Northwind Synthetic Ltd"},
        {"kind": "title", "text": "Platform Engineer"},
        {"kind": "dates", "text": "Mar 2021 to present"},
    ]
def test_key_skills_are_the_job_skills_on_the_cv_and_missing_ones_stay_in_the_evidence():
    content = content_from_profile(ResumeProfile(extracted_text=CV_ONE, extracted_skills=[]))
    c = ctx(content)
    assert shared_skills(c) == ["Python", "Kubernetes"] and missing_skills(c) == ["Go"]
    answer = by_key(draft_answers(c))["key_skills_for_role"]
    assert answer["answer"] == "My relevant skills for this role are Python and Kubernetes."
    assert "Go" not in answer["answer"] and answer["missing"] == ["Go"]
    assert {"kind": "not_on_cv", "text": "Go (not on your CV)"} in answer["evidence"]
    assert "Rust" not in answer["missing"]  # optional skills are not listed
def test_why_this_role_is_a_suggestion_built_only_from_cv_and_job_facts():
    content = content_from_profile(ResumeProfile(extracted_text=CV_ONE, extracted_skills=[]))
    c = ctx(content)
    answer = by_key(draft_answers(c))["why_this_role"]
    assert answer["suggested"] is True and answer["approved"] is False and answer["needs_input"] is False
    facts = build_source_facts(content)
    assert check_generated(answer["answer"], facts, allow=["Acme", "Platform Engineer"]).ok
    allowed = set(re.findall(r"[a-z0-9]+", " ".join(
        [CV_ONE, c.job_title, c.company or "", *(n for _, n in c.job_skills),
         "i am interested in the role at currently work as asks for which have worked with and"]).lower()))
    assert set(re.findall(r"[a-z0-9]+", answer["answer"].lower())) <= allowed
    assert "Go" not in answer["answer"].split()  # a job skill missing from the CV is never claimed
def test_a_resume_without_an_employer_needs_input():
    content = content_from_profile(ResumeProfile(extracted_text=CV_NO_EMPLOYER, extracted_skills=[]))
    answers = by_key(draft_answers(ctx(content)))
    assert answers["current_employer"]["needs_input"] is True and answers["why_this_role"]["needs_input"] is True
    assert answers["why_this_role"]["suggested"] is False
def test_no_resume_gives_four_needs_input_without_error():
    answers = by_key(draft_answers(ctx({})))
    assert all(answers[k]["needs_input"] is True and answers[k]["answer"] is None for k in FOUR)
def test_profile_links_saved_in_settings_come_first():
    content = content_from_profile(ResumeProfile(extracted_text=CV_ONE, extracted_skills=[]))
    answer = by_key(draft_answers(ctx(content, profile={"links": ["https://github.com/saved-handle?utm_campaign=x"]})))["profile_links"]
    assert answer["evidence"][0] == {"kind": "github", "text": "https://github.com/saved-handle"}
    assert len(answer["evidence"]) == 4
# ---- pack level
def test_pack_builds_the_four_answers_without_any_model(db_session, make_user, monkeypatch: pytest.MonkeyPatch):
    def boom():  # type: ignore[no-untyped-def]
        raise AssertionError("provider requested")
    monkeypatch.setattr("app.services.agent_pack.get_llm_provider", boom)
    monkeypatch.setattr("app.services.agent_pack.get_fallback_provider", boom)
    user = enabled_user(db_session, make_user)
    add_resume(db_session, user, CV_ONE)
    job(db_session)
    pack = run(db_session, user)[0].pack
    answers = by_key(pack.screening_answers)
    assert [answers[k]["needs_input"] for k in FOUR] == [False] * 4 and pack.mode == "rules"
    assert answers["why_this_role"]["suggested"] is True and answers["why_this_role"]["approved"] is False
    assert "screening:why_this_role" in pack.guardrail["needs_input"]
def test_shortlist_is_not_padded_when_fewer_jobs_are_eligible_than_shortlist_size(db_session, make_user):
    user = enabled_user(db_session, make_user)
    add_resume(db_session, user, CV_ONE)
    prefs_row(db_session, user).shortlist_size = 5
    db_session.commit()
    job(db_session, title="Platform Engineer")
    job(db_session, title="Site Reliability Engineer", company="Beta")
    assert len(run(db_session, user)) == 2
def test_switching_the_primary_resume_redrafts_open_packs_only(db_session, make_user):
    user = enabled_user(db_session, make_user)
    first = add_resume(db_session, user, CV_ONE, primary=True)
    second = add_resume(db_session, user, CV_TWO)
    job(db_session, title="Platform Engineer")
    job(db_session, title="Site Reliability Engineer", company="Beta")
    items = run(db_session, user)
    assert len(items) == 2
    dismissed, open_item = items
    dismissed.status = "dismissed"
    db_session.commit()
    before = by_key(dismissed.pack.screening_answers)["current_employer"]["answer"]
    assert by_key(open_item.pack.screening_answers)["current_employer"]["answer"] == "Northwind Synthetic Ltd"
    library.set_primary(db_session, user, second)
    db_session.refresh(open_item.pack)
    db_session.refresh(dismissed.pack)
    assert by_key(open_item.pack.screening_answers)["current_employer"]["answer"] == "Contoso Synthetic plc"
    assert by_key(dismissed.pack.screening_answers)["current_employer"]["answer"] == before == "Northwind Synthetic Ltd"
    assert first.id != second.id
def test_deleting_the_only_resume_leaves_four_needs_input_and_no_error(db_session, make_user):
    user = enabled_user(db_session, make_user)
    profile = add_resume(db_session, user, CV_ONE)
    job(db_session)
    item = run(db_session, user)[0]
    library.delete_resume(db_session, user, profile)
    db_session.refresh(item.pack)
    answers = by_key(item.pack.screening_answers)
    assert all(answers[k]["needs_input"] is True and answers[k]["answer"] is None for k in FOUR)
def test_rebuild_drops_an_old_suggestion_but_keeps_text_the_user_typed(db_session, make_user):
    user = enabled_user(db_session, make_user)
    add_resume(db_session, user, CV_ONE, primary=True)
    second = add_resume(db_session, user, CV_TWO)
    job(db_session)
    item = run(db_session, user)[0]
    answers = [dict(a) for a in item.pack.screening_answers]
    for a in answers:
        if a["key"] == "why_this_role":
            a.update(approved=True, edited=True)
        if a["key"] == "notice_period":
            a.update(answer="1 month", needs_input=False, edited=True)
    item.pack.screening_answers = answers
    db_session.commit()
    library.set_primary(db_session, user, second)
    db_session.refresh(item.pack)
    after = by_key(item.pack.screening_answers)
    assert after["notice_period"]["answer"] == "1 month"
    assert "Contoso Synthetic plc" in after["why_this_role"]["answer"] and after["why_this_role"]["approved"] is False
def test_packs_that_are_old_in_the_database_still_validate():
    from app.schemas.agent import ScreeningAnswer
    old = {"key": "k", "label": "L", "answer": "A", "needs_input": False, "source": "cv", "guardrail": {}, "edited": False}
    parsed = ScreeningAnswer.model_validate(old)
    assert parsed.evidence == [] and parsed.missing == [] and parsed.suggested is False and parsed.approved is False
# ---- approving a suggestion through the API
@pytest.fixture
def world(raw_client, db_session, make_user, auth_headers):  # type: ignore[no-untyped-def]
    user = enabled_user(db_session, make_user)
    add_resume(db_session, user, CV_ONE)
    live_job(db_session, base=datetime.now(UTC), skills=(("Python", True, True), ("Kubernetes", False, True)))
    headers = auth_headers(user)
    assert raw_client.post("/agent/shortlist/run", headers=headers).json()["created"] == 1
    item = raw_client.get("/agent/queue", headers=headers).json()[0]
    return {"client": raw_client, "headers": headers, "item": item}
def patch(w, answers):  # type: ignore[no-untyped-def]
    return w["client"].patch(f"/agent/items/{w['item']['id']}/pack", json={"screening_answers": answers}, headers=w["headers"])
def why(response):  # type: ignore[no-untyped-def]
    return next(a for a in response.json()["pack"]["screening_answers"] if a["key"] == "why_this_role")
def test_a_suggestion_is_unapproved_until_the_user_approves_or_edits_it(world):
    start = next(a for a in world["item"]["pack"]["screening_answers"] if a["key"] == "why_this_role")
    assert start["suggested"] is True and start["approved"] is False and start["edited"] is False
    approved = why(patch(world, [{"key": "why_this_role", "approve": True}]))
    assert approved["approved"] is True and approved["edited"] is True and approved["answer"] == start["answer"]
    edited = why(patch(world, [{"key": "why_this_role", "answer": "I like the platform focus."}]))
    assert edited["answer"] == "I like the platform focus." and edited["approved"] is True
    cleared = why(patch(world, [{"key": "why_this_role", "answer": ""}]))
    assert cleared["approved"] is False and cleared["needs_input"] is True
def test_approve_needs_an_existing_answer_and_an_answer_or_approve(world):
    assert patch(world, [{"key": "why_this_role"}]).status_code == 422
    assert patch(world, [{"key": "notice_period", "approve": True}]).status_code == 422
