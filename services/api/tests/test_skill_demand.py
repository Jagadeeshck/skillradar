from __future__ import annotations

from seeker_helpers import make_job, make_resume


def _setup(db_session, make_user):
    user = make_user("job_seeker")
    make_job(db_session, "A", skills=[("Python", True, True), ("AWS", False, True), ("Docker", False, False)], source="greenhouse")
    make_job(db_session, "B", skills=[("Python", True, True), ("AWS", False, True)], source="lever")
    make_job(db_session, "C", skills=[("Python", False, False), ("Kafka", True, True)], source="greenhouse")
    return user


def test_demand_aggregation_and_gap_order(raw_client, make_user, auth_headers, db_session):
    user = _setup(db_session, make_user)
    make_resume(db_session, user, skills=["python"])
    body = raw_client.get("/skills/demand", headers=auth_headers(user)).json()
    assert body["matched_jobs_count"] == 3
    by_skill = {item["skill"]: item for item in body["skills"]}
    assert by_skill["Python"]["count"] == 3 and by_skill["Python"]["pct"] == 100.0
    assert by_skill["Python"]["user_has"] is True
    assert by_skill["AWS"]["count"] == 2 and by_skill["AWS"]["required_count"] == 2 and by_skill["AWS"]["core_count"] == 0
    assert by_skill["Kafka"]["core_count"] == 1
    scores = [item["gap_score"] for item in body["gap"]]
    assert scores == sorted(scores, reverse=True)
    assert "Python" not in {item["skill"] for item in body["gap"]}
    # AWS: 2 jobs * weight 2, Kafka: 1 job * weight 3, Docker: 1 * 1
    assert {i["skill"]: i["gap_score"] for i in body["gap"]} == {"AWS": 4.0, "Kafka": 3.0, "Docker": 1.0}
    assert [i["skill"] for i in body["gap"]] == ["AWS", "Kafka", "Docker"]


def test_user_has_is_case_insensitive_and_profile_id(raw_client, make_user, auth_headers, db_session):
    user = _setup(db_session, make_user)
    profile = make_resume(db_session, user, skills=["aws", "DOCKER"])
    body = raw_client.get("/skills/demand", headers=auth_headers(user)).json()
    assert body["resume_profile_id"] == profile.id
    has = {item["skill"]: item["user_has"] for item in body["skills"]}
    assert has["AWS"] and has["Docker"] and not has["Python"]


def test_demand_top_n_and_region_and_real_sources_only(raw_client, make_user, auth_headers, db_session):
    user = _setup(db_session, make_user)
    make_job(db_session, "Mock", skills=[("Rust", True, True)], source="mock_us")
    make_job(db_session, "Closed", skills=[("Rust", True, True)], source="greenhouse", status="closed")
    make_job(db_session, "UK", skills=[("Python", True, True), ("Go", True, True)], source="greenhouse", region="uk")
    make_resume(db_session, user, skills=["Python"])
    all_body = raw_client.get("/skills/demand", headers=auth_headers(user)).json()
    assert "Rust" not in {i["skill"] for i in all_body["skills"]}
    assert raw_client.get("/skills/demand?top_n=2", headers=auth_headers(user)).json()["matched_jobs_count"] == 2
    uk = raw_client.get("/skills/demand?region=uk", headers=auth_headers(user)).json()
    assert uk["matched_jobs_count"] == 1 and uk["region"] == "uk"


def test_demand_validation_and_errors(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    assert raw_client.get("/skills/demand", headers=auth_headers(user)).status_code == 404
    make_resume(db_session, user)
    assert raw_client.get("/skills/demand?top_n=101", headers=auth_headers(user)).status_code == 422
    assert raw_client.get("/skills/demand?region=mars", headers=auth_headers(user)).status_code == 422
    assert raw_client.get("/skills/demand", headers=auth_headers(user)).json()["matched_jobs_count"] == 0


def test_demand_isolation_and_role_gates(raw_client, make_user, auth_headers, db_session):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    _setup(db_session, make_user)
    make_resume(db_session, owner, skills=["Python"])
    assert raw_client.get("/skills/demand", headers=auth_headers(other)).status_code == 404
    assert raw_client.get("/skills/demand").status_code == 401
    assert raw_client.get("/skills/demand", headers=auth_headers(make_user("recruiter"))).status_code == 403
