from __future__ import annotations
import json
import logging
import pytest
from search_helpers import FakeES, make_indexer
from seeker_helpers import make_job
from app.ai.embeddings import HashingFakeEmbeddings
from app.models import AgentPreferences, InterviewPrep, LearningResource, ResumeProfile, StudyPlan
from app.services import profile_overview
SECRET_TEXT = "ZEBRA-SECRET-LINE Jane Roe jane.roe@example.test 07700 900123"
@pytest.fixture(autouse=True)
def fresh_cache():
    profile_overview.clear_cache()
    yield
    profile_overview.clear_cache()
@pytest.fixture
def es(monkeypatch):
    fake = FakeES()
    holder = {"embedder": None}
    monkeypatch.setattr("app.api.profile.JobSearchIndexer", lambda: make_indexer(fake, holder["embedder"]))
    monkeypatch.setattr("app.api.profile.get_search_embedder", lambda: holder["embedder"])
    fake.holder = holder
    return fake
def add_resume(db, user, skills, text, titles=("Platform Engineer",), roles=("Platform Engineering",), **fields):
    resume = ResumeProfile(
        owner_user_id=user.id, original_filename="jane-roe-cv.docx", extracted_text=text, extracted_skills=list(skills),
        target_roles=list(roles), titles=list(titles), education=fields.pop("education", ["BSc Computer Science"]),
        seniority="Senior", years_experience=8.0, **fields,
    )
    db.add(resume)
    db.commit()
    return resume
def live_job(db, title="Platform Engineer", skills=(("Kubernetes", True, True), ("Python", True, True)), **fields):
    return make_job(db, title=title, skills=list(skills), source="greenhouse", role_family="Platform Engineering", country_code="GB", **fields)
def full_user(db, make_user):
    user = make_user("job_seeker")
    add_resume(db, user, ["Python", "Kubernetes"], f"Platform Engineer. Python Python Kubernetes. AWS Certified Solutions Architect. {SECRET_TEXT}")
    return user
def test_full_resume_user_gets_every_section(raw_client, make_user, auth_headers, db_session, es):
    user = full_user(db_session, make_user)
    for i in range(6):
        live_job(db_session, title=f"Platform Engineer {i}", skills=(("Python", True, True), ("Terraform", True, True)), salary_source="structured", currency="GBP", salary_min_annual=70000 + i, salary_max_annual=90000, employment_type="permanent")
    db_session.add(LearningResource(skill_name="Terraform", title="Terraform Tutorials", url="https://developer.hashicorp.com/terraform/tutorials", provider="HashiCorp", type="docs", level="beginner", is_free=True))
    db_session.add(AgentPreferences(user_id=user.id, enabled=True, titles=["Platform Engineer"], countries=["GB"], salary_floor=80000, currency="GBP", role_families=["Platform Engineering"]))
    db_session.add(StudyPlan(user_id=user.id, title="Plan A", inputs={}, plan={}))
    db_session.add(InterviewPrep(user_id=user.id, title="Prep", content={}))
    db_session.commit()
    body = raw_client.get("/profile/overview", headers=auth_headers(user)).json()
    assert body["onboarding"] is False and body["account"]["role"] == "job_seeker"
    resume = body["resume"]
    assert resume["strong_skills"] == ["Python"] and resume["partial_skills"] == ["Kubernetes"]
    assert resume["certifications"] == ["AWS Certified Solutions Architect"]
    assert "Terraform" in resume["gaps"] and resume["seniority"] == "Senior"
    assert resume["titles"] == ["Platform Engineer"] and resume["domains"]
    assert body["snapshot"]["summary"].startswith("Senior Platform Engineer") and 1 <= len(body["snapshot"]["strengths"]) <= 3
    assert body["fit_mode"] == "keyword" and 1 <= len(body["recommended_jobs"]) <= 8
    assert {"fit", "why", "missing", "job"} <= set(body["recommended_jobs"][0])
    build = {item["skill"]: item for item in body["skills_to_build"]}
    assert build["Terraform"]["resources"][0]["title"] == "Terraform Tutorials"
    assert body["study_plan"]["title"] == "Plan A"
    assert any(p["is_current"] and p["name"] == "infrastructure" for p in body["career_paths"])
    assert body["salary"]["currency"] == "GBP" and body["salary"]["your_floor"] == 80000 and body["salary"]["sample_size"] == 6
    done = {c["id"]: c["done"] for c in body["checklist"]}
    assert done["resume"] and done["agent"] and done["preferences"] and done["study_plan"] and done["interview"] and not done["application"]
    assert body["agent"]["enabled"] is True and body["applications"]["total"] == 0
    assert 0 < body["completeness"] < 100 and {a["id"] for a in body["next_actions"]} <= {c["id"] for c in body["checklist"]}
    assert {link["href"] for link in body["links"]} >= {"/interview", "/skill-graph"}
def test_applications_are_counted_by_status(raw_client, make_user, auth_headers, db_session, es):
    user = full_user(db_session, make_user)
    job = live_job(db_session)
    headers = auth_headers(user)
    raw_client.post("/applications", json={"job_id": job.id}, headers=headers)
    body = raw_client.get("/profile/overview?refresh=true", headers=headers).json()
    assert body["applications"]["total"] == 1 and body["applications"]["by_status"] == {"saved": 1}
    assert body["applications"]["last_30_days"] == 1
def test_hybrid_mode_with_an_embedder(raw_client, make_user, auth_headers, db_session, es):
    user = full_user(db_session, make_user)
    job = live_job(db_session)
    es.knn_ids, es.bm25_ids = [job.id], [job.id]
    es.holder["embedder"] = HashingFakeEmbeddings()
    body = raw_client.get("/profile/overview", headers=auth_headers(user)).json()
    assert body["fit_mode"] == "hybrid" and body["recommended_jobs"][0]["job"]["id"] == job.id
def test_user_without_a_resume_gets_the_onboarding_structure(raw_client, make_user, auth_headers, es):
    response = raw_client.get("/profile/overview", headers=auth_headers(make_user("job_seeker")))
    assert response.status_code == 200
    body = response.json()
    assert body["onboarding"] is True and body["resume"] is None and body["snapshot"] is None
    assert body["recommended_jobs"] == [] and body["completeness"] == 0
    assert body["next_actions"][0]["id"] == "resume" and body["next_actions"][0]["href"] == "/resume"
    assert len(body["checklist"]) == 7
def test_requires_authentication_and_the_job_seeker_role(raw_client, make_user, auth_headers, es):
    assert raw_client.get("/profile/overview").status_code == 401
    assert raw_client.get("/profile/overview", headers=auth_headers(make_user("recruiter"))).status_code == 403
    assert raw_client.get("/profile/overview", headers=auth_headers(make_user("admin"))).status_code == 403
def test_another_users_data_never_appears(raw_client, make_user, auth_headers, db_session, es):
    a, b = make_user("job_seeker"), make_user("job_seeker")
    add_resume(db_session, a, ["Python", "Kubernetes"], "Alpha text Python Python. ALPHA-ONLY-MARKER", titles=("Platform Engineer",))
    add_resume(db_session, b, ["Rust", "Haskell"], "Bravo text Rust Rust. BRAVO-ONLY-MARKER", titles=("Compiler Engineer",), roles=("Backend Engineering",), education=["MSc Quantum Origami"])
    db_session.add_all([StudyPlan(user_id=b.id, title="Bravo plan", inputs={}, plan={}), AgentPreferences(user_id=b.id, titles=["Bravo Title"], countries=["NL"], salary_floor=123456, enabled=True)])
    db_session.commit()
    live_job(db_session, skills=(("Python", True, True),))
    mine = json.dumps(raw_client.get("/profile/overview", headers=auth_headers(a)).json())
    theirs = json.dumps(raw_client.get("/profile/overview", headers=auth_headers(b)).json())
    for leak in ("Rust", "Haskell", "Compiler Engineer", "Quantum Origami", "Bravo plan", "Bravo Title", "123456", b.email, b.id):
        assert leak not in mine
    for leak in ("Kubernetes", "Platform Engineer", "Alpha", a.email, a.id):
        assert leak not in theirs
def test_response_has_no_resume_text_or_file_name(raw_client, make_user, auth_headers, db_session, es):
    user = full_user(db_session, make_user)
    raw = raw_client.get("/profile/overview", headers=auth_headers(user)).text
    for leaked in ("ZEBRA-SECRET", "jane-roe-cv", "Jane Roe", "07700", "extracted_text", "original_filename"):
        assert leaked not in raw
def test_logs_carry_no_pii(raw_client, make_user, auth_headers, db_session, es, caplog):
    user = full_user(db_session, make_user)
    with caplog.at_level(logging.DEBUG):
        raw_client.get("/profile/overview", headers=auth_headers(user))
    text = " ".join(f"{r.getMessage()} {getattr(r, 'ecs', '')}" for r in caplog.records)
    assert "profile overview" in text
    for leaked in (user.id, user.email, "ZEBRA-SECRET", "Jane Roe", "jane.roe", "jane-roe-cv"):
        assert leaked not in text
def test_result_is_cached_for_a_minute_and_refresh_bypasses_it(raw_client, make_user, auth_headers, db_session, es):
    user = full_user(db_session, make_user)
    headers = auth_headers(user)
    first = raw_client.get("/profile/overview", headers=headers).json()
    db_session.add(StudyPlan(user_id=user.id, title="Later plan", inputs={}, plan={}))
    db_session.commit()
    assert raw_client.get("/profile/overview", headers=headers).json()["generated_at"] == first["generated_at"]
    assert raw_client.get("/profile/overview?refresh=true", headers=headers).json()["study_plan"]["title"] == "Later plan"
def test_split_skills_and_certifications_helpers():
    assert profile_overview.split_skills(["Go", "C++", "Python"], "Go go C++ C++ Python") == (["Go", "C++"], ["Python"])
    assert profile_overview.find_certifications(["CISSP"], "PMP holder") == ["CISSP", "PMP"]
    assert profile_overview.find_certifications([], "pmpower") == []


def _no_fit(monkeypatch):
    from app.services.semantic_profile import FitResult
    monkeypatch.setattr(profile_overview, "fit_jobs", lambda *a, **k: FitResult(mode="keyword", reason=None, needs_resume=False, items=[]))


def test_skills_to_build_falls_back_to_live_jobs_of_the_target_roles(raw_client, make_user, auth_headers, db_session, es, monkeypatch):
    _no_fit(monkeypatch)
    user = full_user(db_session, make_user)
    for i in range(3):
        live_job(db_session, title=f"Platform Engineer {i}", skills=(("Python", True, True), ("Terraform", True, True)))
    live_job(db_session, title="Platform Engineer 9", skills=(("Helm", True, True),))  # one job only: below the minimum
    make_job(db_session, title="Platform Engineer 8", skills=[("Go", True, True)], source="mock", role_family="Platform Engineering")  # not a live source
    make_job(db_session, title="Platform Engineer 7", skills=[("Go", True, True)], source="mock", role_family="Platform Engineering")
    db_session.add(LearningResource(skill_name="Terraform", title="Terraform Tutorials", url="https://developer.hashicorp.com/terraform/tutorials", provider="HashiCorp", type="docs", level="beginner", is_free=True))
    db_session.commit()
    body = raw_client.get("/profile/overview", headers=auth_headers(user)).json()
    assert body["recommended_jobs"] == []
    build = body["skills_to_build"]
    assert [item["skill"] for item in build] == ["Terraform"]
    assert build[0]["jobs_asking"] == 3 and build[0]["basis"] == "target_roles"
    assert build[0]["resources"][0]["is_free"] is True
    assert body["resume"]["gaps"] == ["Terraform"]


def test_fit_pool_gaps_keep_their_basis_and_fallback_fills_the_rest(db_session, make_user):
    user = make_user("job_seeker")
    resume = add_resume(db_session, user, ["Python"], "x")
    for i in range(2):
        live_job(db_session, title=f"Platform Engineer {i}", skills=(("Terraform", True, True), ("Helm", True, True)))
    from types import SimpleNamespace
    pool = [SimpleNamespace(missing=["Kubernetes"])]
    gaps = profile_overview._build_gaps(db_session, pool, list(resume.extracted_skills), ["Platform Engineering"])
    assert [(g["skill"], g["basis"]) for g in gaps] == [("Kubernetes", "fit_pool"), ("Helm", "target_roles"), ("Terraform", "target_roles")]


def test_salary_ok_insufficient_and_no_target_role(raw_client, make_user, auth_headers, db_session, es, monkeypatch):
    _no_fit(monkeypatch)
    user = make_user("job_seeker")
    add_resume(db_session, user, ["Python"], "Python developer", titles=(), roles=())
    headers = auth_headers(user)
    # No stated or inferable role: explicit state, never null.
    no_role = raw_client.get("/profile/overview", headers=headers).json()["salary"]
    assert no_role["status"] == "no_target_role" and no_role["reason"]
    db_session.add(AgentPreferences(user_id=user.id, countries=["GB"], role_families=["Platform Engineering"], salary_floor=60000, currency="GBP"))
    db_session.commit()
    profile_overview.clear_cache()
    for i in range(2):
        live_job(db_session, salary_source="structured", currency="GBP", salary_min_annual=80000, salary_max_annual=90000, employment_type="permanent")
    few = raw_client.get("/profile/overview", headers=headers).json()["salary"]
    assert few["status"] == "insufficient_data" and few["sample_size"] == 2 and "Platform Engineering" in few["reason"] and few["market_median"] is None
    for i in range(4):
        live_job(db_session, salary_source="structured", currency="GBP", salary_min_annual=80000, salary_max_annual=90000, employment_type="permanent")
    profile_overview.clear_cache()
    ok = raw_client.get("/profile/overview", headers=headers).json()["salary"]
    assert ok["status"] == "ok" and ok["sample_size"] == 6 and ok["scope"] == "country" and ok["market_median"] == 85000 and ok["your_floor"] == 60000


def test_salary_retries_without_country_and_says_so(raw_client, make_user, auth_headers, db_session, es, monkeypatch):
    _no_fit(monkeypatch)
    user = full_user(db_session, make_user)
    db_session.add(AgentPreferences(user_id=user.id, countries=["DE"], role_families=["Platform Engineering"]))
    db_session.commit()
    for i in range(5):
        live_job(db_session, salary_source="structured", currency="GBP", salary_min_annual=70000, salary_max_annual=90000, employment_type="contract")
    salary = raw_client.get("/profile/overview", headers=auth_headers(user)).json()["salary"]
    assert salary["status"] == "ok" and salary["scope"] == "all_countries" and salary["employment_type"] == "any" and salary["country"] is None


def test_cache_is_bounded_and_prunes_expired_entries(monkeypatch):
    monkeypatch.setattr(profile_overview, "PROFILE_CACHE_MAX", 3)
    for i in range(10):
        profile_overview.store(f"u{i}", 1, 1000.0 + i, {"n": i})
    assert len(profile_overview._cache) == 3
    assert profile_overview.cached("u9", 1, 1010.0) == {"n": 9} and profile_overview.cached("u0", 1, 1010.0) is None
    profile_overview.store("fresh", 1, 5000.0, {})  # everything older than the TTL is dropped on store
    assert list(profile_overview._cache) == [("fresh", 1)]
    profile_overview.invalidate("nobody")
    assert len(profile_overview._cache) == 1


def test_cache_is_invalidated_by_preference_and_resume_writes(raw_client, make_user, auth_headers, db_session, es):
    user, other = full_user(db_session, make_user), make_user("job_seeker")
    add_resume(db_session, other, ["Rust"], "Rust Rust")
    headers = auth_headers(user)
    raw_client.get("/profile/overview", headers=headers)
    raw_client.get("/profile/overview", headers=auth_headers(other))
    keys = lambda uid: [k for k in profile_overview._cache if k[0] == uid]  # noqa: E731
    assert keys(user.id) and keys(other.id)
    assert raw_client.patch("/agent/preferences", json={"salary_floor": 55000, "currency": "GBP"}, headers=headers).status_code == 200
    assert not keys(user.id) and keys(other.id)  # the other user's entry is untouched
    first = raw_client.get("/profile/overview", headers=headers).json()
    assert first["agent"]["salary_floor"] == 55000
    assert keys(user.id)
    upload = raw_client.post("/resume/analyse", files={"file": ("cv.txt", b"Senior Platform Engineer with 8+ years using Kubernetes and Python.", "text/plain")}, headers=headers)
    assert upload.status_code == 200
    assert not keys(user.id) and keys(other.id)
    assert raw_client.put("/agent/preferences", json=raw_client.get("/agent/preferences", headers=headers).json(), headers=headers).status_code in (200, 422)
