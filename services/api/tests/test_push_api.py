from __future__ import annotations
import logging
import pytest
from push_helpers import NOW, TOKEN, add_device, notify, outbox, token
from app.models import PushDevice
ROUTES = [("POST", "/push/devices"), ("GET", "/push/devices"), ("DELETE", "/push/devices/1"), ("GET", "/notification-settings"), ("PUT", "/notification-settings")]
def _register(client, headers, tok=TOKEN, platform="ios"):
    return client.post("/push/devices", json={"expo_token": tok, "platform": platform}, headers=headers)
@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_routes_require_authentication_and_the_job_seeker_role(raw_client, make_user, auth_headers, method, path):
    assert raw_client.request(method, path).status_code == 401
    assert raw_client.request(method, path, headers=auth_headers(make_user("recruiter"))).status_code == 403
    assert raw_client.request(method, path, headers=auth_headers(make_user("admin"))).status_code == 403
def test_register_list_and_masked_response(raw_client, make_user, auth_headers):
    headers = auth_headers(make_user("job_seeker"))
    created = _register(raw_client, headers)
    assert created.status_code == 201
    body = created.json()
    assert body["platform"] == "ios" and body["token_suffix"] == "…stuv" and "expo_token" not in body
    listing = raw_client.get("/push/devices", headers=headers)
    assert listing.status_code == 200 and TOKEN not in listing.text and len(listing.json()) == 1
    assert _register(raw_client, headers, platform="android").status_code == 200  # same token: updated, not duplicated
    assert [d["platform"] for d in raw_client.get("/push/devices", headers=headers).json()] == ["android"]
@pytest.mark.parametrize("bad", ["", "nope", "ExponentPushToken[short]", "ExponentPushToken[with space here]", "x" * 300])
def test_token_validation_rejects_bad_tokens(raw_client, make_user, auth_headers, bad):
    assert _register(raw_client, auth_headers(make_user("job_seeker")), tok=bad).status_code == 422
def test_platform_validation(raw_client, make_user, auth_headers):
    assert _register(raw_client, auth_headers(make_user("job_seeker")), platform="windows").status_code == 422
def test_device_cap_is_ten_active_devices(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    headers = auth_headers(user)
    for n in range(10):
        assert _register(raw_client, headers, tok=token(n)).status_code == 201
    over = _register(raw_client, headers, tok=token(99))
    assert over.status_code == 409 and over.json()["detail"] == "device_limit_reached"
    first = db_session.query(PushDevice).filter(PushDevice.expo_token == token(0)).one()
    assert raw_client.delete(f"/push/devices/{first.id}", headers=headers).status_code == 204
    assert _register(raw_client, headers, tok=token(99)).status_code == 201
def test_token_registered_by_another_user_moves_and_old_messages_are_cut(raw_client, make_user, auth_headers, db_session):
    first, second = make_user("job_seeker"), make_user("job_seeker")
    device_id = _register(raw_client, auth_headers(first)).json()["id"]
    notify(db_session, first, title="for the first user")
    assert [r.status for r in outbox(db_session)] == ["pending"]
    moved = _register(raw_client, auth_headers(second))
    assert moved.status_code == 200 and moved.json()["id"] == device_id
    assert raw_client.get("/push/devices", headers=auth_headers(first)).json() == []
    assert len(raw_client.get("/push/devices", headers=auth_headers(second)).json()) == 1
    row = outbox(db_session)[0]
    assert row.status == "dead" and row.last_error_class == "DeviceReassigned"
def test_cross_user_device_is_404_and_never_listed(raw_client, make_user, auth_headers, db_session):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    device_id = _register(raw_client, auth_headers(owner)).json()["id"]
    assert raw_client.get("/push/devices", headers=auth_headers(other)).json() == []
    assert raw_client.delete(f"/push/devices/{device_id}", headers=auth_headers(other)).status_code == 404
    assert db_session.get(PushDevice, device_id) is not None
    assert raw_client.delete(f"/push/devices/{device_id}", headers=auth_headers(owner)).status_code == 204
    assert raw_client.delete(f"/push/devices/{device_id}", headers=auth_headers(owner)).status_code == 404
def test_token_is_not_logged(raw_client, make_user, auth_headers, caplog):
    caplog.set_level(logging.DEBUG)
    headers = auth_headers(make_user("job_seeker"))
    _register(raw_client, headers)
    raw_client.delete("/push/devices/1", headers=headers)
    assert caplog.records
    assert all(TOKEN not in record.getMessage() and TOKEN not in str(getattr(record, "ecs", "")) for record in caplog.records)
def test_settings_defaults_put_and_get(raw_client, make_user, auth_headers):
    headers = auth_headers(make_user("job_seeker"))
    defaults = raw_client.get("/notification-settings", headers=headers).json()
    assert defaults == {"push_enabled": True, "in_app_enabled": True, "quiet_start": None, "quiet_end": None, "timezone": "Europe/London", "kinds": {}}
    body = {"push_enabled": False, "in_app_enabled": True, "quiet_start": "22:00", "quiet_end": "07:30", "timezone": "Europe/Paris", "kinds": {"near_miss": False}}
    saved = raw_client.put("/notification-settings", json=body, headers=headers)
    assert saved.status_code == 200 and saved.json()["quiet_end"] == "07:30:00" and saved.json()["kinds"] == {"near_miss": False}
    assert raw_client.get("/notification-settings", headers=headers).json()["timezone"] == "Europe/Paris"
    assert raw_client.put("/notification-settings", json={}, headers=headers).json()["push_enabled"] is True  # PUT replaces
@pytest.mark.parametrize(
    "body",
    [{"quiet_start": "22:00"}, {"quiet_end": "07:00"}, {"timezone": "Mars/Base"}, {"kinds": {"made_up": False}}, {"quiet_start": "25:00", "quiet_end": "07:00"}],
)
def test_settings_validation(raw_client, make_user, auth_headers, body):
    assert raw_client.put("/notification-settings", json=body, headers=auth_headers(make_user("job_seeker"))).status_code == 422
def test_settings_are_per_user(raw_client, make_user, auth_headers):
    first, second = auth_headers(make_user("job_seeker")), auth_headers(make_user("job_seeker"))
    raw_client.put("/notification-settings", json={"push_enabled": False}, headers=first)
    assert raw_client.get("/notification-settings", headers=second).json()["push_enabled"] is True
def test_notifications_list_exposes_link(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    notify(db_session, user, link="/applications", dedupe_key="x:1")
    rows = raw_client.get("/notifications", headers=auth_headers(user)).json()
    assert rows[0]["link"] == "/applications" and "dedupe_key" not in rows[0]
