from __future__ import annotations

import pytest
from ats_helpers import load_fixture, patch_http

from app.models import CompanyBoard
from app.services.company_boards import BOARD_PROVIDERS, is_valid_board_id, load_seed_entries, seed_if_empty

URL = "/admin/company-boards"
NEW = {"provider": "greenhouse", "board_id": "acme", "company_name": "Acme", "region_hint": "uk"}


def test_anonymous_gets_401(raw_client) -> None:
    assert raw_client.get(URL).status_code == 401
    assert raw_client.post(URL, json=NEW).status_code == 401


@pytest.mark.parametrize("role", ["job_seeker", "recruiter"])
def test_non_admin_gets_403(raw_client, make_user, auth_headers, role) -> None:
    headers = auth_headers(make_user(role))
    assert raw_client.get(URL, headers=headers).status_code == 403
    assert raw_client.post(URL, json=NEW, headers=headers).status_code == 403
    assert raw_client.patch(f"{URL}/1", json={"enabled": False}, headers=headers).status_code == 403
    assert raw_client.delete(f"{URL}/1", headers=headers).status_code == 403
    assert raw_client.post(f"{URL}/1/verify", headers=headers).status_code == 403


def test_admin_crud(raw_client, make_user, auth_headers) -> None:
    headers = auth_headers(make_user("admin"))
    created = raw_client.post(URL, json=NEW, headers=headers)
    assert created.status_code == 201
    board_id = created.json()["id"]
    assert raw_client.post(URL, json=NEW, headers=headers).status_code == 409
    assert [item["board_id"] for item in raw_client.get(URL, headers=headers).json()] == ["acme"]
    patched = raw_client.patch(f"{URL}/{board_id}", json={"enabled": False, "notes": "paused"}, headers=headers)
    assert patched.status_code == 200 and patched.json()["enabled"] is False and patched.json()["notes"] == "paused"
    assert raw_client.delete(f"{URL}/{board_id}", headers=headers).status_code == 204
    assert raw_client.delete(f"{URL}/{board_id}", headers=headers).status_code == 404
    assert raw_client.patch(f"{URL}/{board_id}", json={"enabled": True}, headers=headers).status_code == 404
    assert raw_client.post(f"{URL}/{board_id}/verify", headers=headers).status_code == 404


@pytest.mark.parametrize("bad", ["", "has space", "../x", "a/b", "x" * 101, "semi;colon"])
def test_invalid_board_id_is_422(raw_client, make_user, auth_headers, bad) -> None:
    headers = auth_headers(make_user("admin"))
    assert raw_client.post(URL, json={**NEW, "board_id": bad}, headers=headers).status_code == 422


def test_invalid_provider_is_422(raw_client, make_user, auth_headers) -> None:
    headers = auth_headers(make_user("admin"))
    assert raw_client.post(URL, json={**NEW, "provider": "indeed"}, headers=headers).status_code == 422


def test_verify_updates_status(raw_client, make_user, auth_headers, monkeypatch) -> None:
    headers = auth_headers(make_user("admin"))
    board_id = raw_client.post(URL, json={"provider": "ashby", "board_id": "snyk", "company_name": "Snyk"}, headers=headers).json()["id"]
    patch_http(monkeypatch, lambda url, params: load_fixture("ashby_board.json"))
    result = raw_client.post(f"{URL}/{board_id}/verify", headers=headers).json()
    assert result["last_status"] == "public" and result["last_job_count"] == 3 and result["verified_at"]


def test_verify_failure_is_recorded_without_url(raw_client, make_user, auth_headers, monkeypatch) -> None:
    from ats_helpers import FakeResponse

    headers = auth_headers(make_user("admin"))
    board_id = raw_client.post(URL, json=NEW, headers=headers).json()["id"]
    patch_http(monkeypatch, lambda url, params: FakeResponse({}, status_code=404))
    result = raw_client.post(f"{URL}/{board_id}/verify", headers=headers).json()
    assert result["last_status"] == "IngestionHttpError" and result["last_job_count"] == 0 and result["verified_at"] is None


def test_seed_file_is_valid() -> None:
    entries = load_seed_entries()
    assert 30 <= len(entries) <= 60
    keys = [(entry["provider"], entry["board_id"]) for entry in entries]
    assert len(keys) == len(set(keys))
    for entry in entries:
        assert entry["provider"] in BOARD_PROVIDERS
        assert is_valid_board_id(entry["board_id"])
        assert entry["company_name"].strip()
        assert entry["region_hint"] in {"uk", "eu", "global"}
    for blocked in ("checkout", "revolut", "mistral", "cleo"):
        assert blocked not in {board for _, board in keys}


def test_seed_if_empty_only_seeds_once(db_session) -> None:
    assert seed_if_empty(db_session) == len(load_seed_entries())
    assert seed_if_empty(db_session) == 0
    assert db_session.query(CompanyBoard).count() == len(load_seed_entries())
