from __future__ import annotations
from search_helpers import FakeES, make_indexer
from seeker_helpers import make_job, make_resume
from app.services.job_groups import fingerprint, group_duplicates, normalize
DESCRIPTION = "Build and run the distributed search platform. " * 20
def _three(db, company="Acme", title="Senior Engineer", description=DESCRIPTION):
    return [make_job(db, title=title, company=company, description=description, city=c, country_code=cc, apply_url=f"https://jobs.test/{cc}") for c, cc in (("Berlin", "DE"), ("Dublin", "IE"), ("Madrid", "ES"))]
def test_same_company_title_and_description_in_three_cities_is_one_group(db_session):
    jobs = _three(db_session)
    ((rep, locations),) = group_duplicates(jobs, job_of=lambda j: j)
    assert rep.id == jobs[0].id  # best ranked is the representative and keeps its own apply url
    assert [loc["job_id"] for loc in locations] == [j.id for j in jobs]
    assert [loc["city"] for loc in locations] == ["Berlin", "Dublin", "Madrid"]
    assert locations[0]["apply_url"] == "https://jobs.test/DE" and locations[2]["apply_url"] == "https://jobs.test/ES"
def test_different_company_title_or_description_is_not_merged(db_session):
    base = _three(db_session)[0]
    other_company = make_job(db_session, title="Senior Engineer", company="Globex", description=DESCRIPTION)
    other_title = make_job(db_session, title="Staff Engineer", company="Acme", description=DESCRIPTION)
    other_text = make_job(db_session, title="Senior Engineer", company="Acme", description="Completely different duties: sell insurance policies and visit clients every day. " * 10)
    groups = group_duplicates([base, other_company, other_title, other_text], job_of=lambda j: j)
    assert [rep.id for rep, _ in groups] == [base.id, other_company.id, other_title.id, other_text.id]
    assert all(len(locs) == 1 for _, locs in groups)
def test_near_identical_descriptions_merge_by_jaccard_and_title_case_is_ignored(db_session):
    a = make_job(db_session, title="Senior  Engineer!", company="Acme", description=DESCRIPTION + " Based in Berlin.")
    b = make_job(db_session, title="senior engineer", company="Acme", description=DESCRIPTION + " Based in Dublin office.")
    assert len(group_duplicates([a, b], job_of=lambda j: j)) == 1
    assert normalize("Senior  Engineer!") == "senior engineer"
    assert fingerprint(None) == fingerprint("")
def test_group_order_follows_the_best_ranked_member(db_session):
    jobs = _three(db_session)
    other = make_job(db_session, title="Data Engineer", company="Acme", description="Pipelines.")
    groups = group_duplicates([jobs[1], other, jobs[0], jobs[2]], job_of=lambda j: j)
    assert [rep.id for rep, _ in groups] == [jobs[1].id, other.id]
    assert [loc["job_id"] for loc in groups[0][1]] == [jobs[1].id, jobs[0].id, jobs[2].id]
def test_search_fit_and_profile_show_one_result_with_locations_and_the_apply_path_works_per_location(raw_client, db_session, make_user, auth_headers, monkeypatch):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Kubernetes"))
    jobs = _three(db_session)
    from app.models import JobSkill, Skill
    for name in ("Python", "Kubernetes"):
        skill = Skill(name=name)
        db_session.add(skill)
        db_session.flush()
        for job in jobs:
            db_session.add(JobSkill(job_id=job.id, skill_id=skill.id, is_core=True, is_required=True))
    db_session.commit()
    es = FakeES(bm25=[j.id for j in jobs])
    monkeypatch.setattr("app.api.job_search.JobSearchIndexer", lambda: make_indexer(es, None))
    monkeypatch.setattr("app.api.job_search.get_search_embedder", lambda: None)
    monkeypatch.setattr("app.api.profile.JobSearchIndexer", lambda: make_indexer(es, None), raising=False)
    headers = auth_headers(user)
    search = raw_client.get("/jobs/search", params={"q": "engineer"}).json()
    assert len(search["items"]) == 1 and [loc["job_id"] for loc in search["items"][0]["locations"]] == [j.id for j in jobs]
    fit = raw_client.get("/jobs/fit", headers=headers).json()
    assert len(fit["items"]) == 1 and len(fit["items"][0]["locations"]) == 3
    profile = raw_client.get("/profile/overview", headers=headers).json()
    assert len(profile["recommended_jobs"]) == 1 and len(profile["recommended_jobs"][0]["locations"]) == 3
    for location in search["items"][0]["locations"]:  # every location keeps a working job id
        assert raw_client.get(f"/jobs/{location['job_id']}").status_code == 200
        assert raw_client.post("/applications", json={"job_id": location["job_id"]}, headers=headers).status_code in (200, 201)
