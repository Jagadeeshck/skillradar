from __future__ import annotations

import json

import pytest
from seeker_helpers import make_job, make_resume

from app.ai.base import AIProviderError
from app.models import LearningResource, StudyPlan
from app.services.learning import seed_resources


class FakeLLM:
    name = "fake"

    def __init__(self, response=None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.prompts: list[str] = []

    def complete_json(self, prompt, schema):
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return self.response


def _res(db, skill, title, rtype="docs", level="beginner", hours=4, free=True, url=None):
    row = LearningResource(skill_name=skill, title=title, url=url or f"https://example.test/{skill}/{title}".replace(" ", "-"), provider="P", type=rtype, level=level, is_free=free, est_hours=hours)
    db.add(row)
    db.commit()
    return row


@pytest.fixture
def world(db_session, make_user):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=["Python"])
    job = make_job(db_session, "Platform", skills=[("Python", True, True), ("AWS", True, True), ("Docker", False, True), ("Kafka", False, False)], source="greenhouse")
    res = {
        "aws_docs": _res(db_session, "AWS", "AWS docs", "docs", hours=6),
        "aws_course": _res(db_session, "AWS", "AWS course", "course", hours=10),
        "aws_paid": _res(db_session, "AWS", "AWS paid", "docs", level="advanced", free=False, hours=10),
        "docker_docs": _res(db_session, "Docker", "Docker docs", "docs", hours=4),
        "docker_practice": _res(db_session, "Docker", "Docker lab", "practice", hours=4),
    }
    return {"user": user, "job": job, "res": res}


def _post(client, headers, **body):
    return client.post("/study-plans", json=body, headers=headers)


def _all_items(plan):
    return [item for week in plan["weeks"] for item in week["items"]]


def test_rules_plan_deterministic_free_only_and_weeks(raw_client, world, auth_headers):
    headers = auth_headers(world["user"])
    body = {"target_job_ids": [world["job"].id], "weeks": 4, "hours_per_week": 5, "use_ai": False}
    first = _post(raw_client, headers, **body)
    assert first.status_code == 201
    plan = first.json()
    assert plan["mode"] == "rules"
    assert plan["plan"]["gap_skills"] == ["AWS", "Docker", "Kafka"]
    assert plan["plan"]["uncovered_skills"] == ["Kafka"]
    items = _all_items(plan["plan"])
    assert "AWS paid" not in {i["title"] for i in items}
    assert all(i["is_free"] and not i["is_suggestion"] for i in items)
    assert max(w["week"] for w in plan["plan"]["weeks"]) <= 4
    assert [i["title"] for i in items if i["skill"] == "AWS"] == ["AWS docs", "AWS course"]
    second = _post(raw_client, headers, **body).json()
    assert second["plan"] == plan["plan"]
    # AWS needs 6h at 5h/week: weeks 1-2; Docker follows in week 2
    assert [w["week"] for w in plan["plan"]["weeks"]] == [1, 2]
    assert plan["plan"]["weeks"][0]["focus"] == ["AWS"]
    assert plan["plan"]["weeks"][1]["focus"] == ["AWS", "Docker"]


def test_free_only_false_includes_paid_and_short_plan_defers(raw_client, world, auth_headers):
    headers = auth_headers(world["user"])
    plan = _post(raw_client, headers, target_job_ids=[world["job"].id], free_only=False, use_ai=False).json()["plan"]
    assert "AWS paid" in {i["title"] for i in _all_items(plan)}
    short = _post(raw_client, headers, target_job_ids=[world["job"].id], weeks=2, hours_per_week=3, use_ai=False).json()["plan"]
    assert short["deferred_skills"] == ["Docker"]


def test_target_role_plan(raw_client, world, auth_headers):
    plan = _post(raw_client, auth_headers(world["user"]), target_role="Backend Engineering", use_ai=False).json()
    assert plan["mode"] == "rules" and "AWS" in plan["plan"]["gap_skills"]
    assert plan["inputs"]["target_role"] == "Backend Engineering"


def _ai_response(world, extra_ids=(), suggestions=()):
    ids = [world["res"]["aws_docs"].id, world["res"]["docker_docs"].id, *extra_ids]
    return {"weeks": [{"week": 1, "focus": ["AWS", "Docker"], "resource_ids": ids, "suggestions": list(suggestions)}]}


def test_ai_path_valid(raw_client, world, auth_headers, monkeypatch):
    llm = FakeLLM(_ai_response(world, suggestions=[{"skill": "Kafka", "title": "Read the Kafka intro"}]))
    monkeypatch.setattr("app.api.study_plans.get_llm_provider", lambda: llm)
    response = _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id])
    assert response.status_code == 201
    plan = response.json()
    assert plan["mode"] == "ai"
    items = _all_items(plan["plan"])
    catalog_ids = {r.id for r in world["res"].values()}
    for item in items:
        if item["is_suggestion"]:
            assert item["url"] is None and item["resource_id"] is None
        else:
            assert item["resource_id"] in catalog_ids and item["url"].startswith("https://")
    assert [i["title"] for i in items if i["is_suggestion"]] == ["Read the Kafka intro"]
    assert len(llm.prompts) == 1


def test_ai_unknown_resource_id_and_unknown_skill_dropped(raw_client, world, auth_headers, monkeypatch):
    response = _ai_response(world, extra_ids=[999999], suggestions=[{"skill": "Cobol", "title": "bad"}])
    response["weeks"][0]["focus"].append("Cobol")
    monkeypatch.setattr("app.api.study_plans.get_llm_provider", lambda: FakeLLM(response))
    plan = _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id]).json()
    assert plan["mode"] == "ai"
    assert 999999 not in {i["resource_id"] for i in _all_items(plan["plan"])}
    assert not [i for i in _all_items(plan["plan"]) if i["is_suggestion"]]
    assert "Cobol" not in plan["plan"]["weeks"][0]["focus"]


def test_ai_paid_resource_not_offered_when_free_only(raw_client, world, auth_headers, monkeypatch):
    response = _ai_response(world, extra_ids=[world["res"]["aws_paid"].id])
    monkeypatch.setattr("app.api.study_plans.get_llm_provider", lambda: FakeLLM(response))
    plan = _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id]).json()
    assert world["res"]["aws_paid"].id not in {i["resource_id"] for i in _all_items(plan["plan"])}


@pytest.mark.parametrize(
    "llm",
    [
        FakeLLM({"unexpected": True}),
        FakeLLM({"weeks": [{"week": 1, "resource_ids": [424242]}]}),
        FakeLLM({"weeks": "nope"}),
        FakeLLM(error=AIProviderError("down")),
        FakeLLM(error=json.JSONDecodeError("bad", "x", 0)),
    ],
)
def test_ai_failures_fall_back_to_rules(raw_client, world, auth_headers, monkeypatch, llm):
    monkeypatch.setattr("app.api.study_plans.get_llm_provider", lambda: llm)
    response = _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id])
    assert response.status_code == 201
    assert response.json()["mode"] == "rules"
    assert all(not i["is_suggestion"] for i in _all_items(response.json()["plan"]))


def test_fallback_provider_used_when_local_fails(raw_client, world, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.study_plans.get_llm_provider", lambda: FakeLLM(error=AIProviderError("down")))
    monkeypatch.setattr("app.api.study_plans.get_fallback_provider", lambda: FakeLLM(_ai_response(world)))
    assert _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id]).json()["mode"] == "ai"


def test_no_provider_and_use_ai_false(raw_client, world, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.study_plans.get_llm_provider", lambda: None)
    monkeypatch.setattr("app.api.study_plans.get_fallback_provider", lambda: None)
    assert _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id]).json()["mode"] == "rules"
    llm = FakeLLM(_ai_response(world))
    monkeypatch.setattr("app.api.study_plans.get_llm_provider", lambda: llm)
    assert _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id], use_ai=False).json()["mode"] == "rules"
    assert llm.prompts == []


def test_prompt_has_no_resume_pii(raw_client, world, auth_headers, db_session, monkeypatch):
    profile = make_resume(db_session, world["user"], skills=["Python"])
    profile.extracted_text = "Jane Doe jane.doe@example.com +44 7700 900123 12 Baker Street London https://linkedin.com/in/jane"
    db_session.commit()
    _res(db_session, "Kafka", "Kafka guide jane.doe@example.com", "docs")
    llm = FakeLLM(_ai_response(world))
    monkeypatch.setattr("app.api.study_plans.get_llm_provider", lambda: llm)
    _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id])
    prompt = llm.prompts[0]
    for needle in ("jane", "@", "7700", "Baker", "linkedin", "Jane Doe"):
        assert needle not in prompt
    assert "AWS" in prompt and "AWS docs" in prompt


def test_input_validation_and_errors(raw_client, world, auth_headers):
    headers = auth_headers(world["user"])
    assert _post(raw_client, headers, target_job_ids=[999999]).status_code == 404
    assert _post(raw_client, headers, target_role="Astronaut").status_code == 422
    assert _post(raw_client, headers, target_job_ids=[world["job"].id], target_role="Backend Engineering").status_code == 422
    assert _post(raw_client, headers, target_job_ids=[1, 2, 3, 4, 5, 6]).status_code == 422
    for bad in ({"weeks": 1}, {"weeks": 13}, {"hours_per_week": 0}, {"hours_per_week": 41}):
        assert _post(raw_client, headers, **bad).status_code == 422


def test_no_resume_404(raw_client, make_user, auth_headers):
    user = make_user("job_seeker")
    assert _post(raw_client, auth_headers(user), use_ai=False).status_code == 404


def test_crud_isolation_and_role_gates(raw_client, world, make_user, auth_headers, db_session):
    owner, other = world["user"], make_user("job_seeker")
    plan = _post(raw_client, auth_headers(owner), target_job_ids=[world["job"].id], use_ai=False).json()
    assert [p["id"] for p in raw_client.get("/study-plans", headers=auth_headers(owner)).json()] == [plan["id"]]
    assert raw_client.get(f"/study-plans/{plan['id']}", headers=auth_headers(owner)).json()["plan"] == plan["plan"]
    assert raw_client.get("/study-plans", headers=auth_headers(other)).json() == []
    assert raw_client.get(f"/study-plans/{plan['id']}", headers=auth_headers(other)).status_code == 404
    assert raw_client.delete(f"/study-plans/{plan['id']}", headers=auth_headers(other)).status_code == 404
    assert db_session.query(StudyPlan).count() == 1
    assert raw_client.delete(f"/study-plans/{plan['id']}", headers=auth_headers(owner)).status_code == 204
    assert raw_client.get(f"/study-plans/{plan['id']}", headers=auth_headers(owner)).status_code == 404
    recruiter = make_user("recruiter")
    for method, path in (("get", "/study-plans"), ("post", "/study-plans"), ("get", "/study-plans/1"), ("delete", "/study-plans/1")):
        assert getattr(raw_client, method)(path).status_code == 401
        assert getattr(raw_client, method)(path, headers=auth_headers(recruiter)).status_code == 403


def test_seeded_catalog_produces_plan(raw_client, world, auth_headers, db_session):
    seed_resources(db_session)
    plan = _post(raw_client, auth_headers(world["user"]), target_job_ids=[world["job"].id], use_ai=False).json()["plan"]
    assert plan["uncovered_skills"] == []
