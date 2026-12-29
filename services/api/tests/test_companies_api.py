from __future__ import annotations

from company_helpers import add_job

from app.models import Company


def _seed_live(db):  # type: ignore[no-untyped-def]
    add_job(db, "Elastic", "Search Engineer", skills=["Python", "Elasticsearch"], city="London", salary_min_annual=60000, salary_max_annual=80000, salary_source="structured", currency="GBP")
    add_job(db, "Elastic N.V.", "Data Engineer", skills=["Python", "Kafka"], role_family="Data Engineering", city="Berlin", country_code="DE", work_mode="remote")
    add_job(db, "Zalando", "Platform Engineer", source="lever", skills=["Kubernetes"], city="Berlin", country_code="DE", role_family="Platform Engineering")
    add_job(db, "Monzo", "Backend Engineer", source="ashby", skills=["Go"], city="Cardiff", work_mode="onsite")
    add_job(db, "Old Demo Ltd", "Demo Engineer", source="manual")
    add_job(db, "Mock Bank", "Mock Analyst", source="mock_linkedin")
    add_job(db, "Closed Co", "Closed Role", status="closed")


def test_list_is_distinct_live_companies_with_real_job_counts(raw_client, db_session):
    _seed_live(db_session)
    response = raw_client.get("/companies")
    assert response.status_code == 200
    body = response.json()
    assert [(c["name"], c["open_jobs"]) for c in body] == [("Elastic", 2), ("Monzo", 1), ("Zalando", 1)]
    assert response.headers["X-Total-Count"] == "3"
    elastic = body[0]
    assert elastic["origin"] == "live"
    assert {c["name"] for c in elastic["top_skills"]} == {"Python", "Elasticsearch", "Kafka"}
    assert elastic["top_skills"][0] == {"name": "Python", "count": 2}
    assert elastic["countries"] == ["DE", "GB"]
    assert elastic["remote_share"] == 0.5
    assert elastic["salary"] is None  # one salary sample is below min_salary_sample
    assert {"id", "name", "website", "career_url", "industry", "hq_country", "company_size", "revenue_rank", "created_at", "updated_at"} <= set(elastic)


def test_demo_and_mock_are_hidden_by_default_and_visible_for_admin_only(raw_client, db_session, make_user, auth_headers):
    _seed_live(db_session)
    names = {c["name"] for c in raw_client.get("/companies").json()}
    assert "Old Demo Ltd" not in names and "Mock Bank" not in names
    assert raw_client.get("/companies?origin=all").status_code == 401
    seeker = make_user("job_seeker")
    assert raw_client.get("/companies?origin=all", headers=auth_headers(seeker)).status_code == 403
    admin = make_user("admin")
    everything = {c["name"] for c in raw_client.get("/companies?origin=all", headers=auth_headers(admin)).json()}
    assert {"Old Demo Ltd", "Mock Bank", "Elastic"} <= everything


def test_filters(raw_client, db_session):
    _seed_live(db_session)
    assert [c["name"] for c in raw_client.get("/companies?country=DE").json()] == ["Elastic", "Zalando"]
    assert [c["name"] for c in raw_client.get("/companies?work_mode=onsite").json()] == ["Monzo"]
    assert [c["name"] for c in raw_client.get("/companies?role_family=Platform Engineering").json()] == ["Zalando"]
    assert [c["name"] for c in raw_client.get("/companies?skill=kafka").json()] == ["Elastic"]
    assert [c["name"] for c in raw_client.get("/companies?q=zal").json()] == ["Zalando"]
    assert raw_client.get("/companies?q=%25").json() == []
    assert [c["name"] for c in raw_client.get("/companies?min_salary=70000").json()] == ["Elastic"]
    assert raw_client.get("/companies?country=Germany").status_code == 422
    assert raw_client.get("/companies?work_mode=bogus").status_code == 422


def test_pagination_and_sort(raw_client, db_session):
    _seed_live(db_session)
    first = raw_client.get("/companies?limit=2&sort=name").json()
    second = raw_client.get("/companies?limit=2&offset=2&sort=name").json()
    assert [c["name"] for c in first] == ["Elastic", "Monzo"]
    assert [c["name"] for c in second] == ["Zalando"]
    assert raw_client.get("/companies?limit=101").status_code == 422
    assert [c["name"] for c in raw_client.get("/companies?sort=remote_share").json()][0] == "Elastic"


def test_salary_summary_needs_min_sample(raw_client, db_session):
    for index in range(5):
        add_job(db_session, "PayCo", f"Engineer {index}", salary_min_annual=50000 + index * 1000, salary_max_annual=60000 + index * 1000, salary_source="structured", currency="GBP")
    salary = raw_client.get("/companies").json()[0]["salary"]
    assert salary["currency"] == "GBP" and salary["sample_size"] == 5
    assert salary["min"] == 50000 and salary["max"] == 64000 and salary["median"] == 57000


def test_graph(raw_client, db_session):
    _seed_live(db_session)
    graph = raw_client.get("/companies/graph").json()
    assert {c["name"] for c in graph["companies"]} == {"Elastic", "Monzo", "Zalando"}
    assert {"name": "Python", "companies": 1} in graph["skills"]
    assert {e["skill"] for e in graph["edges"] if e["company_id"] == graph["companies"][0]["id"]} == {"Python", "Elasticsearch", "Kafka"}
    berlin = next(c for c in graph["cities"] if c["city"] == "Berlin")
    assert berlin["open_jobs"] == 2 and berlin["country_code"] == "DE" and 52 < berlin["lat"] < 53
    assert graph["capped"] is False
    assert raw_client.get("/companies/graph?country=GB").json()["companies"][0]["name"] == "Elastic"


def test_graph_counts_unknown_cities_as_unmapped(raw_client, db_session):
    add_job(db_session, "Nowhere Ltd", city="Atlantis")
    graph = raw_client.get("/companies/graph").json()
    assert graph["cities"] == [] and graph["unmapped_jobs"] == 1


def test_profile(raw_client, db_session):
    for index in range(3):
        add_job(db_session, "Elastic", f"Engineer {index}", skills=["Python"], description="We offer a generous pension and flexible working.")
    add_job(db_session, "Elastic", "Contractor", employment_type="contract", work_mode="remote")
    company = db_session.query(Company).one()
    profile = raw_client.get(f"/companies/{company.id}/profile").json()
    assert profile["open_jobs"] == 4
    assert profile["roles"] == [{"name": "Backend Engineering", "count": 4}]
    assert profile["top_skills"] == [{"name": "Python", "count": 3}]
    assert profile["work_mode_share"] == {"hybrid": 0.75, "remote": 0.25}
    assert profile["employment_mix"]["contract"] == 1
    assert len(profile["hiring_trend"]) == 12 and profile["hiring_trend"][-1]["new_jobs"] == 4
    assert {b["key"] for b in profile["benefits"]} == {"pension", "flexible_hours"}
    assert profile["reviews"] == {"count": 0, "thin": True, "overall": None, "ratings": None, "interview_count": None, "interview_rating": None, "relationships": None}
    assert profile["facts"] == {}
    assert raw_client.get("/companies/999999/profile").status_code == 404


def test_company_detail_still_resolves_after_fixed_paths(raw_client, db_session):
    add_job(db_session, "Elastic")
    company = db_session.query(Company).one()
    assert raw_client.get(f"/companies/{company.id}").json()["name"] == "Elastic"
