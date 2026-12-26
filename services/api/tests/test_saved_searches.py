from __future__ import annotations

from app.api.people_search import MAX_SAVED_SEARCHES_PER_USER
from app.models import SavedSearch

BODY = {
    "name": "Elastic engineers",
    "request": {
        "query": "elasticsearch",
        "skills": {"include": ["Elasticsearch"], "operator": "and"},
        "total_years_experience": {"minimum": 3, "maximum": 10},
    },
}


def _recruiter(make_user, auth_headers):
    user = make_user("recruiter")
    return user, auth_headers(user)


def test_crud_happy_path(raw_client, make_user, auth_headers):
    _, headers = _recruiter(make_user, auth_headers)
    created = raw_client.post("/people-search/saved", json=BODY, headers=headers)
    assert created.status_code == 201
    saved = created.json()
    assert saved["name"] == "Elastic engineers"
    assert saved["request"]["skills"]["include"] == ["Elasticsearch"]
    assert saved["request"]["total_years_experience"]["maximum"] == 10

    assert [row["id"] for row in raw_client.get("/people-search/saved", headers=headers).json()] == [saved["id"]]
    assert raw_client.get(f"/people-search/saved/{saved['id']}", headers=headers).json()["name"] == "Elastic engineers"

    update = {"name": "Renamed", "request": {"query": "kubernetes"}}
    updated = raw_client.put(f"/people-search/saved/{saved['id']}", json=update, headers=headers)
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed" and updated.json()["request"]["query"] == "kubernetes"
    # Re-saving under the same name is not a duplicate.
    assert raw_client.put(f"/people-search/saved/{saved['id']}", json=update, headers=headers).status_code == 200

    assert raw_client.delete(f"/people-search/saved/{saved['id']}", headers=headers).status_code == 204
    assert raw_client.get(f"/people-search/saved/{saved['id']}", headers=headers).status_code == 404
    assert raw_client.get("/people-search/saved", headers=headers).json() == []


def test_other_recruiters_search_is_404(raw_client, make_user, auth_headers):
    _, headers_a = _recruiter(make_user, auth_headers)
    _, headers_b = _recruiter(make_user, auth_headers)
    saved_id = raw_client.post("/people-search/saved", json=BODY, headers=headers_a).json()["id"]
    url = f"/people-search/saved/{saved_id}"
    assert raw_client.get(url, headers=headers_b).status_code == 404
    assert raw_client.put(url, json=BODY, headers=headers_b).status_code == 404
    assert raw_client.delete(url, headers=headers_b).status_code == 404
    assert raw_client.get("/people-search/saved", headers=headers_b).json() == []
    # Same name is allowed for another recruiter.
    assert raw_client.post("/people-search/saved", json=BODY, headers=headers_b).status_code == 201
    assert raw_client.get(url, headers=headers_a).status_code == 200


def test_other_roles_and_anonymous_rejected(raw_client, make_user, auth_headers):
    assert raw_client.get("/people-search/saved").status_code == 401
    assert raw_client.post("/people-search/saved", json=BODY).status_code == 401
    for role in ("job_seeker", "admin"):
        headers = auth_headers(make_user(role))
        assert raw_client.get("/people-search/saved", headers=headers).status_code == 403
        assert raw_client.post("/people-search/saved", json=BODY, headers=headers).status_code == 403
        assert raw_client.get("/people-search/saved/1", headers=headers).status_code == 403
        assert raw_client.put("/people-search/saved/1", json=BODY, headers=headers).status_code == 403
        assert raw_client.delete("/people-search/saved/1", headers=headers).status_code == 403


def test_invalid_body_is_422(raw_client, make_user, auth_headers):
    _, headers = _recruiter(make_user, auth_headers)
    bad_range = {"name": "x", "request": {"total_years_experience": {"minimum": 9, "maximum": 1}}}
    assert raw_client.post("/people-search/saved", json=bad_range, headers=headers).status_code == 422
    assert raw_client.post("/people-search/saved", json={"name": "  ", "request": {}}, headers=headers).status_code == 422
    assert raw_client.post("/people-search/saved", json={"name": "n" * 121, "request": {}}, headers=headers).status_code == 422
    assert raw_client.post("/people-search/saved", json={"request": {}}, headers=headers).status_code == 422


def test_duplicate_name_is_409(raw_client, make_user, auth_headers):
    _, headers = _recruiter(make_user, auth_headers)
    assert raw_client.post("/people-search/saved", json=BODY, headers=headers).status_code == 201
    duplicate = raw_client.post("/people-search/saved", json=BODY, headers=headers)
    assert duplicate.status_code == 409 and duplicate.json()["detail"] == "saved_search_name_taken"
    other_id = raw_client.post("/people-search/saved", json={**BODY, "name": "Other"}, headers=headers).json()["id"]
    assert raw_client.put(f"/people-search/saved/{other_id}", json=BODY, headers=headers).status_code == 409


def test_cap_is_409(raw_client, make_user, auth_headers):
    _, headers = _recruiter(make_user, auth_headers)
    for index in range(MAX_SAVED_SEARCHES_PER_USER):
        response = raw_client.post("/people-search/saved", json={**BODY, "name": f"s{index}"}, headers=headers)
        assert response.status_code == 201
    over = raw_client.post("/people-search/saved", json={**BODY, "name": "one-more"}, headers=headers)
    assert over.status_code == 409 and over.json()["detail"] == "saved_search_limit_reached"


def test_stored_json_drops_cursor_and_vector(raw_client, make_user, auth_headers, db_session):
    _, headers = _recruiter(make_user, auth_headers)
    request = {
        "query": "python",
        "search_after": [1.5, "2026-01-01T00:00:00Z", "candidate-1"],
        "semantic_query_vector": [0.1] * 1024,
    }
    response = raw_client.post("/people-search/saved", json={"name": "cursor", "request": request}, headers=headers)
    assert response.status_code == 201
    assert response.json()["request"]["search_after"] is None
    stored = db_session.query(SavedSearch).one().request
    assert "search_after" not in stored and "semantic_query_vector" not in stored
    assert stored["query"] == "python"
