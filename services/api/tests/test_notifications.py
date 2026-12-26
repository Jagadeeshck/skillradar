from __future__ import annotations

from app.models import Notification
from seeker_helpers import make_job


def _note(db, user, job, title="New job match: X"):  # type: ignore[no-untyped-def]
    note = Notification(user_id=user.id, kind="job_alert_match", title=title, body="X at Acme", job_id=job.id)
    db.add(note)
    db.commit()
    return note


def test_list_unread_count_and_mark_read(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    job = make_job(db_session)
    first, second = _note(db_session, user, job), _note(db_session, user, job)
    headers = auth_headers(user)
    assert [n["id"] for n in raw_client.get("/notifications", headers=headers).json()] == [second.id, first.id]
    assert raw_client.get("/notifications/unread-count", headers=headers).json() == {"count": 2}
    read = raw_client.post(f"/notifications/{first.id}/read", headers=headers)
    assert read.status_code == 200 and read.json()["read_at"] is not None
    assert raw_client.get("/notifications/unread-count", headers=headers).json() == {"count": 1}
    assert [n["id"] for n in raw_client.get("/notifications?unread_only=true", headers=headers).json()] == [second.id]
    assert len(raw_client.get("/notifications?limit=1", headers=headers).json()) == 1


def test_read_all(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    job = make_job(db_session)
    _note(db_session, user, job)
    _note(db_session, user, job)
    headers = auth_headers(user)
    assert raw_client.post("/notifications/read-all", headers=headers).json() == {"updated": 2}
    assert raw_client.get("/notifications/unread-count", headers=headers).json() == {"count": 0}


def test_only_own_rows_and_cross_user_404(raw_client, make_user, auth_headers, db_session):
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    job = make_job(db_session)
    note = _note(db_session, owner, job)
    headers = auth_headers(other)
    assert raw_client.get("/notifications", headers=headers).json() == []
    assert raw_client.get("/notifications/unread-count", headers=headers).json() == {"count": 0}
    assert raw_client.post(f"/notifications/{note.id}/read", headers=headers).status_code == 404
    assert raw_client.post("/notifications/read-all", headers=headers).json() == {"updated": 0}
    assert raw_client.get("/notifications/unread-count", headers=auth_headers(owner)).json() == {"count": 1}


def test_roles(raw_client, make_user, auth_headers):
    recruiter = make_user("recruiter")
    assert raw_client.get("/notifications", headers=auth_headers(recruiter)).status_code == 403
    assert raw_client.post("/notifications/read-all", headers=auth_headers(recruiter)).status_code == 403
    assert raw_client.get("/notifications").status_code == 401
