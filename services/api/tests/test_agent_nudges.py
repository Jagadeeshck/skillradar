from __future__ import annotations
from datetime import timedelta
from agent_helpers import NOW, application_count, live_job, prefs_row, seeker
from push_helpers import add_device, outbox
from app.models import InterviewPrep, JobApplication, Notification, NotificationSettings
from app.services import agent_nudges
def _application(db, user, job, status, days_ago):  # type: ignore[no-untyped-def]
    row = JobApplication(user_id=user.id, job_id=job.id, status=status, status_updated_at=NOW - timedelta(days=days_ago))
    db.add(row)
    db.commit()
    return row
def _notes(db, user, kind=None):  # type: ignore[no-untyped-def]
    query = db.query(Notification).filter(Notification.user_id == user.id)
    if kind:
        query = query.filter(Notification.kind == kind)
    return query.order_by(Notification.id).all()
def test_followup_after_the_configured_days_only(db_session, make_user):
    user = seeker(db_session, make_user, followup_days=7)
    old = _application(db_session, user, live_job(db_session, company="A"), "applied", 8)
    _application(db_session, user, live_job(db_session, title="Fresh", company="B"), "applied", 3)
    stats = agent_nudges.run_scheduled(db_session, NOW)
    notes = _notes(db_session, user, "followup")
    assert stats["created"] == 1 and len(notes) == 1
    assert notes[0].dedupe_key == f"followup:{old.id}" and notes[0].link == "/applications" and "Backend Engineer at A" in notes[0].title
def test_once_per_kind_per_day_then_next_application_next_day(db_session, make_user):
    user = seeker(db_session, make_user, followup_days=7)
    first = _application(db_session, user, live_job(db_session, company="A"), "applied", 20)
    second = _application(db_session, user, live_job(db_session, title="Other", company="B"), "applied", 10)
    agent_nudges.run_scheduled(db_session, NOW)
    agent_nudges.run_scheduled(db_session, NOW + timedelta(hours=2))
    assert [n.dedupe_key for n in _notes(db_session, user, "followup")] == [f"followup:{first.id}"]
    agent_nudges.run_scheduled(db_session, NOW + timedelta(days=1))
    agent_nudges.run_scheduled(db_session, NOW + timedelta(days=2))
    assert [n.dedupe_key for n in _notes(db_session, user, "followup")] == [f"followup:{first.id}", f"followup:{second.id}"]
def test_interview_prep_reminder_skips_prepared_applications(db_session, make_user):
    user = seeker(db_session, make_user)
    job = live_job(db_session, company="A")
    app_row = _application(db_session, user, job, "interviewing", 1)
    prepared_job = live_job(db_session, title="Prepared", company="B")
    prepared = _application(db_session, user, prepared_job, "interviewing", 2)
    db_session.add(InterviewPrep(user_id=user.id, job_id=prepared_job.id, application_id=prepared.id, title="prep", content={}))
    db_session.commit()
    agent_nudges.run_scheduled(db_session, NOW)
    notes = _notes(db_session, user, "interview_prep")
    assert [n.dedupe_key for n in notes] == [f"interview_prep:{app_row.id}"]
    assert notes[0].link == f"/interview?job_id={job.id}"
def test_near_miss_names_the_skill_and_counts_unlocked_jobs(db_session, make_user):
    user = seeker(db_session, make_user)
    for i in range(2):  # only Kubernetes is missing: unlocks 2
        live_job(db_session, title=f"Platform {i}", company=f"C{i}", skills=(("Python", True, True), ("Kubernetes", True, True)))
    live_job(db_session, title="Two gaps", company="D", skills=(("Python", True, True), ("Kubernetes", True, True), ("Terraform", True, True)))
    agent_nudges.run_scheduled(db_session, NOW)
    notes = _notes(db_session, user, "near_miss")
    assert len(notes) == 1 and notes[0].title == "Learn Kubernetes to unlock 2 more jobs"
    assert notes[0].link == "/study-plans?skill=Kubernetes" and notes[0].dedupe_key == "near_miss:Kubernetes:2026-W24"
    agent_nudges.run_scheduled(db_session, NOW + timedelta(days=1))  # same ISO week: no second one
    assert len(_notes(db_session, user, "near_miss")) == 1
def test_no_near_miss_when_nothing_would_unlock(db_session, make_user):
    user = seeker(db_session, make_user)
    live_job(db_session, skills=(("Python", True, True), ("Docker", False, True)))
    agent_nudges.run_scheduled(db_session, NOW)
    assert _notes(db_session, user, "near_miss") == []
def test_paused_or_disabled_agent_gets_no_nudges(db_session, make_user):
    user = seeker(db_session, make_user, followup_days=7)
    _application(db_session, user, live_job(db_session), "applied", 30)
    prefs_row(db_session, user).paused = True
    db_session.commit()
    assert agent_nudges.run_scheduled(db_session, NOW)["users"] == 0
    prefs_row(db_session, user).paused, prefs_row(db_session, user).enabled = False, False
    db_session.commit()
    assert agent_nudges.run_scheduled(db_session, NOW)["users"] == 0
    assert _notes(db_session, user) == []
def test_per_kind_switch_is_respected(db_session, make_user):
    user = seeker(db_session, make_user, followup_days=7)
    _application(db_session, user, live_job(db_session), "applied", 30)
    db_session.add(NotificationSettings(user_id=user.id, kinds={"followup": False}))
    db_session.commit()
    agent_nudges.run_scheduled(db_session, NOW)
    assert _notes(db_session, user, "followup") == []
def test_nudges_never_change_applications_and_queue_push(db_session, make_user):
    user = seeker(db_session, make_user, followup_days=7)
    row = _application(db_session, user, live_job(db_session), "applied", 30)
    add_device(db_session, user)
    before = (application_count(db_session, user), row.status, row.status_updated_at, row.notes)
    agent_nudges.run_scheduled(db_session, NOW)
    db_session.refresh(row)
    assert (application_count(db_session, user), row.status, row.status_updated_at, row.notes) == before
    assert len(outbox(db_session, user)) == 1
def test_one_users_failure_does_not_stop_the_others(db_session, make_user, monkeypatch):
    first = seeker(db_session, make_user, followup_days=7)
    second = seeker(db_session, make_user, followup_days=7)
    _application(db_session, first, live_job(db_session, company="A"), "applied", 30)
    _application(db_session, second, live_job(db_session, title="Other", company="B"), "applied", 30)
    real = agent_nudges._followup
    def flaky(db, user, prefs, now):
        if user.id == first.id:
            raise RuntimeError("boom")
        return real(db, user, prefs, now)
    monkeypatch.setattr(agent_nudges, "_followup", flaky)
    stats = agent_nudges.run_scheduled(db_session, NOW)
    assert stats["failed"] == 1 and len(_notes(db_session, second, "followup")) == 1
