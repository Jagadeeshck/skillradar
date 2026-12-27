from __future__ import annotations

import pytest
from agent_helpers import prefs_row

from app.models import AgentActivity, AgentPreferences

URL = "/agent/preferences"


def test_requires_authentication_and_the_job_seeker_role(raw_client, make_user, auth_headers):
    for method in ("GET", "PUT", "PATCH"):
        assert raw_client.request(method, URL, json={}).status_code == 401
        for role in ("recruiter", "admin"):
            assert raw_client.request(method, URL, json={}, headers=auth_headers(make_user(role))).status_code == 403


def test_get_returns_lazy_defaults_and_creates_the_row_once(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    body = raw_client.get(URL, headers=auth_headers(user)).json()
    assert body["enabled"] is False and body["paused"] is False
    assert body["shortlist_size"] == 5 and body["timezone"] == "Europe/London" and body["currency"] == "GBP"
    assert body["followup_days"] == 7 and body["use_ai"] is False and body["needs_sponsorship"] is False
    assert body["titles"] == [] and body["salary_floor"] is None and body["last_shortlist_on"] is None
    raw_client.get(URL, headers=auth_headers(user))
    assert db_session.query(AgentPreferences).filter(AgentPreferences.user_id == user.id).count() == 1


def test_put_replaces_everything(raw_client, make_user, auth_headers):
    headers = auth_headers(make_user("job_seeker"))
    body = {
        "enabled": True, "titles": ["Backend Engineer", "backend engineer"], "countries": ["gb", "de"], "work_modes": ["remote"],
        "salary_floor": 55000, "currency": "eur", "shortlist_size": 3, "timezone": "Europe/Berlin",
        "profile_answers": {"right_to_work": {"gb": "Yes"}, "notice_period": "1 month", "links": ["https://example.test/me"]},
    }
    response = raw_client.put(URL, json=body, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["titles"] == ["Backend Engineer"] and data["countries"] == ["GB", "DE"] and data["currency"] == "EUR"
    assert data["profile_answers"]["right_to_work"] == {"GB": "Yes"}
    replaced = raw_client.put(URL, json={"enabled": True}, headers=headers).json()
    assert replaced["titles"] == [] and replaced["salary_floor"] is None and replaced["shortlist_size"] == 5


def test_patch_changes_only_the_fields_sent(raw_client, make_user, auth_headers):
    headers = auth_headers(make_user("job_seeker"))
    raw_client.put(URL, json={"enabled": True, "titles": ["Data Engineer"], "salary_floor": 50000}, headers=headers)
    data = raw_client.patch(URL, json={"shortlist_size": 8, "salary_floor": None}, headers=headers).json()
    assert data["shortlist_size"] == 8 and data["salary_floor"] is None
    assert data["titles"] == ["Data Engineer"] and data["enabled"] is True


@pytest.mark.parametrize(
    "body",
    [
        {"countries": ["GBR"]},
        {"countries": ["1A"]},
        {"timezone": "Mars/Base"},
        {"timezone": "../etc/passwd"},
        {"currency": "pounds"},
        {"salary_floor": -1},
        {"salary_floor": 10_000_001},
        {"shortlist_size": 0},
        {"shortlist_size": 11},
        {"followup_days": 0},
        {"followup_days": 61},
        {"titles": ["x"] * 21},
        {"titles": ["y" * 101]},
        {"titles": [""]},
        {"work_modes": ["moon"]},
        {"unknown_field": 1},
        {"profile_answers": {"right_to_work": {"UK1": "Yes"}}},
        {"profile_answers": {"links": ["javascript:alert(1)"]}},
        {"profile_answers": {"password": "x"}},
    ],
)
def test_invalid_values_are_rejected(raw_client, make_user, auth_headers, body):
    headers = auth_headers(make_user("job_seeker"))
    assert raw_client.put(URL, json=body, headers=headers).status_code == 422
    assert raw_client.patch(URL, json=body, headers=headers).status_code == 422


def test_patch_rejects_null_for_required_settings(raw_client, make_user, auth_headers):
    assert raw_client.patch(URL, json={"enabled": None}, headers=auth_headers(make_user("job_seeker"))).status_code == 422


def test_preferences_are_per_user(raw_client, make_user, auth_headers):
    first, second = auth_headers(make_user("job_seeker")), auth_headers(make_user("job_seeker"))
    raw_client.put(URL, json={"enabled": True, "titles": ["Only Mine"]}, headers=first)
    assert raw_client.get(URL, headers=second).json()["titles"] == []


def test_pause_and_resume_round_trip_is_recorded(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    headers = auth_headers(user)
    assert raw_client.patch(URL, json={"enabled": True, "paused": True}, headers=headers).json()["paused"] is True
    assert prefs_row(db_session, user).paused is True
    assert raw_client.patch(URL, json={"paused": False}, headers=headers).json()["paused"] is False
    raw_client.patch(URL, json={"paused": False}, headers=headers)
    kinds = [a.kind for a in db_session.query(AgentActivity).filter(AgentActivity.user_id == user.id).order_by(AgentActivity.id)]
    assert kinds == ["agent_paused", "agent_resumed"]


def test_user_id_in_the_body_is_rejected(raw_client, make_user, auth_headers):
    response = raw_client.put(URL, json={"user_id": "someone-else"}, headers=auth_headers(make_user("job_seeker")))
    assert response.status_code == 422
