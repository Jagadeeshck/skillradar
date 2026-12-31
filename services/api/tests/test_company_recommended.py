from __future__ import annotations

from company_helpers import REVIEW, add_job
from seeker_helpers import make_resume

from app.core.config import settings
from app.models import AgentPreferences, Company


def test_needs_resume(raw_client, make_user, auth_headers):
    body = raw_client.get("/companies/recommended", headers=auth_headers(make_user("job_seeker"))).json()
    assert body == {"items": [], "needs_resume": True}


def test_ranks_by_fit_with_reasons_and_benefits(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Kafka"))
    for index in range(2):
        add_job(db_session, "Strong Fit", f"Engineer {index}", skills=["Python", "Kafka"], description="Includes a company pension and private medical insurance.")
    add_job(db_session, "Weak Fit", "Engineer", skills=["Cobol", "Fortran"])
    add_job(db_session, "Demo Co", "Engineer", source="manual", skills=["Python", "Kafka"])
    body = raw_client.get("/companies/recommended", headers=auth_headers(user)).json()
    assert body["needs_resume"] is False
    assert [item["name"] for item in body["items"]] == ["Strong Fit", "Weak Fit"]
    best = body["items"][0]
    assert best["fit_score"] > body["items"][1]["fit_score"]
    assert all(item["fit_score"] == int(item["fit_score"]) and 0 <= item["fit_score"] <= 100 for item in body["items"])
    assert best["benefits_count"] == 2 and best["review_data"] == "none" and best["review_rating"] is None
    assert any("Python" in reason for reason in best["reasons"])
    assert any("pension" in reason for reason in best["reasons"])
    assert raw_client.get("/companies/recommended?limit=21", headers=auth_headers(user)).status_code == 422


def test_reviews_count_only_above_threshold_and_preferences_add_points(raw_client, make_user, auth_headers, db_session, monkeypatch):
    monkeypatch.setattr(settings, "review_min_count", 2)
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python",))
    add_job(db_session, "Reviewed Co", skills=["Python"], country_code="DE", work_mode="remote")
    add_job(db_session, "Plain Co", skills=["Python"], country_code="DE", work_mode="remote")
    db_session.add(AgentPreferences(user_id=user.id, countries=["GB"], work_modes=[]))
    db_session.commit()
    reviewed = db_session.query(Company).filter(Company.name == "Reviewed Co").one().id
    first = make_user("job_seeker")
    assert raw_client.post(f"/companies/{reviewed}/reviews", json=REVIEW, headers=auth_headers(first)).status_code == 201
    items = {i["name"]: i for i in raw_client.get("/companies/recommended", headers=auth_headers(user)).json()["items"]}
    assert items["Reviewed Co"]["review_data"] == "thin" and items["Reviewed Co"]["review_rating"] is None
    assert items["Reviewed Co"]["score"] == items["Plain Co"]["score"]
    second = make_user("job_seeker")
    raw_client.post(f"/companies/{reviewed}/reviews", json=REVIEW, headers=auth_headers(second))
    items = {i["name"]: i for i in raw_client.get("/companies/recommended", headers=auth_headers(user)).json()["items"]}
    assert items["Reviewed Co"]["review_data"] == "ok" and items["Reviewed Co"]["review_rating"] == 4.0
    assert items["Reviewed Co"]["score"] > items["Plain Co"]["score"]
    db_session.query(AgentPreferences).delete()
    db_session.add(AgentPreferences(user_id=user.id, countries=["DE"], work_modes=[]))
    db_session.commit()
    boosted = {i["name"]: i for i in raw_client.get("/companies/recommended", headers=auth_headers(user)).json()["items"]}
    assert boosted["Plain Co"]["score"] > items["Plain Co"]["score"]
    assert any("preferred" in reason for reason in boosted["Plain Co"]["reasons"])
def test_fit_percent_is_whole_number_between_0_and_100():
    from app.services.company_profiles import fit_percent
    assert [fit_percent(v) for v in (0, 0.5, 1)] == [0.0, 50.0, 100.0]
    assert fit_percent(0.913) == 91.0 and fit_percent(0.905) == 91.0
    assert fit_percent(1.4) == 100.0 and fit_percent(-0.3) == 0.0 and fit_percent(float("nan")) == 0.0
def test_headline_fit_is_on_a_100_scale_and_matches_the_sentence(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Kafka"))
    add_job(db_session, "Strong Fit", "Engineer", skills=["Python", "Kafka"])
    add_job(db_session, "Weak Fit", "Engineer", skills=["Cobol", "Fortran"])
    items = raw_client.get("/companies/recommended", headers=auth_headers(user)).json()["items"]
    assert items
    for item in items:
        assert 0 <= item["fit_score"] <= 100 and item["fit_score"] == int(item["fit_score"])
        assert f"about {int(item['fit_score'])}%" in item["reasons"][0]
