from __future__ import annotations

from types import SimpleNamespace

from app.ai.base import AIProviderError
from app.ai.embeddings import HashingFakeEmbeddings
from app.services.matching import build_action_plan, explain_match
from seeker_helpers import make_job


class StubEmbedder:
    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors
        self.inputs: list[str] = []

    def embed(self, texts):  # type: ignore[no-untyped-def]
        self.inputs.extend(texts)
        return [self.vectors[t] for t in texts]


class FailingEmbedder:
    def embed(self, texts):  # type: ignore[no-untyped-def]
        raise AIProviderError("down")


def _job(db_session, skills):  # type: ignore[no-untyped-def]
    return make_job(db_session, skills=skills)


def test_exact_match_gives_full_skill_component(db_session):
    job = _job(db_session, [("Python", True, True), ("AWS", False, True)])
    result = explain_match(job, {"python", "AWS"}, ["Backend Engineering"], "Senior")
    assert result["components"]["skills"]["score"] == 1.0
    assert result["mode"] == "rules"
    assert result["matched_count"] == 2 and result["missing_count"] == 0
    assert result["score"] == 1.0


def test_missing_core_skill_weighs_more_than_missing_other(db_session):
    job = _job(db_session, [("Python", True, True), ("Docker", False, False)])
    miss_core = explain_match(job, {"Docker"}, [], None)["components"]["skills"]["score"]
    miss_other = explain_match(job, {"Python"}, [], None)["components"]["skills"]["score"]
    assert miss_core == round(1 / 4, 4)
    assert miss_other == round(3 / 4, 4)
    assert miss_core < miss_other


def test_related_skill_gets_half_credit_with_embedder(db_session):
    job = _job(db_session, [("PostgreSQL", False, False)])
    embedder = StubEmbedder({"PostgreSQL": [1.0, 0.0], "MySQL": [0.9, 0.1], "Cooking": [0.0, 1.0]})
    result = explain_match(job, {"MySQL", "Cooking"}, [], None, embedder)
    assert result["mode"] == "embeddings"
    assert result["skills"][0]["status"] == "related"
    assert result["skills"][0]["related_to"] == "MySQL"
    assert result["components"]["skills"]["score"] == 0.5
    assert sorted(embedder.inputs) == ["Cooking", "MySQL", "PostgreSQL"]


def test_embedding_inputs_contain_only_skill_names(db_session):
    job = _job(db_session, [("Kubernetes", False, False)])
    embedder = HashingFakeEmbeddings()
    explain_match(job, {"Python"}, ["Backend Engineering"], "Senior", embedder)
    assert sorted(embedder.inputs) == ["Kubernetes", "Python"]


def test_embedder_failure_falls_back_to_rules(db_session):
    job = _job(db_session, [("Kubernetes", False, False)])
    result = explain_match(job, {"Python"}, [], None, FailingEmbedder())
    assert result["mode"] == "rules"
    assert result["skills"][0]["status"] == "missing"


def test_job_without_skills_is_low_confidence(db_session):
    job = _job(db_session, [])
    result = explain_match(job, {"Python"}, [], None)
    assert result["low_confidence"] is True
    assert result["components"]["skills"]["score"] == 0.5
    assert 0 <= result["score"] <= 1


def test_score_is_clamped_and_action_plan_priorities(db_session):
    job = _job(db_session, [("Python", True, True), ("AWS", False, True), ("Docker", False, False)])
    result = explain_match(job, set(), [], None)
    assert 0 <= result["score"] <= 1
    plan, _ = build_action_plan(result)
    assert [(p["skill"], p["priority"], p["effort"]) for p in plan] == [
        ("Python", "high", "large"),
        ("AWS", "medium", "medium"),
        ("Docker", "low", "small"),
    ]
    assert len(plan[0]["steps"]) == 3


def test_no_skills_job_object_without_db():
    job = SimpleNamespace(skills=[], role_family=None, seniority=None, remote_policy=None, title="T")
    assert explain_match(job, [], [], None)["low_confidence"] is True  # type: ignore[arg-type]
