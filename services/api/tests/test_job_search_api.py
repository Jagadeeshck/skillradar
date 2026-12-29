from __future__ import annotations

import pytest
from search_helpers import FakeES, make_indexer
from seeker_helpers import make_job, make_resume

from app.ai.embeddings import HashingFakeEmbeddings


@pytest.fixture
def es(monkeypatch):
    fake = FakeES()
    holder = {"embedder": None}
    monkeypatch.setattr("app.api.job_search.JobSearchIndexer", lambda: make_indexer(fake, holder["embedder"]))
    monkeypatch.setattr("app.api.job_search.get_search_embedder", lambda: holder["embedder"])
    fake.holder = holder
    return fake


def test_search_is_public_and_keyword_without_embedder(raw_client, db_session, es):
    job = make_job(db_session, title="Platform Engineer")
    es.bm25_ids = [job.id]
    body = raw_client.get("/jobs/search", params={"q": "remote platform roles in Berlin paying over 70k"}).json()
    assert body["mode"] == "keyword" and body["reason"] == "semantic_unavailable"
    assert body["semantic_text"] == "platform roles"
    assert body["parsed_filters"]["city"] == "Berlin" and body["parsed_filters"]["min_salary"] == 70000
    assert body["items"][0]["job"]["id"] == job.id and body["items"][0]["match_type"] == "keyword"


def test_search_is_hybrid_with_an_embedder(raw_client, db_session, es):
    a, b = make_job(db_session, title="A"), make_job(db_session, title="B")
    es.bm25_ids, es.knn_ids = [a.id], [a.id, b.id]
    es.holder["embedder"] = HashingFakeEmbeddings()
    body = raw_client.get("/jobs/search", params={"q": "something"}).json()
    assert body["mode"] == "hybrid"
    assert [i["match_type"] for i in body["items"]] == ["both", "semantic"]


def test_search_still_returns_results_when_elasticsearch_is_unreachable(raw_client, db_session, es):
    job = make_job(db_session, title="Platform Engineer")
    es.bm25_error = ConnectionError("down")
    body = raw_client.get("/jobs/search", params={"q": "platform"}).json()
    assert body["mode"] == "keyword" and body["reason"] == "search_unavailable"
    assert [i["job"]["id"] for i in body["items"]] == [job.id]


def test_search_validates_parameters(raw_client, es):
    assert raw_client.get("/jobs/search", params={"limit": 51}).status_code == 422
    assert raw_client.get("/jobs/search", params={"country": "ZZ"}).status_code == 422
    assert raw_client.get("/jobs/search", params={"work_mode": "moon"}).status_code == 422


def test_search_route_does_not_shadow_job_detail(raw_client, es):
    assert raw_client.get("/jobs/999999").status_code == 404


def test_fit_requires_authentication(raw_client):
    assert raw_client.get("/jobs/fit").status_code == 401


@pytest.mark.parametrize("role", ["recruiter", "admin"])
def test_fit_rejects_other_roles(raw_client, make_user, auth_headers, role):
    response = raw_client.get("/jobs/fit", headers=auth_headers(make_user(role)))
    assert response.status_code == 403 and response.json()["detail"] == "insufficient_role"


def test_fit_without_resume_is_not_an_error(raw_client, make_user, auth_headers, es):
    body = raw_client.get("/jobs/fit", headers=auth_headers(make_user("job_seeker"))).json()
    assert body["needs_resume"] is True and body["items"] == []


def test_fit_happy_path_and_limit(raw_client, make_user, auth_headers, db_session, es):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python",))
    make_job(db_session, title="Backend Engineer", skills=[("Python", True, True), ("Go", False, True)])
    headers = auth_headers(user)
    body = raw_client.get("/jobs/fit", headers=headers).json()
    assert body["needs_resume"] is False and body["mode"] == "keyword"
    assert body["items"][0]["job"]["title"] == "Backend Engineer" and body["items"][0]["missing"] == ["Go"]
    assert raw_client.get("/jobs/fit", params={"limit": 31}, headers=headers).status_code == 422
