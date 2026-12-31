from __future__ import annotations
import sys
import time
import pytest
from seeker_helpers import make_job, make_resume
from app.core.config import settings
from app.services import reranker as rr
from app.services.experience_profile import build_experience_profile
from app.services.fit_scale import to_percent
from app.services.matching_eval import build_jobs, build_resume, evaluate_ranker, load_fixtures
from app.services.semantic_profile import fit_jobs
class FakeReranker:
    def __init__(self, score: float | dict[str, float] = 1.0, delay: float = 0.0, fail: bool = False) -> None:
        self.score, self.delay, self.fail, self.pairs = score, delay, fail, []
    def rerank(self, pairs):  # type: ignore[no-untyped-def]
        self.pairs.extend(pairs)
        if self.delay:
            time.sleep(self.delay)
        if self.fail:
            raise RuntimeError("boom")
        if isinstance(self.score, dict):
            return [next((v for k, v in self.score.items() if k in doc), 0.5) for _, doc in pairs]
        return [self.score] * len(pairs)
def _seed(db, make_user):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_resume(db, user, skills=("Python", "Kubernetes", "Terraform"))
    full = make_job(db, title="Backend Engineer", company="A", skills=[("Python", True, True), ("Kubernetes", True, True)])
    half = make_job(db, title="Backend Engineer II", company="B", skills=[("Python", True, True), ("Go", True, True)])
    return user, full, half
def _use(monkeypatch, reranker):  # type: ignore[no-untyped-def]
    monkeypatch.setattr("app.services.semantic_profile.get_reranker", lambda: reranker)
def _snapshot(result):  # type: ignore[no-untyped-def]
    return [(item.job.id, item.fit) for item in result.items]
def test_blend_formula_and_clamps():
    assert rr.blend_fit(0.8, 0.97, False, 1.0, 0.2) == pytest.approx(0.84)
    assert rr.blend_fit(0.8, 0.97, False, 0.0, 0.2) == pytest.approx(0.64)
    assert rr.blend_fit(0.8, 0.83, False, 1.0, 0.2) == pytest.approx(0.83)  # never above the ceiling
    assert rr.blend_fit(0.6, 0.89, True, 1.0, 0.2) == pytest.approx(0.6)  # a capped job is never lifted
    assert rr.blend_fit(0.55, 0.89, True, 0.0, 0.2) == 0.5  # a shown job stays at 50% or more
    assert rr.blend_fit(0.4, 1.0, False, 1.0, 0.2) <= 1.0
    assert rr.blend_fit(1.0, 1.0, False, 1.0, 0.2) == 1.0
def test_normalise_sigmoids_logits_and_keeps_probabilities():
    assert rr.normalise([0.2, 0.9]) == [0.2, 0.9]
    out = rr.normalise([-4.0, 0.0, 4.0])
    assert all(0.0 < v < 1.0 for v in out) and out == sorted(out) and out[1] == pytest.approx(0.5)
def test_reranker_changes_order_within_caps_and_fit_stays_in_range(db_session, make_user, monkeypatch):
    user, full, half = _seed(db_session, make_user)
    baseline = fit_jobs(db_session, user, 10)
    assert baseline.reranked is False
    _use(monkeypatch, FakeReranker({"Backend Engineer II": 1.0, "Backend Engineer.": 0.0}))
    result = fit_jobs(db_session, user, 10)
    assert result.reranked is True
    before = dict(_snapshot(baseline))
    for item in result.items:
        assert 0 <= to_percent(item.fit) <= 100
        assert item.fit <= max(item.ceiling, before[item.job.id])
        if item.capped:
            assert item.fit <= before[item.job.id]
        assert to_percent(item.fit) >= 50
    assert by_id(result)[full.id] < before[full.id]  # a low reranker score lowers a full match by at most the weight


def by_id(result):  # type: ignore[no-untyped-def]
    return {item.job.id: item.fit for item in result.items}
def test_capped_jobs_are_never_lifted(db_session, make_user, monkeypatch):
    user, full, half = _seed(db_session, make_user)
    baseline = fit_jobs(db_session, user, 10)
    _use(monkeypatch, FakeReranker(1.0))
    result = fit_jobs(db_session, user, 10)
    for item in result.items:
        if item.capped:
            assert item.fit <= by_id(baseline)[item.job.id]
        assert item.fit <= max(item.ceiling, by_id(baseline)[item.job.id])
def test_timeout_keeps_context_scores(db_session, make_user, monkeypatch):
    user, *_ = _seed(db_session, make_user)
    baseline = _snapshot(fit_jobs(db_session, user, 10))
    monkeypatch.setattr(settings, "reranker_timeout_seconds", 0.05)
    _use(monkeypatch, FakeReranker(0.0, delay=0.4))
    result = fit_jobs(db_session, user, 10)
    assert result.reranked is False and _snapshot(result) == baseline
    time.sleep(0.5)  # let the slow worker finish so it does not hold up later tests
def test_exception_keeps_context_scores(db_session, make_user, monkeypatch):
    user, *_ = _seed(db_session, make_user)
    baseline = _snapshot(fit_jobs(db_session, user, 10))
    _use(monkeypatch, FakeReranker(fail=True))
    result = fit_jobs(db_session, user, 10)
    assert result.reranked is False and _snapshot(result) == baseline
def test_wrong_length_answer_is_ignored():
    class Short:
        def rerank(self, pairs):  # type: ignore[no-untyped-def]
            return [0.5]
    assert rr.rerank_with_timeout(Short(), [("q", "a"), ("q", "b")], 1.0) is None
def test_disabled_setting_returns_none_and_never_loads(monkeypatch):
    calls = []
    monkeypatch.setattr(rr, "_load", lambda name: calls.append(name))
    monkeypatch.setattr(settings, "reranker_enabled", False)
    assert rr.get_reranker() is None and calls == []
def test_missing_sentence_transformers_falls_back_end_to_end(db_session, make_user, monkeypatch):
    user, *_ = _seed(db_session, make_user)
    baseline = _snapshot(fit_jobs(db_session, user, 10))
    rr._load.cache_clear()
    monkeypatch.setattr(settings, "reranker_enabled", True)
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)  # import raises ImportError
    try:
        assert rr.get_reranker() is None
        result = fit_jobs(db_session, user, 10)
        assert result.reranked is False and _snapshot(result) == baseline
    finally:
        rr._load.cache_clear()
def test_cross_encoder_wrapper_uses_the_model_and_normalises(monkeypatch):
    class Model:
        def predict(self, pairs, show_progress_bar=False):  # type: ignore[no-untyped-def]
            return [3.0 for _ in pairs]
    out = rr.CrossEncoderReranker(Model()).rerank([("q", "d")] * 3)
    assert len(out) == 3 and all(0.9 < v < 1.0 for v in out)
def test_query_has_no_contact_or_employer_text(db_session, make_user):
    user = make_user("job_seeker")
    text = "Jane Doe jane.doe@example.com +44 7700 900123\nExperience\nSenior Search Engineer\nInitech Ltd\nJan 2018 - Present\n- Built Elasticsearch relevance ranking with Python.\nSkills\nElasticsearch, Python\n"
    resume = make_resume(db_session, user, skills=("Elasticsearch", "Python"), text=text)
    experience = build_experience_profile(resume)
    from app.services.semantic_profile import clean_title
    titles = [t for t in (clean_title(role.title) for role in experience.roles) if t]
    query = rr.build_query(experience, titles)
    assert "Elasticsearch" in query
    for forbidden in ("Jane", "Doe", "example.com", "Initech", "7700"):
        assert forbidden not in query
def test_eval_entry_point_keeps_all_jobs_and_orders_by_fit():
    data = load_fixtures()
    jobs = build_jobs(data.job_rows)
    resume = build_resume(next(iter(data.resume_texts.values())))
    ranked = rr.context_rerank(resume, jobs, rr.LexicalOverlapReranker())
    assert len(ranked) == len(jobs) and all(0.0 <= fit <= 1.0 for _, fit in ranked)
    assert [fit for _, fit in ranked] == sorted((fit for _, fit in ranked), reverse=True)
def test_eval_pipeline_with_fake_reranker_runs():
    result = evaluate_ranker(lambda resume, jobs: rr.context_rerank(resume, jobs, rr.LexicalOverlapReranker()))
    assert result["resumes"] == 8 and 0.0 <= result["macro"]["precision"] <= 1.0
