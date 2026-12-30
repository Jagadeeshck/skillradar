from __future__ import annotations
import json
import pytest
from career_helpers import ES_ENGINEER_TEXT, ES_TITLES, FRONTEND_TEXT
from seeker_helpers import make_job
from app.services import career_taxonomy, job_role_index
from app.services.career_roles import ResumeFacts, assess
from app.services.fit_scale import to_percent
from app.services.job_role_index import JobRoleIndex
EMPTY = JobRoleIndex()
def by_id(results):  # type: ignore[no-untyped-def]
    return {r.family.id: r for r in results}
# ---------------------------------------------------------------- taxonomy
def test_taxonomy_loads_and_is_valid():
    taxonomy = career_taxonomy.load_taxonomy()
    assert taxonomy.version == 1 and len(taxonomy.families) >= 10
    ids = [f.id for f in taxonomy.families]
    assert len(set(ids)) == len(ids)
    for family in taxonomy.families:
        assert family.core_terms and family.title_patterns
        assert set(family.adjacent_from) <= set(ids)
def _data(**changes):  # type: ignore[no-untyped-def]
    family = {"id": "a", "label": "A", "summary": "s", "title_patterns": ["a"], "core_terms": [{"name": "X"}]}
    return {"version": 1, "families": [{**family, **changes}]}
@pytest.mark.parametrize("changes", [{"adjacent_from": ["missing"]}, {"core_terms": []}, {"core_terms": [{"name": " "}]}, {"title_patterns": []}])
def test_taxonomy_validation_rejects_bad_data(changes):  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        career_taxonomy.parse(_data(**changes))
def test_taxonomy_rejects_duplicate_ids():
    data = _data()
    data["families"].append(dict(data["families"][0]))
    with pytest.raises(ValueError):
        career_taxonomy.parse(data)
def test_taxonomy_file_is_plain_json_with_a_version():
    assert json.loads(career_taxonomy.TAXONOMY_FILE.read_text())["version"] == 1
# ---------------------------------------------------------------- scoring
def es_facts():  # type: ignore[no-untyped-def]
    return ResumeFacts(titles=tuple(ES_TITLES), text=ES_ENGINEER_TEXT, skills=("Elasticsearch", "Kafka"))
def test_elasticsearch_engineer_gets_search_strong_and_adjacent_roles_with_evidence():
    results = by_id(assess(es_facts(), career_taxonomy.load_taxonomy(), EMPTY))
    assert results["search-engineer"].tier == "strong"
    for family_id in ("observability-engineer", "siem-engineer", "data-engineer", "ai-search-engineer"):
        assert results[family_id].tier in ("strong", "stretch"), (family_id, results[family_id].score)
        ev = results[family_id].evidence
        assert ev.skills or ev.titles, family_id
    assert results["frontend-engineer"].tier == "none"
    assert results["frontend-engineer"].evidence.skills == []
def test_every_evidence_item_occurs_in_the_resume_text():
    text = ES_ENGINEER_TEXT.lower()
    for result in assess(es_facts(), career_taxonomy.load_taxonomy(), EMPTY):
        for item in [*result.evidence.titles, *result.evidence.skills, *result.evidence.achievements]:
            assert item.lower() in text, (result.family.id, item)
        assert len(result.evidence.achievements) <= 2 and all(len(a) <= 160 for a in result.evidence.achievements)
def test_frontend_only_resume_has_no_siem_or_observability_claim():
    facts = ResumeFacts(titles=("Frontend Developer",), text=FRONTEND_TEXT)
    results = by_id(assess(facts, career_taxonomy.load_taxonomy(), EMPTY))
    assert results["frontend-engineer"].tier == "strong"
    assert results["siem-engineer"].tier == "none" and results["observability-engineer"].tier == "none"
def test_a_bare_mention_of_elasticsearch_is_not_a_strong_match():
    facts = ResumeFacts(titles=(), text="I have heard of Elasticsearch.")
    for result in assess(facts, career_taxonomy.load_taxonomy(), EMPTY):
        assert result.tier == "none"
def test_title_with_one_term_is_not_strong():
    facts = ResumeFacts(titles=("Search Engineer",), text="Search Engineer at Acme. Worked with Solr.")
    assert by_id(assess(facts, career_taxonomy.load_taxonomy(), EMPTY))["search-engineer"].tier in ("stretch", "none")
def test_scores_are_integers_in_range_even_when_everything_matches():
    taxonomy = career_taxonomy.load_taxonomy()
    every = " ".join(f"{f.title_patterns[0]} " + " ".join(t.name for t in (*f.core_terms, *f.supporting_terms)) * 3 for f in taxonomy.families)
    facts = ResumeFacts(titles=tuple(f.title_patterns[0] for f in taxonomy.families), text=every)
    for result in assess(facts, taxonomy, EMPTY):
        assert isinstance(result.score, int) and 0 <= result.score <= 100
@pytest.mark.parametrize(("value", "expected"), [(0.6, 60), (0.996, 100), (1.7, 100), (-0.2, 0), (None, 0), (float("nan"), 0)])
def test_to_percent_clamps_and_rounds(value, expected):  # type: ignore[no-untyped-def]
    assert to_percent(value) == expected
def test_gaps_name_missing_core_terms_and_jobs_asking_is_null_outside_the_skill_catalogue(db_session):  # type: ignore[no-untyped-def]
    taxonomy = career_taxonomy.load_taxonomy()
    make_job(db_session, title="Search Engineer", skills=[("Elasticsearch", True, True)], role_family="Search Engineering")
    make_job(db_session, title="Search Engineer", skills=[("Elasticsearch", True, True)], role_family="Search Engineering", company="Beta")
    index = job_role_index.build_index(db_session, taxonomy)
    facts = ResumeFacts(titles=("Search Engineer",), text="Search Engineer. I use Solr.")
    gaps = {g.term: g.jobs_asking for g in by_id(assess(facts, taxonomy, index))["search-engineer"].gaps}
    assert "Solr" not in gaps and gaps["Elasticsearch"] == 2
    assert gaps["Query DSL"] is None  # not a skill in our catalogue, so no number is invented
# ---------------------------------------------------------------- job index
def test_index_counts_open_live_jobs_by_family(db_session):  # type: ignore[no-untyped-def]
    taxonomy = career_taxonomy.load_taxonomy()
    make_job(db_session, title="Observability Engineer")
    make_job(db_session, title="Senior SRE", company="B")
    make_job(db_session, title="Observability Engineer", company="C", status="closed")
    make_job(db_session, title="Observability Engineer", company="D", source="mock_indeed")
    make_job(db_session, title="Pastry Chef", company="E", role_family="Culinary")
    index = job_role_index.build_index(db_session, taxonomy)
    assert index.open_count("observability-engineer") == 2
    assert index.open_count("frontend-engineer") == 0
def test_salary_needs_the_sample_threshold(db_session):  # type: ignore[no-untyped-def]
    taxonomy = career_taxonomy.load_taxonomy()
    pay = {"employment_type": "permanent", "currency": "GBP", "salary_source": "structured"}
    for i in range(2):
        make_job(db_session, title="SIEM Engineer", company=f"S{i}", salary_min_annual=60000, salary_max_annual=80000, **pay)
    index = job_role_index.build_index(db_session, taxonomy)
    assert index.salary("siem-engineer")["status"] == "insufficient_data"
    assert index.salary("siem-engineer", min_sample=2) == {"status": "ok", "currency": "GBP", "p25": 70000, "median": 70000, "p75": 70000, "sample_size": 2}
    assert index.salary("frontend-engineer")["sample_size"] == 0
def test_index_cache_is_cleared_by_clear(db_session):  # type: ignore[no-untyped-def]
    taxonomy = career_taxonomy.load_taxonomy()
    assert job_role_index.get_index(db_session, taxonomy).open_count("observability-engineer") == 0
    make_job(db_session, title="Observability Engineer")
    assert job_role_index.get_index(db_session, taxonomy).open_count("observability-engineer") == 0
    job_role_index.clear()
    assert job_role_index.get_index(db_session, taxonomy).open_count("observability-engineer") == 1
# ---------------------------------------------------------------- API
import logging
from career_helpers import make_text_resume
from app.ai.embeddings import HashingFakeEmbeddings
from app.models import CareerRolePreference
def _roles(client, headers, **params):  # type: ignore[no-untyped-def]
    response = client.get("/career/roles", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()
def test_no_resume_returns_guided_state_never_404(raw_client, make_user, auth_headers, db_session):  # type: ignore[no-untyped-def]
    make_job(db_session, title="Observability Engineer", role_family="Platform Engineering")
    body = _roles(raw_client, auth_headers(make_user("job_seeker")))
    assert body["needs_resume"] is True and body["items"] == []
    assert [s["href"] for s in body["steps"]] == ["/resume", "/resume", "/agent"]
    assert len(body["explore"]) == len(career_taxonomy.load_taxonomy().families)
    assert all(i["score"] is None and i["tier"] == "explore" for i in body["explore"])
    assert body["explore"][0]["id"] == "observability-engineer" and body["explore"][0]["open_jobs"] == 1
    assert body["mode"] == "rules"
def test_pinning_without_a_resume_shows_your_pick_with_no_score(raw_client, make_user, auth_headers):  # type: ignore[no-untyped-def]
    headers = auth_headers(make_user("job_seeker"))
    assert raw_client.put("/career/roles/siem-engineer/preference", json={"state": "pinned"}, headers=headers).status_code == 200
    body = _roles(raw_client, headers)
    assert [(i["id"], i["tier"], i["score"]) for i in body["items"]] == [("siem-engineer", "pick", None)]
    assert "siem-engineer" not in [i["id"] for i in body["explore"]]
def test_elasticsearch_resume_through_the_api(raw_client, make_user, auth_headers, db_session):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES)
    body = _roles(raw_client, auth_headers(user))
    tiers = {i["id"]: i for i in body["items"]}
    assert body["needs_resume"] is False and body["mode"] == "rules"
    assert tiers["search-engineer"]["tier"] == "strong"
    for family_id in ("observability-engineer", "siem-engineer", "data-engineer", "ai-search-engineer"):
        assert tiers[family_id]["tier"] in ("strong", "stretch") and tiers[family_id]["evidence"]["skills"]
    assert "frontend-engineer" not in tiers
    assert "frontend-engineer" in [i["id"] for i in body["not_enough_evidence"]]
    assert all(isinstance(i["score"], int) and 0 <= i["score"] <= 100 for i in [*body["items"], *body["not_enough_evidence"]])
    order = [(i["tier"], -i["score"]) for i in body["items"]]
    assert order == sorted(order, key=lambda t: (["strong", "stretch", "pick"].index(t[0]), t[1]))
def test_hide_and_pin_persist_and_undo(raw_client, make_user, auth_headers, db_session):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    headers = auth_headers(user)
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES)
    assert raw_client.put("/career/roles/siem-engineer/preference", json={"state": "hidden"}, headers=headers).json() == {"role_id": "siem-engineer", "state": "hidden"}
    assert raw_client.put("/career/roles/frontend-engineer/preference", json={"state": "pinned"}, headers=headers).status_code == 200
    body = _roles(raw_client, headers)  # the write cleared the cache
    assert "siem-engineer" not in [i["id"] for i in body["items"]]
    assert [i["id"] for i in body["hidden"]] == ["siem-engineer"] and body["hidden"][0]["hidden"] is True
    pick = next(i for i in body["items"] if i["id"] == "frontend-engineer")
    assert pick["tier"] == "pick" and pick["pinned"] is True and pick["score"] == 0 and pick["gaps"]
    assert raw_client.put("/career/roles/siem-engineer/preference", json={"state": "none"}, headers=headers).status_code == 200
    assert db_session.query(CareerRolePreference).count() == 1
    assert "siem-engineer" in [i["id"] for i in _roles(raw_client, headers)["items"]]
def test_preference_rejects_unknown_role_and_state(raw_client, make_user, auth_headers):  # type: ignore[no-untyped-def]
    headers = auth_headers(make_user("job_seeker"))
    assert raw_client.put("/career/roles/nope/preference", json={"state": "hidden"}, headers=headers).status_code == 404
    assert raw_client.put("/career/roles/siem-engineer/preference", json={"state": "loved"}, headers=headers).status_code == 422
def test_embeddings_only_reorder_within_equal_tier_and_score(raw_client, make_user, auth_headers, db_session, monkeypatch):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES)
    headers = auth_headers(user)
    plain = _roles(raw_client, headers, refresh=True)
    monkeypatch.setattr("app.api.career.get_embedder", lambda: HashingFakeEmbeddings())
    fancy = _roles(raw_client, headers, refresh=True)
    assert fancy["mode"] == "rules+embeddings" and plain["mode"] == "rules"
    key = lambda body: {i["id"]: (i["tier"], i["score"]) for i in body["items"]}  # noqa: E731
    assert key(plain) == key(fancy)
    scores = [(i["tier"], -i["score"]) for i in fancy["items"]]
    assert scores == sorted(scores, key=lambda t: (["strong", "stretch", "pick"].index(t[0]), t[1]))
def test_a_failing_embedder_keeps_rules_mode(raw_client, make_user, auth_headers, db_session, monkeypatch):  # type: ignore[no-untyped-def]
    class Broken:
        def embed(self, texts):  # type: ignore[no-untyped-def]
            raise RuntimeError("model missing")
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES)
    monkeypatch.setattr("app.api.career.get_embedder", lambda: Broken())
    assert _roles(raw_client, auth_headers(user))["mode"] == "rules"
def test_cache_serves_a_second_call_and_resume_write_clears_it(raw_client, make_user, auth_headers, db_session):  # type: ignore[no-untyped-def]
    from app.services import profile_overview
    user = make_user("job_seeker")
    headers = auth_headers(user)
    assert _roles(raw_client, headers)["needs_resume"] is True
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES)  # a new resume id is a new cache key
    assert _roles(raw_client, headers)["needs_resume"] is False
    profile_overview.invalidate(user.id)  # the existing invalidation hook also clears the career cache
    from app.services import career_cache
    assert not [k for k in career_cache._cache if k[0] == user.id]
def test_logs_never_contain_resume_text_or_titles(raw_client, make_user, auth_headers, db_session, caplog):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES)
    with caplog.at_level(logging.DEBUG):
        _roles(raw_client, auth_headers(user))
        raw_client.put("/career/roles/siem-engineer/preference", json={"state": "hidden"}, headers=auth_headers(user))
    logged = caplog.text + " ".join(str(getattr(r, "ecs", "")) for r in caplog.records)
    for secret in ("Northwind", "Alex Example", "Senior Elasticsearch Engineer", "BM25", "zero-result", user.id):
        assert secret not in logged
# ---------------------------------------------------------------- optional LLM phrasing
class FakeLLM:
    name = "fake"
    def __init__(self, reply=None, error=None):  # type: ignore[no-untyped-def]
        self.reply, self.error, self.prompts = reply, error, []
    def complete_json(self, prompt, schema):  # type: ignore[no-untyped-def]
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return {"why": self.reply}
def _ai_user(db_session, make_user):  # type: ignore[no-untyped-def]
    from app.models import AgentPreferences
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES)
    db_session.add(AgentPreferences(user_id=user.id, use_ai=True))
    db_session.commit()
    return user
def _search_why(raw_client, headers):  # type: ignore[no-untyped-def]
    return next(i for i in _roles(raw_client, headers, refresh=True)["items"] if i["id"] == "search-engineer")["why"]
def test_llm_phrasing_is_used_when_valid_and_never_sees_resume_text(raw_client, make_user, auth_headers, db_session, monkeypatch):  # type: ignore[no-untyped-def]
    user = _ai_user(db_session, make_user)
    llm = FakeLLM("Your work with Elasticsearch and Lucene fits this role well.")
    monkeypatch.setattr("app.api.career.get_llm_provider", lambda: llm)
    why = _search_why(raw_client, auth_headers(user))
    assert why.endswith("Your work with Elasticsearch and Lucene fits this role well.") and why.startswith("Your latest title")
    assert llm.prompts and not any(w in " ".join(llm.prompts) for w in ("Northwind", "Alex", "Contoso", "zero-result"))
def test_llm_phrasing_that_invents_a_skill_or_fails_keeps_the_template(raw_client, make_user, auth_headers, db_session, monkeypatch):  # type: ignore[no-untyped-def]
    user = _ai_user(db_session, make_user)
    headers = auth_headers(user)
    for llm in (FakeLLM("You are an expert in Kubernetes, Terraform and Rust."), FakeLLM(error=TimeoutError("slow")), FakeLLM("")):
        monkeypatch.setattr("app.api.career.get_llm_provider", lambda llm=llm: llm)
        assert "which this role asks for." in _search_why(raw_client, headers)
def test_llm_is_not_called_unless_the_user_turned_ai_on(raw_client, make_user, auth_headers, db_session, monkeypatch):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES)
    llm = FakeLLM("Your work with Elasticsearch fits.")
    monkeypatch.setattr("app.api.career.get_llm_provider", lambda: llm)
    _roles(raw_client, auth_headers(user))
    assert llm.prompts == []
def test_catalogue_now_knows_observability_and_security_tools():
    from app.services.classifier import SKILL_CATALOG
    assert {"Kibana", "Splunk", "SIEM", "OpenTelemetry", "Prometheus", "Grafana", "Logstash", "Datadog"} <= set(SKILL_CATALOG)
