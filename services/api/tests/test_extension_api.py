from __future__ import annotations
import hashlib
import logging
from datetime import UTC, datetime, timedelta
import pytest
from agent_helpers import live_job, seeker
from app.core import extension_auth
from app.models import ExtensionPairing, ExtensionToken
JWT_ROUTES = [("POST", "/agent/extension/pairing-codes"), ("GET", "/agent/extension/tokens"), ("DELETE", "/agent/extension/tokens/1")]
EXT_ROUTES = [
    ("GET", "/extension/me"),
    ("GET", "/extension/packs"),
    ("GET", "/extension/packs/1"),
    ("GET", "/extension/packs/1/cv?format=pdf"),
    ("POST", "/extension/packs/1/applied"),
    ("POST", "/extension/revoke"),
]
def _code(client, headers) -> str:
    response = client.post("/agent/extension/pairing-codes", headers=headers)
    assert response.status_code == 201
    return response.json()["code"]
def _pair(client, code, **extra):  # type: ignore[no-untyped-def]
    return client.post("/extension/pair", json={"code": code, **extra})
def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
@pytest.fixture
def world(raw_client, db_session, make_user, auth_headers):  # type: ignore[no-untyped-def]
    user = seeker(db_session, make_user)
    live_job(db_session, base=datetime.now(UTC))
    headers = auth_headers(user)
    assert raw_client.post("/agent/shortlist/run", headers=headers).json()["created"] == 1
    item_id = raw_client.get("/agent/queue", headers=headers).json()[0]["id"]
    token = _pair(raw_client, _code(raw_client, headers)).json()["token"]
    return {"client": raw_client, "db": db_session, "user": user, "headers": headers, "item_id": item_id, "token": token, "ext": _bearer(token), "make_user": make_user, "auth": auth_headers}
def _approve(w):  # type: ignore[no-untyped-def]
    assert w["client"].post(f"/agent/items/{w['item_id']}/approve", headers=w["headers"]).status_code == 200
@pytest.mark.parametrize(("method", "path"), JWT_ROUTES)
def test_jwt_routes_need_auth_and_the_job_seeker_role(raw_client, make_user, auth_headers, method, path):
    assert raw_client.request(method, path).status_code == 401
    assert raw_client.request(method, path, headers=auth_headers(make_user("recruiter"))).status_code == 403
    assert raw_client.request(method, path, headers=auth_headers(make_user("admin"))).status_code == 403
@pytest.mark.parametrize(("method", "path"), EXT_ROUTES)
def test_extension_routes_reject_missing_garbage_and_jwt_credentials(raw_client, make_user, auth_headers, method, path):
    assert raw_client.request(method, path).status_code == 401
    assert raw_client.request(method, path, headers=_bearer("skx_nonsense")).status_code == 401
    assert raw_client.request(method, path, headers=auth_headers(make_user("job_seeker"))).status_code == 401
def test_pairing_code_shape_ttl_and_hash_only_storage(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    body = raw_client.post("/agent/extension/pairing-codes", headers=auth_headers(user)).json()
    code = body["code"]
    assert len(code) == 10 and set(code) <= set("0123456789ABCDEFGHJKMNPQRSTVWXYZ") and body["expires_in"] == 120
    row = db_session.query(ExtensionPairing).one()
    assert row.code_hash == hashlib.sha256(code.encode()).hexdigest() and code not in (row.code_hash, str(row.expires_at))
    assert 100 < (row.expires_at - datetime.now(UTC)).total_seconds() <= 120


def test_at_most_five_live_codes(raw_client, make_user, auth_headers):
    headers = auth_headers(make_user("job_seeker"))
    for _ in range(5):
        _code(raw_client, headers)
    over = raw_client.post("/agent/extension/pairing-codes", headers=headers)
    assert over.status_code == 409 and over.json()["detail"] == "too_many_pairing_codes"


def test_pairing_returns_a_token_stored_only_as_a_hash(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    code = _code(raw_client, auth_headers(user))
    response = _pair(raw_client, code.lower(), name="Work laptop")
    assert response.status_code == 200
    token = response.json()["token"]
    assert token.startswith("skx_") and len(token) == 4 + 43
    row = db_session.query(ExtensionToken).one()
    assert row.token_hash == hashlib.sha256(token.encode()).hexdigest() and row.name == "Work laptop"
    assert 29 <= (row.expires_at - datetime.now(UTC)).days <= 30
    stored = {c.name: str(getattr(row, c.name)) for c in ExtensionToken.__table__.columns}
    stored.update({c.name: str(getattr(p, c.name)) for p in db_session.query(ExtensionPairing) for c in ExtensionPairing.__table__.columns})
    assert not any(token in v or code in v for v in stored.values())
    assert db_session.query(ExtensionPairing).one().used_at is not None


def test_code_is_single_use_and_unknown_codes_are_generic(raw_client, make_user, auth_headers):
    code = _code(raw_client, auth_headers(make_user("job_seeker")))
    assert _pair(raw_client, code).status_code == 200
    used = _pair(raw_client, code)
    bad = _pair(raw_client, "ZZZZZZZZZZ")
    short = _pair(raw_client, "abc")
    assert used.status_code == bad.status_code == short.status_code == 400
    assert used.json() == bad.json() == short.json() == {"detail": "invalid_pairing_code"}


def test_expired_code_is_rejected_with_a_frozen_clock(raw_client, make_user, auth_headers, monkeypatch):
    code = _code(raw_client, auth_headers(make_user("job_seeker")))
    monkeypatch.setattr(extension_auth, "utcnow", lambda: datetime.now(UTC) + timedelta(seconds=121))
    assert _pair(raw_client, code).status_code == 400
    monkeypatch.setattr(extension_auth, "utcnow", lambda: datetime.now(UTC) + timedelta(seconds=60))
    assert _pair(raw_client, code).status_code == 200


def test_wrong_codes_are_rate_limited_per_ip(raw_client, make_user, auth_headers):
    code = _code(raw_client, auth_headers(make_user("job_seeker")))
    for _ in range(5):
        assert _pair(raw_client, "ZZZZZZZZZZ").status_code == 400
    limited = _pair(raw_client, code)
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"


def test_tokens_are_listed_without_the_secret_and_can_be_revoked(world):
    c, headers = world["client"], world["headers"]
    listing = c.get("/agent/extension/tokens", headers=headers)
    assert listing.status_code == 200 and len(listing.json()) == 1
    assert world["token"] not in listing.text and "token_hash" not in listing.text
    assert c.get("/extension/me", headers=world["ext"]).status_code == 200
    assert c.delete(f"/agent/extension/tokens/{listing.json()[0]['id']}", headers=headers).status_code == 204
    assert c.get("/extension/me", headers=world["ext"]).status_code == 401
    assert c.get("/agent/extension/tokens", headers=headers).json() == []
    assert c.delete(f"/agent/extension/tokens/{listing.json()[0]['id']}", headers=headers).status_code == 404


def test_revoke_ends_the_token_on_every_extension_route(world):
    c = world["client"]
    assert c.get("/extension/me", headers=world["ext"]).status_code == 200
    done = c.post("/extension/revoke", headers=world["ext"])
    assert done.status_code == 204 and done.content == b""
    row = world["db"].query(ExtensionToken).one()
    assert row.revoked_at is not None
    for method, path in [("GET", "/extension/me"), ("GET", "/extension/packs"), ("GET", f"/extension/packs/{world['item_id']}"), ("POST", "/extension/revoke")]:
        assert c.request(method, path, headers=world["ext"]).status_code == 401
    assert c.get("/agent/extension/tokens", headers=world["headers"]).json() == []


def test_revoke_is_scoped_to_the_presented_token(world):
    c, db = world["client"], world["db"]
    second_code = _code(c, world["headers"])
    second = _pair(c, second_code).json()["token"]
    other = seeker(db, world["make_user"])
    other_token = _pair(c, _code(c, world["auth"](other))).json()["token"]
    assert c.post("/extension/revoke", headers=_bearer(second)).status_code == 204
    assert c.get("/extension/me", headers=_bearer(second)).status_code == 401
    assert c.get("/extension/me", headers=world["ext"]).status_code == 200  # same user, other token
    assert c.get("/extension/me", headers=_bearer(other_token)).status_code == 200  # other user
    assert db.query(ExtensionToken).filter(ExtensionToken.revoked_at.is_not(None)).count() == 1


def test_a_jwt_cannot_call_revoke_and_the_jwt_delete_still_works(world):
    c = world["client"]
    assert c.post("/extension/revoke", headers=world["headers"]).status_code == 401
    assert c.get("/extension/me", headers=world["ext"]).status_code == 200
    token_id = c.get("/agent/extension/tokens", headers=world["headers"]).json()[0]["id"]
    assert c.delete(f"/agent/extension/tokens/{token_id}", headers=world["headers"]).status_code == 204
    assert c.get("/extension/me", headers=world["ext"]).status_code == 401


def test_revoke_logs_no_token(world, caplog):
    with caplog.at_level(logging.INFO):
        world["client"].post("/extension/revoke", headers=world["ext"])
    assert world["token"] not in caplog.text
    assert any(getattr(r, "ecs", {}).get("event.action") == "extension.token_self_revoked" for r in caplog.records)


def test_expired_token_is_rejected(world, monkeypatch):
    monkeypatch.setattr(extension_auth, "utcnow", lambda: datetime.now(UTC) + timedelta(days=31))
    assert world["client"].get("/extension/me", headers=world["ext"]).status_code == 401


def test_token_is_rejected_on_jwt_routes_and_for_non_seekers(world):
    c = world["client"]
    for method, path in [("GET", "/agent/queue"), ("GET", "/agent/extension/tokens"), ("POST", "/agent/items/1/approve"), ("GET", "/applications")]:
        assert c.request(method, path, headers=world["ext"]).status_code == 401
    world["user"].role = "recruiter"
    world["db"].commit()
    assert c.get("/extension/me", headers=world["ext"]).status_code == 401


def test_last_used_is_updated_at_most_once_a_minute(world):
    c, db = world["client"], world["db"]
    c.get("/extension/me", headers=world["ext"])
    row = db.query(ExtensionToken).one()
    first = row.last_used_at
    assert first is not None
    c.get("/extension/me", headers=world["ext"])
    db.refresh(row)
    assert row.last_used_at == first
    row.last_used_at = first - timedelta(minutes=2)
    db.commit()
    c.get("/extension/me", headers=world["ext"])
    db.refresh(row)
    assert row.last_used_at > first - timedelta(minutes=1)


def test_pending_and_dismissed_items_are_404_for_the_extension(world):
    c, ext = world["client"], world["ext"]
    item = world["item_id"]
    assert c.get("/extension/packs", headers=ext).json() == []
    for path in (f"/extension/packs/{item}", f"/extension/packs/{item}/cv?format=pdf"):
        assert c.get(path, headers=ext).status_code == 404
    c.post(f"/agent/items/{item}/dismiss", json={"reason": "other"}, headers=world["headers"])
    assert c.get(f"/extension/packs/{item}", headers=ext).status_code == 404
    assert c.get("/extension/packs", headers=ext).json() == []


def test_approved_pack_payload(world):
    c, ext, item = world["client"], world["ext"], world["item_id"]
    _approve(world)
    listing = c.get("/extension/packs", headers=ext).json()
    assert [p["id"] for p in listing] == [item] and listing[0]["job"]["ats"] == "greenhouse" and listing[0]["has_cv"] is True
    pack = c.get(f"/extension/packs/{item}", headers=ext).json()
    assert pack["profile"]["first_name"] == "Alex" and pack["profile"]["last_name"] == "Example"
    assert pack["profile"]["email"] == "alex.example@example.test" and pack["profile"]["city"] == "Leeds" and pack["profile"]["country"] == "UK"
    assert pack["job"]["title"] == "Backend Engineer" and pack["job"]["company"] == "Acme"
    assert pack["cv"] == {"available": True, "filename": f"skillradar-cv-{item}.pdf", "formats": ["pdf", "docx"]}
    assert isinstance(pack["cover_letter"], str) and pack["cover_letter"]
    assert pack["answers"] and all(set(a) == {"key", "label", "answer", "suggested", "approved"} and a["answer"] for a in pack["answers"])
    why = next((a for a in pack["answers"] if a["key"] == "why_this_role"), None)
    assert why is None or (why["suggested"] is True and why["approved"] is False)  # a draft stays unapproved until the user approves it
    assert "token" not in str(pack).lower()


def test_cv_download_headers_and_formats(world):
    c, ext, item = world["client"], world["ext"], world["item_id"]
    _approve(world)
    pdf = c.get(f"/extension/packs/{item}/cv?format=pdf", headers=ext)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert pdf.headers["x-content-type-options"] == "nosniff" and pdf.headers["cache-control"] == "no-store"
    assert pdf.headers["content-disposition"] == f'attachment; filename="skillradar-cv-{item}.pdf"'
    docx = c.get(f"/extension/packs/{item}/cv?format=docx", headers=ext)
    assert docx.status_code == 200 and docx.content.startswith(b"PK")
    assert c.get(f"/extension/packs/{item}/cv?format=exe", headers=ext).status_code == 422


def test_applied_needs_an_approved_item_and_moves_the_tracker(world):
    c, ext, item = world["client"], world["ext"], world["item_id"]
    assert c.post(f"/extension/packs/{item}/applied", headers=ext).status_code == 409
    _approve(world)
    done = c.post(f"/extension/packs/{item}/applied", headers=ext)
    assert done.status_code == 200 and done.json() == {"id": item, "status": "applied"}
    assert c.get("/extension/packs", headers=ext).json() == []
    assert c.get(f"/agent/items/{item}", headers=world["headers"]).json()["status"] == "applied"
    assert c.post(f"/extension/packs/{item}/applied", headers=ext).status_code == 409
    assert c.get(f"/extension/packs/{item}", headers=ext).status_code == 404


def test_extension_token_cannot_approve_or_dismiss(world):
    c, ext, item = world["client"], world["ext"], world["item_id"]
    assert c.post(f"/agent/items/{item}/approve", headers=ext).status_code == 401
    assert c.post(f"/agent/items/{item}/dismiss", json={"reason": "other"}, headers=ext).status_code == 401
    assert c.get(f"/agent/items/{item}", headers=world["headers"]).json()["status"] == "pending"


def test_another_users_items_are_404(world):
    c = world["client"]
    _approve(world)
    other = world["make_user"]("job_seeker")
    other_ext = _bearer(_pair(c, _code(c, world["auth"](other))).json()["token"])
    item = world["item_id"]
    assert c.get("/extension/packs", headers=other_ext).json() == []
    for method, path in [("GET", f"/extension/packs/{item}"), ("GET", f"/extension/packs/{item}/cv?format=pdf"), ("POST", f"/extension/packs/{item}/applied")]:
        assert c.request(method, path, headers=other_ext).status_code == 404
    other_token_id = c.get("/agent/extension/tokens", headers=world["auth"](other)).json()[0]["id"]
    assert c.delete(f"/agent/extension/tokens/{other_token_id}", headers=world["headers"]).status_code == 404
    assert len(c.get("/agent/extension/tokens", headers=world["headers"]).json()) == 1


def test_no_pii_or_secrets_in_logs(world, caplog):
    c, item = world["client"], world["item_id"]
    _approve(world)
    caplog.set_level(logging.DEBUG)
    code = _code(c, world["headers"])
    token = _pair(c, code).json()["token"]
    c.get(f"/extension/packs/{item}", headers=_bearer(token))
    c.get(f"/extension/packs/{item}/cv?format=pdf", headers=_bearer(token))
    text = " ".join(r.getMessage() + str(getattr(r, "ecs", "")) for r in caplog.records)
    for secret in (token, code, "alex.example@example.test", "Alex Example", "07700 900123", world["user"].id):
        assert secret not in text
