from __future__ import annotations

import logging

from search_helpers import FakeES, make_indexer
from seeker_helpers import make_job, make_resume

from app.ai.embeddings import HashingFakeEmbeddings, build_job_embedding_text
from app.models import AgentPreferences
from app.services.search import job_to_document
from app.services.semantic_profile import build_semantic_profile, fit_jobs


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
    assert any(line.startswith("adjacent:") for line in item.why)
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
