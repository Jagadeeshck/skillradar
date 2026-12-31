from __future__ import annotations

import logging

from search_helpers import FakeES, make_indexer
from seeker_helpers import make_job, make_resume

from app.ai.embeddings import HashingFakeEmbeddings, build_job_embedding_text
from app.models import AgentPreferences
from app.services.search import job_to_document
from app.services.fit_scale import to_percent
from app.services.semantic_profile import MIN_SHOW, build_semantic_profile, fit_jobs


def _resume(db, user, **kw):
    resume = make_resume(db, user, skills=kw.get("skills", ("Kubernetes", "Terraform")), target_roles=("Platform Engineering",), seniority="Senior")
    resume.titles = ["Site Reliability Engineer at Initech Ltd", "Jane Doe - SRE"]
    resume.extracted_text = "Jane Doe jane.doe@example.com worked at Initech Ltd"
    resume.original_filename = "jane_doe_cv.pdf"
    db.commit()
    return resume


def test_profile_text_has_only_skills_titles_seniority_domains(db_session, make_user):
    user = make_user("job_seeker")
    profile = build_semantic_profile(_resume(db_session, user))
    text = profile["text"]
    for forbidden in ("Jane", "Doe", "jane.doe@example.com", "Initech", "jane_doe_cv", "synthetic"):
        assert forbidden not in text
    assert "Kubernetes" in text and "Senior" in text and "Site Reliability Engineer" in text
    assert profile["domains"]


def test_fit_with_no_resume(db_session, make_user):
    result = fit_jobs(db_session, make_user("job_seeker"))
    assert result.needs_resume is True and result.items == []


def test_fit_keyword_fallback_scores_missing_and_adjacency(db_session, make_user):
    user = make_user("job_seeker")
    _resume(db_session, user)
    adjacent = make_job(db_session, title="DevOps Engineer", skills=[("Kubernetes", True, True), ("Docker", False, True)], role_family="Platform Engineering")
    make_job(db_session, title="Pastry Chef", skills=[("Baking", True, True)], role_family="Hospitality")
    result = fit_jobs(db_session, user, 10)
    assert result.mode == "keyword"
    assert [item.job.id for item in result.items] == [adjacent.id]
    item = result.items[0]
    assert item.is_adjacent and item.adjacent_to == "Site Reliability Engineer"
    assert item.missing == ["Docker"]
    assert "Missing must-have: Docker" in item.why_not
    assert item.level in {"strong", "good", "stretch"} and set(item.components) == {"family", "must_have", "seniority", "depth", "domain", "preferences"}
    assert 0 <= item.fit <= 1


def test_same_role_is_not_adjacent(db_session, make_user):
    user = make_user("job_seeker")
    _resume(db_session, user)
    make_job(db_session, title="Site Reliability Engineer", skills=[("Kubernetes", True, True)], role_family="Platform Engineering")
    assert fit_jobs(db_session, user, 10).items[0].is_adjacent is False


def test_fit_hybrid_embeds_only_profile_text_and_never_pii(db_session, make_user, caplog):
    user = make_user("job_seeker", email="jane.doe@example.com")
    _resume(db_session, user)
    job = make_job(db_session, title="Platform Engineer", skills=[("Kubernetes", True, True)])
    embedder = HashingFakeEmbeddings()
    es = FakeES(bm25=[job.id], knn=[job.id])
    with caplog.at_level(logging.DEBUG):
        result = fit_jobs(db_session, user, 10, make_indexer(es, embedder), embedder)
    assert result.mode == "hybrid"
    assert result.items[0].match_type == "both"
    blob = " ".join(embedder.inputs) + caplog.text
    for forbidden in ("Jane", "Doe", "jane.doe", "Initech", "jane_doe_cv"):
        assert forbidden not in blob


def test_fit_reads_only_the_callers_resume(db_session, make_user):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    _resume(db_session, owner)
    make_job(db_session, title="Platform Engineer", skills=[("Kubernetes", True, True)])
    assert fit_jobs(db_session, other).needs_resume is True


def test_agent_preferences_feed_the_profile(db_session, make_user):
    user = make_user("job_seeker")
    resume = _resume(db_session, user)
    prefs = AgentPreferences(user_id=user.id, titles=["Cloud Engineer"], role_families=["Platform Engineering"], countries=["DE"], cities=["Berlin"], work_modes=["remote"])
    profile = build_semantic_profile(resume, prefs)
    assert "Cloud Engineer" in profile["titles"] and profile["work_modes"] == ["remote"]


def test_job_embedding_text_has_no_html_and_is_capped():
    text = build_job_embedding_text("SRE", "Platform Engineering", ["Kubernetes"], "<p>" + "word " * 500 + "</p>")
    assert "<" not in text and len(text) < 900


def test_job_document_has_vector_but_no_embedding_text(db_session):
    job = make_job(db_session)
    doc = job_to_document(job, [0.1, 0.2])
    assert doc["embedding"] == [0.1, 0.2]
    assert "embedding_text" not in doc and "embedding" not in job_to_document(job)
# ---------------------------------------------------------------- FEAT-003: calibration, ordering, real-only
from datetime import date
from app.services.semantic_profile import FIT_CAP, FIT_FLOOR, calibrate_fit
def _explanation(score, statuses, seniority=1.0):
    return {"score": score, "skills": [{"status": s, "is_core": True, "is_required": True} for s in statuses], "seniority_score": seniority}
def test_calibration_is_monotone_spread_and_capped_below_one_without_full_coverage():
    partial = [calibrate_fit(_explanation(x / 20, ["matched", "missing"]), None, False) for x in range(21)]
    assert partial == sorted(partial) and len(set(partial)) == len(partial)
    assert partial[0] == FIT_FLOOR and max(partial) <= FIT_CAP < 1.0
    assert calibrate_fit(_explanation(1.0, ["matched", "matched"]), 1.0, True) == 1.0
    assert calibrate_fit(_explanation(1.0, ["matched", "matched"], seniority=0.45), 1.0, True) <= FIT_CAP  # seniority does not fit
    assert calibrate_fit(_explanation(1.0, ["matched", "related"]), 1.0, True) <= FIT_CAP
def test_adjacency_boost_stays_within_the_cap_and_similarity_moves_the_score():
    base = _explanation(0.8, ["matched", "missing"])
    assert calibrate_fit(base, None, True) > calibrate_fit(base, None, False)
    assert calibrate_fit(_explanation(0.99, ["matched", "missing"]), None, True) == FIT_CAP
    assert calibrate_fit(base, 0.8, False) > calibrate_fit(base, 0.4, False)
def test_fit_scores_spread_and_only_full_coverage_reaches_one(db_session, make_user):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Kubernetes", "Terraform"), target_roles=("Backend Engineering",))
    full = make_job(db_session, title="Backend Engineer", company="A", skills=[("Python", True, True), ("Kubernetes", True, True)])
    half = make_job(db_session, title="Backend Engineer II", company="B", skills=[("Python", True, True), ("Go", True, True)])
    weak = make_job(db_session, title="Backend Engineer III", company="C", skills=[("Rust", True, True), ("Go", True, True), ("Python", False, False)])
    result = fit_jobs(db_session, user, 10)
    by_id = {item.job.id: item.fit for item in result.items}
    assert [item.job.id for item in result.items][0] == full.id
    assert by_id[full.id] == 1.0 and by_id[half.id] < 0.97
    assert weak.id not in by_id or by_id[weak.id] < by_id[half.id]  # below 50% is dropped, never padded in
    assert all(to_percent(fit) >= MIN_SHOW for fit in by_id.values())
def test_unrelated_jobs_are_dropped_not_padded_and_message_explains(db_session, make_user):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Kubernetes"))
    good = make_job(db_session, title="Backend Engineer", company="A", skills=[("Python", True, True), ("Kubernetes", True, True)])
    make_job(db_session, title="Pastry Chef", company="B", skills=[("Python", True, True), ("Kubernetes", True, True)], role_family="Hospitality")
    make_job(db_session, title="Sales Executive", company="C", skills=[("Python", False, False), ("Kubernetes", False, False)], role_family="Sales")
    result = fit_jobs(db_session, user, 10)
    assert [item.job.id for item in result.items] == [good.id]
    assert result.strong_count == 1 and result.message == "Few strong matches: only 1 job fits your experience well right now"
    assert result.items[0].level == "strong" and result.items[0].why
def test_no_message_when_five_or_more_strong_matches(db_session, make_user):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Kubernetes"))
    for index in range(5):
        make_job(db_session, title="Backend Engineer", company=f"Co{index}", skills=[("Python", True, True), ("Kubernetes", True, True)])
    result = fit_jobs(db_session, user, 10)
    assert result.strong_count == 5 and result.message is None
def test_ties_break_by_recency_then_id(db_session, make_user):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python",))
    same = dict(skills=[("Python", True, True), ("Go", True, True)])
    old = make_job(db_session, title="Backend A", company="A", posted_date=date(2026, 1, 1), **same)
    new = make_job(db_session, title="Backend B", company="B", posted_date=date(2026, 6, 1), **same)
    close = make_job(db_session, title="Backend C", company="C", posted_date=date(2026, 1, 2), **same)
    twin = make_job(db_session, title="Backend D", company="D", posted_date=date(2026, 6, 1), **same)
    embedder = HashingFakeEmbeddings()
    es = FakeES(bm25=[], knn=[old.id, new.id, close.id, twin.id])
    es.knn_scores = {close.id: 0.9, old.id: 0.7, new.id: 0.7, twin.id: 0.7}
    result = fit_jobs(db_session, user, 10, make_indexer(es, embedder), embedder)
    # equal fits: the newer post first, equal dates fall back to id
    assert [item.job.id for item in result.items] == [new.id, twin.id, close.id, old.id]
    assert [item.job.id for item in fit_jobs(db_session, user, 10, make_indexer(es, embedder), embedder).items] == [new.id, twin.id, close.id, old.id]
def test_fit_works_with_no_embedder_and_no_llm_for_a_resume_without_dated_roles(db_session, make_user):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Kubernetes"), text="Skills: Python, Kubernetes")
    make_job(db_session, title="Backend Engineer", company="A", skills=[("Python", True, True), ("Kubernetes", True, True)])
    result = fit_jobs(db_session, user, 10)
    assert result.mode == "keyword" and all(item.fit <= 0.65 for item in result.items)  # never invents experience: capped, with a reason
    assert all(any("dated" in line for line in item.why_not) for item in result.items)
def test_fit_excludes_demo_origin_jobs_unless_include_demo(db_session, make_user):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python",))
    live = make_job(db_session, title="Live Backend", company="L", skills=[("Python", True, True)])
    demo = make_job(db_session, title="SignalWorks Backend Engineer", company="SignalWorks", source="manual", skills=[("Python", True, True)])
    assert [i.job.id for i in fit_jobs(db_session, user, 10).items] == [live.id]
    assert {i.job.id for i in fit_jobs(db_session, user, 10, include_demo=True).items} == {live.id, demo.id}
