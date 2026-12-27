from __future__ import annotations
import pytest
from seeker_helpers import make_job, make_resume
from app.models import LearningResource
URL = "/graph/skill-network"
def _nodes(body, kind):
    return {n["label"] if kind == "skill" else n["id"]: n for n in body["nodes"] if n["type"] == kind}
def _unlock_setup(db_session, make_user):
    """Python resume; every job scores 0.45 + 0.55 * skill share (role, seniority, location all 1.0)."""
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=["Python"])
    common = {"source": "greenhouse"}
    make_job(db_session, "A", skills=[("Python", True, True), ("Kafka", False, True)], **common)  # 3/5 -> 0.78, already above 0.70
    make_job(db_session, "B", skills=[("Python", False, False), ("Kafka", True, True), ("Go", False, False)], **common)  # 1/5 -> 0.56
    make_job(db_session, "C", skills=[("Python", False, False), ("Kafka", True, True)], **common)  # 1/4 -> 0.5875
    make_job(db_session, "D", skills=[("Python", False, False), ("Docker", True, True), ("Kafka", False, False)], **common)  # 1/5 -> 0.56
    return user
def test_statuses_and_jobs_unlocked_match_hand_computed_values(raw_client, make_user, auth_headers, db_session):
    user = _unlock_setup(db_session, make_user)
    body = raw_client.get(URL, headers=auth_headers(user)).json()
    skills = _nodes(body, "skill")
    assert {k: v["status"] for k, v in skills.items()} == {"Python": "strong", "Go": "partial", "Kafka": "missing", "Docker": "missing"}
    # Kafka lifts B (1/5 -> 4/5 = 0.89) and C (1/4 -> 1.0); D only reaches 2/5 = 0.67; A is already above 0.70.
    assert (skills["Kafka"]["jobs_requiring"], skills["Kafka"]["jobs_unlocked"]) == (4, 2)
    # Docker lifts D (1/5 -> 4/5).
    assert (skills["Docker"]["jobs_requiring"], skills["Docker"]["jobs_unlocked"]) == (1, 1)
    # Go (same Language category as Python) only reaches 2/5 = 0.67 on B.
    assert (skills["Go"]["jobs_requiring"], skills["Go"]["jobs_unlocked"]) == (1, 0)
    assert skills["Python"]["jobs_unlocked"] is None
    assert body["resume_profile_id"] and body["total_jobs"] == 4 and body["shown_jobs"] == 4 and body["clustered_jobs"] == 0
def test_nodes_and_edge_weights(raw_client, make_user, auth_headers, db_session):
    user = _unlock_setup(db_session, make_user)
    body = raw_client.get(URL, headers=auth_headers(user)).json()
    assert body["nodes"][0] == {**body["nodes"][0], "id": "user", "type": "user", "label": "You"}
    jobs = _nodes(body, "job")
    job_b = next(n for n in jobs.values() if n["title"] == "B")
    assert job_b["score"] == 0.56 and job_b["company"] == "Acme" and job_b["job_id"] and job_b["role_family"] == "Backend Engineering"
    edges = {(e["source"], e["target"]): e["weight"] for e in body["edges"]}
    # B: Python 1 + Kafka 3 + Go 1 = 5
    assert edges[("skill:python", job_b["id"])] == 0.2
    assert edges[("skill:kafka", job_b["id"])] == 0.6
    assert edges[("skill:go", job_b["id"])] == 0.2
    assert edges[("user", "skill:python")] == 1.0 and edges[("user", "skill:go")] == 0.5
    assert ("user", "skill:kafka") not in edges
    ids = {n["id"] for n in body["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in body["edges"])
def test_missing_skill_resources_are_free_first_and_skip_broken_links(raw_client, make_user, auth_headers, db_session):
    user = _unlock_setup(db_session, make_user)
    rows = [
        ("Paid course", "course", False, None),
        ("Docs", "docs", True, None),
        ("Broken video", "video", True, False),
        ("Tutorial", "tutorial", True, True),
        ("Book", "book", True, None),
    ]
    for title, rtype, free, ok in rows:
        db_session.add(
            LearningResource(skill_name="Kafka", title=title, url=f"https://example.test/{title.replace(' ', '-')}", provider="P", type=rtype, level="beginner", is_free=free, link_ok=ok)
        )
    db_session.add(LearningResource(skill_name="Docker", title="Hidden", url="https://example.test/hidden", provider="P", type="docs", level="beginner", is_active=False))
    db_session.commit()
    skills = _nodes(raw_client.get(URL, headers=auth_headers(user)).json(), "skill")
    assert [r["title"] for r in skills["Kafka"]["resources"]] == ["Docs", "Tutorial", "Book"]
    assert skills["Docker"]["resources"] == []
    assert skills["Python"]["resources"] is None
def test_cap_and_clusters_for_400_jobs(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=["Python"])
    for i in range(400):
        make_job(db_session, f"Job {i}", skills=[("Python", True, True)], source="greenhouse", role_family=f"Family {i % 11}" if i % 13 else None)
    body = raw_client.get(URL, headers=auth_headers(user)).json()
    jobs = [n for n in body["nodes"] if n["type"] == "job"]
    clusters = [n for n in body["nodes"] if n["type"] == "cluster"]
    assert len(jobs) == 120 and body["shown_jobs"] == 120 and body["total_jobs"] == 400 and body["clustered_jobs"] == 280
    assert 1 <= len(clusters) <= 8
    assert sum(c["count"] for c in clusters) == 280
    assert any(c["label"] == "Other" and c["role_family"] is None for c in clusters)
    assert len(jobs) + len(clusters) <= 120 + 8
    scores = [n["score"] for n in jobs]
    assert scores == sorted(scores, reverse=True)
    small = raw_client.get(f"{URL}?limit=300", headers=auth_headers(user)).json()
    assert small["shown_jobs"] == 300 and small["clustered_jobs"] == 100
def test_cluster_role_family_filter_drills_in(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=["Python"])
    for i in range(6):
        make_job(db_session, f"Data {i}", skills=[("Python", True, True)], source="greenhouse", role_family="Data Engineering")
    make_job(db_session, "Other", skills=[("Python", True, True)], source="greenhouse")
    body = raw_client.get(f"{URL}?role_family=Data%20Engineering&limit=2", headers=auth_headers(user)).json()
    assert body["total_jobs"] == 6 and body["shown_jobs"] == 2
    assert [n["label"] for n in body["nodes"] if n["type"] == "cluster"] == ["Data Engineering"]
def test_each_filter(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=["Python"])
    base = {"source": "greenhouse", "skills": [("Python", True, True)]}
    make_job(db_session, "GB remote perm", country_code="GB", work_mode="remote", employment_type="permanent", salary_min_annual=50000, salary_max_annual=70000, **base)
    make_job(db_session, "DE hybrid contract", country_code="DE", work_mode="hybrid", employment_type="contract", salary_min_annual=90000, salary_max_annual=None, **base)
    make_job(db_session, "FR onsite no salary", country_code="FR", work_mode="onsite", employment_type="permanent", role_family="Data Engineering", **base)
    make_job(db_session, "Weak", country_code="GB", work_mode="remote", skills=[("Python", False, False), ("Kafka", True, True), ("Go", True, True)], source="greenhouse", seniority="Junior", remote_policy="onsite")
    def titles(query):
        body = raw_client.get(f"{URL}?{query}", headers=auth_headers(user)).json()
        return sorted(n["title"] for n in body["nodes"] if n["type"] == "job")
    assert titles("") == ["DE hybrid contract", "FR onsite no salary", "GB remote perm", "Weak"]
    assert titles("country=gb") == ["GB remote perm", "Weak"]
    assert titles("work_mode=hybrid") == ["DE hybrid contract"]
    assert titles("employment_type=permanent") == ["FR onsite no salary", "GB remote perm"]
    assert titles("min_salary=60000") == ["DE hybrid contract", "GB remote perm"]  # max, else min
    assert titles("min_salary=80000") == ["DE hybrid contract"]
    assert titles("min_score=0.9") == ["DE hybrid contract", "GB remote perm"]
    assert titles("role_family=Data%20Engineering") == ["FR onsite no salary"]
    assert titles("country=GB&work_mode=remote&min_score=0.9") == ["GB remote perm"]
@pytest.mark.parametrize("query", ["country=ZZ", "country=GBR", "work_mode=moon", "employment_type=x", "min_salary=-1", "min_score=1.5", "limit=0", "limit=301"])
def test_invalid_filters_return_422(raw_client, make_user, auth_headers, db_session, query):
    user = make_user("job_seeker")
    make_resume(db_session, user)
    assert raw_client.get(f"{URL}?{query}", headers=auth_headers(user)).status_code == 422
def test_without_a_resume_returns_404(raw_client, make_user, auth_headers):
    assert raw_client.get(URL, headers=auth_headers(make_user("job_seeker"))).status_code == 404
def test_requires_authentication_and_the_job_seeker_role(raw_client, make_user, auth_headers):
    assert raw_client.get(URL).status_code == 401
    assert raw_client.get(URL, headers=auth_headers(make_user("recruiter"))).status_code == 403
    assert raw_client.get(URL, headers=auth_headers(make_user("admin"))).status_code == 403
def test_only_the_callers_latest_resume_is_used(raw_client, make_user, auth_headers, db_session):
    first, second = make_user("job_seeker"), make_user("job_seeker")
    make_job(db_session, "J", skills=[("Python", True, True), ("Kafka", True, True), ("Docker", True, True)], source="greenhouse")
    make_resume(db_session, first, skills=["Python"])
    old = make_resume(db_session, second, skills=["Kafka"])
    latest = make_resume(db_session, second, skills=["Docker"])
    mine = raw_client.get(URL, headers=auth_headers(first)).json()
    theirs = raw_client.get(URL, headers=auth_headers(second)).json()
    assert {n["label"] for n in mine["nodes"] if n["status"] == "strong"} == {"Python"}
    assert {n["label"] for n in theirs["nodes"] if n["status"] == "strong"} == {"Docker"}
    assert theirs["resume_profile_id"] == latest.id != old.id
    assert mine["resume_profile_id"] not in (old.id, latest.id)
def test_non_live_and_closed_jobs_are_not_in_the_graph(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=["Python"])
    make_job(db_session, "Mock", skills=[("Python", True, True)], source="mock_us")
    make_job(db_session, "Closed", skills=[("Python", True, True)], source="greenhouse", status="closed")
    body = raw_client.get(URL, headers=auth_headers(user)).json()
    assert body["total_jobs"] == 0 and [n["type"] for n in body["nodes"]] == ["user", "skill"]


def test_graph_does_not_contain_another_users_skills(raw_client, make_user, auth_headers, db_session):
    user_a = make_user("job_seeker")
    user_b = make_user("job_seeker")
    make_resume(db_session, user_a, skills=["Python", "Haskell"])  # Haskell is on no job, so only A's resume can put it in a graph
    make_resume(db_session, user_b, skills=["Python"])
    make_job(db_session, "Backend", skills=[("Python", True, True)])
    labels_a = {n["label"] for n in raw_client.get(URL, headers=auth_headers(user_a)).json()["nodes"] if n["type"] == "skill"}
    assert "Haskell" in labels_a
    body_b = raw_client.get(URL, headers=auth_headers(user_b)).json()
    labels_b = {n["label"] for n in body_b["nodes"] if n["type"] == "skill"}
    assert "Haskell" not in labels_b and "haskell" not in {label.lower() for label in labels_b}
    assert "skill:haskell" not in {n["id"] for n in body_b["nodes"]} | {e["source"] for e in body_b["edges"]}
