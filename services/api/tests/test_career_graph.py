from __future__ import annotations
import logging
import pytest
from career_helpers import ES_ENGINEER_TEXT, ES_TITLES, FRONTEND_TEXT, make_text_resume
from seeker_helpers import make_job
from app.models import AgentPreferences, CareerRolePreference
from app.services import job_role_index
from app.services.career_graph import GraphSelectionError, build_graph
from app.services.career_taxonomy import load_taxonomy
def graph(db, user, **selection):  # type: ignore[no-untyped-def]
    from app.models import ResumeProfile
    resume = db.query(ResumeProfile).filter(ResumeProfile.owner_user_id == user.id).order_by(ResumeProfile.id.desc()).first()
    prefs = db.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).first()
    states = {p.role_id: p.state for p in db.query(CareerRolePreference).filter(CareerRolePreference.user_id == user.id)}
    taxonomy = load_taxonomy()
    job_role_index.clear()
    return build_graph(db, resume, prefs, states, taxonomy, job_role_index.get_index(db, taxonomy), **selection)
def search_jobs(db, company, n, city="London", country="GB", **fields):  # type: ignore[no-untyped-def]
    return [make_job(db, title="Search Engineer", company=company, city=city, country_code=country, work_mode="hybrid", skills=[("Elasticsearch", True, True), ("Kibana", False, False)], **fields) for _ in range(n)]
def seeker(db, make_user):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_text_resume(db, user, ES_ENGINEER_TEXT, ES_TITLES, skills=("Elasticsearch", "Kibana"))
    return user
def test_root_has_profile_and_capped_roles(db_session, make_user):
    user = seeker(db_session, make_user)
    result = graph(db_session, user)
    kinds = [n["kind"] for n in result["nodes"]]
    assert kinds[0] == "profile" and kinds.count("role") <= 6 and result["level"] == "role"
    assert result["rows"] and all(r["kind"] == "role" for r in result["rows"])
    assert {e["source"] for e in result["edges"]} == {"profile"}
def test_stages_walk_role_location_company_job(db_session, make_user):
    user = seeker(db_session, make_user)
    search_jobs(db_session, "Acme", 4)
    search_jobs(db_session, "Beta", 1)
    loc = graph(db_session, user, role="search-engineer")
    assert loc["level"] == "location" and [c["level"] for c in loc["breadcrumb"]] == ["profile", "role"]
    london = next(r for r in loc["rows"] if r["label"] == "London")
    assert london["open_jobs"] == 5 and loc["open_jobs_basis"] == 5
    comp = graph(db_session, user, role="search-engineer", location=london["id"])
    assert comp["level"] == "company"
    acme = next(r for r in comp["rows"] if r["label"] == "Acme")
    beta = next(r for r in comp["rows"] if r["label"] == "Beta")
    assert acme["flags"] == [] and beta["flags"] == ["Few open roles"]
    assert 0 <= acme["fit"] <= 100 and isinstance(acme["fit"], int)
    jobs = graph(db_session, user, role="search-engineer", location=london["id"], company_id=int(acme["id"]))
    assert jobs["level"] == "job" and len([n for n in jobs["nodes"] if n["kind"] == "job"]) == 4
    assert [c["level"] for c in jobs["breadcrumb"]] == ["profile", "role", "location", "company"]
    assert all(n["href"].startswith("/jobs/") and 0 <= n["fit"] <= 100 for n in jobs["rows"])
    assert len(jobs["nodes"]) <= 35
def test_small_locations_merge_remote_and_preferred_country_first(db_session, make_user):
    user = seeker(db_session, make_user)
    db_session.add(AgentPreferences(user_id=user.id, countries=["DE"], work_modes=[]))
    db_session.commit()
    search_jobs(db_session, "Acme", 5, city="London", country="GB")
    search_jobs(db_session, "Acme", 3, city="Berlin", country="DE")
    search_jobs(db_session, "Beta", 1, city="Paris", country="FR")
    search_jobs(db_session, "Beta", 1, city="Rome", country="IT")
    for _ in range(3):
        make_job(db_session, title="Search Engineer", company="Remo", work_mode="remote", city=None, country_code="GB")
    rows = graph(db_session, user, role="search-engineer")["rows"]
    labels = [r["label"] for r in rows]
    assert labels[0] == "Berlin" and rows[0]["flags"]
    assert "Paris" not in labels and labels[-1] == "Other locations" and rows[-1]["open_jobs"] == 2
    assert "Remote" in labels
def test_no_padding_zero_job_family_has_alert_and_unknown_inputs_are_rejected(db_session, make_user):
    user = seeker(db_session, make_user)
    empty = graph(db_session, user, role="solutions-engineer")
    assert empty["nodes"][-1]["kind"] == "role" and empty["rows"] == []
    assert empty["empty"]["code"] == "no_open_roles" and empty["empty"]["alert"]["criteria"]["keyword"]
    for selection in ({"role": "nope"}, {"location": "remote"}, {"role": "search-engineer", "company_id": 1}):
        with pytest.raises(GraphSelectionError) as exc:
            graph(db_session, user, **selection)
        assert exc.value.status_code == 422
    search_jobs(db_session, "Acme", 3)
    with pytest.raises(GraphSelectionError) as exc:
        graph(db_session, user, role="search-engineer", location="city:atlantis")
    assert exc.value.status_code == 422
    with pytest.raises(GraphSelectionError) as exc:
        graph(db_session, user, role="search-engineer", location="city:london", company_id=999999)
    assert exc.value.status_code == 404
def test_hidden_excluded_pinned_shown_and_hidden_cannot_be_selected(db_session, make_user):
    user = seeker(db_session, make_user)
    db_session.add_all([CareerRolePreference(user_id=user.id, role_id="siem-engineer", state="hidden"), CareerRolePreference(user_id=user.id, role_id="frontend-engineer", state="pinned")])
    db_session.commit()
    result = graph(db_session, user)
    ids = [n["id"] for n in result["rows"]]
    assert "siem-engineer" not in ids and "frontend-engineer" in ids
    pick = next(n for n in result["rows"] if n["id"] == "frontend-engineer")
    assert pick["tier"] == "pick" and 0 <= pick["fit"] <= 100
    with pytest.raises(GraphSelectionError):
        graph(db_session, user, role="siem-engineer")
def test_no_resume_pinned_path_has_null_fits(db_session, make_user):
    user = make_user("job_seeker")
    search_jobs(db_session, "Acme", 3)
    root = graph(db_session, user)
    assert root["needs_resume"] is True and root["empty"]["code"] == "no_roles" and root["rows"]
    db_session.add(CareerRolePreference(user_id=user.id, role_id="search-engineer", state="pinned"))
    db_session.commit()
    root = graph(db_session, user)
    assert [n["id"] for n in root["nodes"] if n["kind"] == "role"] == ["search-engineer"] and root["empty"] is None
    comp = graph(db_session, user, role="search-engineer", location="city:london")
    assert comp["rows"] and all(r["fit"] is None for r in comp["rows"]) and "Add a resume" in comp["rows"][0]["why"]
    jobs = graph(db_session, user, role="search-engineer", location="city:london", company_id=int(comp["rows"][0]["id"]))
    assert all(r["fit"] is None for r in jobs["rows"])
def test_fits_are_integers_within_bounds_even_for_a_perfect_match(db_session, make_user):
    user = seeker(db_session, make_user)
    search_jobs(db_session, "Acme", 3)
    comp = graph(db_session, user, role="search-engineer", location="city:london")
    for row in comp["rows"] + graph(db_session, user)["rows"]:
        assert row["fit"] is None or (isinstance(row["fit"], int) and 0 <= row["fit"] <= 100)
def test_api_route_validation_and_privacy(raw_client, make_user, auth_headers, db_session, caplog):
    user = seeker(db_session, make_user)
    search_jobs(db_session, "Acme", 3)
    headers = auth_headers(user)
    with caplog.at_level(logging.INFO):
        body = raw_client.get("/career/graph", params={"role": "search-engineer", "location": "city:london"}, headers=headers).json()
    assert body["level"] == "company" and body["rows"][0]["label"] == "Acme"
    assert "Northwind" not in caplog.text and "Elasticsearch Engineer" not in caplog.text
    assert raw_client.get("/career/graph", params={"role": "nope"}, headers=headers).status_code == 422
    assert raw_client.get("/career/graph", params={"location": "remote"}, headers=headers).status_code == 422
    assert raw_client.get("/career/graph", params={"role": "search-engineer", "location": "city:london", "company_id": 999999}, headers=headers).status_code == 404
    assert raw_client.get("/career/graph", params={"company_id": 0}, headers=headers).status_code == 422
def test_frontend_resume_gets_no_search_claim_in_roles(db_session, make_user):
    user = make_user("job_seeker")
    make_text_resume(db_session, user, FRONTEND_TEXT, ["Frontend Developer"], skills=("React",))
    ids = [n["id"] for n in graph(db_session, user)["rows"]]
    assert "frontend-engineer" in ids and "siem-engineer" not in ids and "observability-engineer" not in ids
