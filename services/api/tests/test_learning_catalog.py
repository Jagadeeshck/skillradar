from __future__ import annotations

from collections import Counter

from app.models import LearningResource
from app.services.classifier import SKILL_CATALOG
from app.services.learning import load_seed_entries, seed_resources

PAYLOAD = {
    "skill_name": "Python",
    "title": "Python docs",
    "url": "https://docs.python.org/3/",
    "provider": "PSF",
    "type": "docs",
    "level": "beginner",
}


def test_seed_file_is_valid_offline():
    entries = load_seed_entries()
    pairs = [(e["skill_name"], e["url"]) for e in entries]
    assert len(pairs) == len(set(pairs))
    assert all(e["url"].startswith("https://") for e in entries)
    assert {e["skill_name"] for e in entries} <= set(SKILL_CATALOG)
    free = Counter(e["skill_name"] for e in entries if e["is_free"])
    paid = Counter(e["skill_name"] for e in entries if not e["is_free"])
    for skill in SKILL_CATALOG:
        assert free[skill] >= 2, skill
        assert paid[skill] <= 1, skill


def test_seed_is_idempotent(db_session):
    created, updated = seed_resources(db_session)
    assert created == len(load_seed_entries()) and updated == 0
    assert seed_resources(db_session) == (0, 0)
    assert db_session.query(LearningResource).count() == created


def test_admin_crud_happy_path(admin_client):
    created = admin_client.post("/admin/learning-resources", json=PAYLOAD)
    assert created.status_code == 201
    rid = created.json()["id"]
    assert created.json()["is_free"] is True and created.json()["language"] == "en"
    assert admin_client.post("/admin/learning-resources", json=PAYLOAD).status_code == 409
    assert [r["id"] for r in admin_client.get("/admin/learning-resources").json()] == [rid]
    patched = admin_client.patch(f"/admin/learning-resources/{rid}", json={"is_active": False, "est_hours": 7})
    assert patched.status_code == 200 and patched.json()["is_active"] is False and patched.json()["est_hours"] == 7
    assert admin_client.get("/learning-resources").json() == []
    assert admin_client.delete(f"/admin/learning-resources/{rid}").status_code == 204
    assert admin_client.patch(f"/admin/learning-resources/{rid}", json={"title": "x"}).status_code == 404
    assert admin_client.delete(f"/admin/learning-resources/{rid}").status_code == 404


def test_admin_seed_endpoint(admin_client):
    body = admin_client.post("/admin/learning-resources/seed").json()
    assert body["created"] == len(load_seed_entries()) and body["updated"] == 0
    assert admin_client.post("/admin/learning-resources/seed").json() == {"created": 0, "updated": 0}


def test_admin_routes_401_and_403(raw_client, make_user, auth_headers):
    seeker = make_user("job_seeker")
    for method, path, kwargs in (
        ("get", "/admin/learning-resources", {}),
        ("post", "/admin/learning-resources", {"json": PAYLOAD}),
        ("post", "/admin/learning-resources/seed", {}),
        ("patch", "/admin/learning-resources/1", {"json": {"title": "x"}}),
        ("delete", "/admin/learning-resources/1", {}),
    ):
        assert getattr(raw_client, method)(path, **kwargs).status_code == 401
        assert getattr(raw_client, method)(path, headers=auth_headers(seeker), **kwargs).status_code == 403


def test_admin_validation_422(admin_client):
    for bad in (
        {**PAYLOAD, "skill_name": "Cobol"},
        {**PAYLOAD, "url": "http://example.com/x"},
        {**PAYLOAD, "type": "podcast"},
        {**PAYLOAD, "level": "expert"},
        {**PAYLOAD, "est_hours": 0},
    ):
        assert admin_client.post("/admin/learning-resources", json=bad).status_code == 422
    created = admin_client.post("/admin/learning-resources", json=PAYLOAD).json()
    assert admin_client.patch(f"/admin/learning-resources/{created['id']}", json={"url": "ftp://x"}).status_code == 422


def test_read_route_requires_sign_in_and_filters(raw_client, make_user, auth_headers, db_session):
    assert raw_client.get("/learning-resources").status_code == 401
    seed_resources(db_session)
    user = make_user("recruiter")
    rows = raw_client.get("/learning-resources", params={"skill": "Python"}, headers=auth_headers(user)).json()
    assert rows and {r["skill_name"] for r in rows} == {"Python"}
    docs = raw_client.get("/learning-resources", params={"skill": "Python", "type": "docs", "level": "beginner", "is_free": "true", "language": "en"}, headers=auth_headers(user)).json()
    assert docs and all(r["type"] == "docs" for r in docs)
    assert raw_client.get("/learning-resources", params={"skill": "Python", "is_free": "false"}, headers=auth_headers(user)).json() == []
