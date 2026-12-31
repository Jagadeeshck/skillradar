from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from agent_helpers import NOW, application_count, live_job, prefs_row, seeker
from seeker_helpers import make_job

from app.models import AgentActivity, AgentShortlistItem, JobApplication, Notification
from app.services import agent_shortlist as svc
from app.services.agent_shortlist import Candidate


def prefs(**overrides):  # type: ignore[no-untyped-def]
    values = dict(
        enabled=True, paused=False, titles=[], role_families=[], countries=[], cities=[], work_modes=[], employment_types=[], seniority=[],
        include_companies=[], avoid_companies=[], salary_floor=None, currency="GBP", needs_sponsorship=False, shortlist_size=5,
        timezone="Europe/London", last_shortlist_on=None,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def job(**overrides):  # type: ignore[no-untyped-def]
    values = dict(
        title="Backend Engineer", role_family="Backend Engineering", country_code="GB", city="London", work_mode="remote", employment_type="permanent",
        seniority="Senior", salary_min_annual=None, salary_max_annual=None, currency=None, description="Build services.",
        posted_date=None, first_seen_at=NOW, created_at=NOW,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


# ------------------------------------------------------------ pure helpers
def test_score_formula_is_the_documented_weighted_sum():
    assert svc.compute_score(1, 1, 1, 1, 1) == 100.0
    assert svc.compute_score(0.8, 0.5, 1.0, 1.0, 0.0) == 76.0
    assert svc.compute_score(0.0, 0.0, 0.0, 0.0, 0.0) == 0.0


def test_freshness_decays_over_21_days():
    assert svc.freshness(0) == 1.0
    assert svc.freshness(21) == 0.0
    assert svc.freshness(40) == 0.0
    assert svc.freshness(10.5) == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("midpoint", "expected"),
    [(90000, 1.0), (80000, 1.0), (70000, 0.75), (60000, 0.4), (45000, 0.1)],
)
def test_salary_fit_thresholds(midpoint, expected):
    stats = {"status": "ok", "p25": 50000, "median": 65000, "p75": 80000}
    assert svc.salary_fit(job(salary_min_annual=midpoint, salary_max_annual=midpoint, currency="GBP"), stats) == expected


def test_salary_fit_is_neutral_when_unknown_or_insufficient():
    assert svc.salary_fit(job(), {"status": "ok", "p25": 1, "median": 2, "p75": 3}) == 0.5
    assert svc.salary_fit(job(salary_max_annual=70000, currency="GBP"), {"status": "insufficient_data", "p25": None, "median": None, "p75": None}) == 0.5
    assert svc.salary_fit(job(salary_max_annual=70000, currency="GBP"), None) == 0.5


def test_salary_label_marks_undisclosed():
    assert svc.salary_label(job()) == "salary not disclosed"
    assert svc.salary_label(job(salary_min_annual=50000, salary_max_annual=60000, currency="GBP")) == "GBP 50,000 to 60,000 a year"


@pytest.mark.parametrize(
    "text",
    ["We cannot offer sponsorship.", "No visa sponsorship available.", "Candidates must have the right to work in the UK.", "Unable to sponsor visas", "sponsorship is not available", "You must already have the right to work here"],
)
def test_sponsorship_blocking_phrases(text):
    assert svc.sponsorship_blocked(text)


@pytest.mark.parametrize("text", ["Visa sponsorship available.", "We welcome all applicants.", "", None])
def test_sponsorship_phrases_that_do_not_block(text):
    assert not svc.sponsorship_blocked(text)


def test_hard_filters():
    assert svc.drop_reason(job(), prefs(), "Acme") is None
    assert svc.drop_reason(job(), prefs(avoid_companies=["ACME"]), "Acme") == "avoid_company"
    assert svc.drop_reason(job(country_code="DE"), prefs(countries=["GB"]), "Acme") == "country"
    assert svc.drop_reason(job(country_code=None), prefs(countries=["GB"]), "Acme") is None
    assert svc.drop_reason(job(work_mode="onsite", city="Leeds"), prefs(cities=["London"]), "Acme") == "city"
    assert svc.drop_reason(job(work_mode="remote", city="Leeds"), prefs(cities=["London"]), "Acme") is None
    assert svc.drop_reason(job(work_mode="onsite"), prefs(work_modes=["remote"]), "Acme") == "work_mode"
    assert svc.drop_reason(job(work_mode=None), prefs(work_modes=["remote"]), "Acme") is None
    assert svc.drop_reason(job(employment_type="contract"), prefs(employment_types=["permanent"]), "Acme") == "employment_type"
    assert svc.drop_reason(job(title="Data Analyst", role_family="Data"), prefs(titles=["backend"]), "Acme") == "role"
    assert svc.drop_reason(job(title="Backend Engineer"), prefs(titles=["backend"]), "Acme") is None
    assert svc.drop_reason(job(role_family="Data", title="Analyst"), prefs(role_families=["data"]), "Acme") is None


def test_seniority_must_be_within_one_rank():
    assert svc.drop_reason(job(seniority="Senior"), prefs(seniority=["Lead"]), "A") is None
    assert svc.drop_reason(job(seniority="Junior"), prefs(seniority=["Senior"]), "A") == "seniority"
    assert svc.drop_reason(job(seniority=None), prefs(seniority=["Senior"]), "A") is None


def test_salary_floor_only_excludes_disclosed_lower_salary_in_the_same_currency():
    p = prefs(salary_floor=60000)
    assert svc.drop_reason(job(salary_max_annual=50000, currency="GBP"), p, "A") == "salary_floor"
    assert svc.drop_reason(job(salary_max_annual=65000, currency="GBP"), p, "A") is None
    assert svc.drop_reason(job(salary_max_annual=50000, currency="EUR"), p, "A") is None
    assert svc.drop_reason(job(), p, "A") is None


def test_visa_filter_needs_the_sponsorship_preference():
    blocked = job(description="We cannot offer sponsorship.")
    assert svc.drop_reason(blocked, prefs(needs_sponsorship=True), "A") == "visa"
    assert svc.drop_reason(blocked, prefs(needs_sponsorship=False), "A") is None
    assert svc.drop_reason(job(), prefs(needs_sponsorship=True), "A") is None
    assert svc.visa_label(prefs(needs_sponsorship=True)) == "visa unknown"


def test_work_fit_is_exact_or_partial():
    assert svc.work_fit(job(), prefs()) == 1.0
    assert svc.work_fit(job(work_mode="remote"), prefs(work_modes=["remote"], countries=["GB"])) == 1.0
    assert svc.work_fit(job(work_mode="hybrid"), prefs(work_modes=["remote"])) == 0.6
    assert svc.work_fit(job(country_code=None), prefs(countries=["GB"])) == 0.6


def cand(job_id, score, company="a", family="Backend", days=0):  # type: ignore[no-untyped-def]
    return Candidate(job_id, score, date(2026, 6, 10) - timedelta(days=days), company, family)


def test_pick_orders_by_score_then_newest_then_job_id():
    chosen = svc.pick_diverse([cand(3, 50, "c", days=2), cand(2, 50, "b", days=1), cand(1, 50, "a", days=1), cand(4, 80, "d")], 4)
    assert [c.job_id for c in chosen] == [4, 1, 2, 3]


def test_pick_caps_two_per_company():
    chosen = svc.pick_diverse([cand(i, 90 - i, "acme") for i in range(1, 5)] + [cand(9, 10, "other")], 5)
    assert [c.job_id for c in chosen] == [1, 2, 9]


def test_pick_caps_role_family_only_with_two_or_more_target_families():
    many = [cand(i, 90 - i, f"c{i}", "Backend") for i in range(1, 6)] + [cand(10, 5, "z", "Data")]
    assert [c.job_id for c in svc.pick_diverse(many, 5, target_families=1)] == [1, 2, 3, 4, 5]
    capped = svc.pick_diverse(many, 5, target_families=2)  # ceil(0.6 * 5) = 3 per family
    assert [c.job_id for c in capped] == [1, 2, 3, 10]


def test_pick_does_not_pad():
    assert len(svc.pick_diverse([cand(1, 50)], 5)) == 1
    assert svc.pick_diverse([], 5) == []


def test_is_due_follows_the_local_clock():
    p = prefs()
    assert not svc.is_due(p, datetime(2026, 6, 10, 5, 59, tzinfo=UTC))  # 06:59 BST
    assert svc.is_due(p, datetime(2026, 6, 10, 6, 0, tzinfo=UTC))  # 07:00 BST
    assert svc.is_due(prefs(timezone="America/New_York"), datetime(2026, 6, 10, 11, 0, tzinfo=UTC))
    assert not svc.is_due(prefs(timezone="America/New_York"), datetime(2026, 6, 10, 10, 0, tzinfo=UTC))
    assert not svc.is_due(prefs(last_shortlist_on=date(2026, 6, 10)), NOW)
    assert svc.is_due(prefs(last_shortlist_on=date(2026, 6, 9)), NOW)
    assert not svc.is_due(prefs(paused=True), NOW)
    assert not svc.is_due(prefs(enabled=False), NOW)


# ------------------------------------------------------------ database runs
def run(db, user, now=NOW):  # type: ignore[no-untyped-def]
    return svc.run_for_user(db, user, now)


def items(db, user):  # type: ignore[no-untyped-def]
    return db.query(AgentShortlistItem).filter(AgentShortlistItem.user_id == user.id).order_by(AgentShortlistItem.rank).all()


def test_run_shortlists_best_jobs_first_without_creating_applications(db_session, make_user):
    user = seeker(db_session, make_user)
    best = live_job(db_session, title="Best Backend", company="Alpha")
    weaker = live_job(db_session, title="Weaker Backend", company="Beta", skills=(("Python", True, True), ("Rust", True, True), ("Go", True, True)))
    result = run(db_session, user)
    rows = items(db_session, user)
    assert result.created == 2 and result.run_date == date(2026, 6, 10)
    assert [r.job_id for r in rows] == [best.id, weaker.id]
    assert rows[0].score > rows[1].score
    assert [r.rank for r in rows] == [1, 2]
    assert rows[0].status == "pending" and rows[0].pack is not None
    assert set(rows[0].explanation) >= {"score", "components", "matched_skills", "missing_skills", "salary", "work_mode", "visa", "why"}
    assert rows[0].explanation["salary"] == "salary not disclosed"
    assert application_count(db_session, user) == 0


def test_run_is_capped_by_shortlist_size_and_two_per_company(db_session, make_user):
    user = seeker(db_session, make_user, shortlist_size=3)
    for i in range(4):
        live_job(db_session, title=f"Backend {i}", company="Acme")
    live_job(db_session, title="Other", company="Other Co")
    live_job(db_session, title="Third", company="Third Co")
    result = run(db_session, user)
    companies = [r.job.company.name for r in items(db_session, user)]
    assert result.created == 3
    assert companies.count("Acme") <= 2


def test_second_run_on_the_same_local_day_is_idempotent_for_the_scheduled_task(db_session, make_user):
    user = seeker(db_session, make_user)
    live_job(db_session, company="Alpha")
    first = svc.run_scheduled(db_session, NOW)
    second = svc.run_scheduled(db_session, NOW + timedelta(hours=3))
    assert first == {"users": 1, "created": 1, "failed": 0}
    assert second == {"users": 0, "created": 0, "failed": 0}
    assert prefs_row(db_session, user).last_shortlist_on == date(2026, 6, 10)
    assert len(items(db_session, user)) == 1
    next_day = svc.run_scheduled(db_session, NOW + timedelta(days=1))
    assert next_day["users"] == 1


def test_scheduled_run_waits_for_seven_local_time(db_session, make_user):
    seeker(db_session, make_user)
    live_job(db_session)
    assert svc.run_scheduled(db_session, datetime(2026, 6, 10, 5, 0, tzinfo=UTC))["users"] == 0
    assert svc.run_scheduled(db_session, datetime(2026, 6, 10, 6, 30, tzinfo=UTC))["created"] == 1


def test_paused_and_disabled_users_are_skipped(db_session, make_user):
    paused = seeker(db_session, make_user, paused=True)
    disabled = seeker(db_session, make_user, enabled=False)
    live_job(db_session)
    assert svc.run_scheduled(db_session, NOW) == {"users": 0, "created": 0, "failed": 0}
    assert items(db_session, paused) == [] and items(db_session, disabled) == []


def test_one_failing_user_does_not_stop_the_others(db_session, make_user, monkeypatch: pytest.MonkeyPatch):
    first = seeker(db_session, make_user)
    second = seeker(db_session, make_user)
    live_job(db_session)
    real = svc.run_for_user

    def flaky(db, user, now, **kw):  # type: ignore[no-untyped-def]
        if user.id == first.id:
            raise RuntimeError("boom")
        return real(db, user, now, **kw)

    monkeypatch.setattr(svc, "run_for_user", flaky)
    stats = svc.run_scheduled(db_session, NOW)
    assert stats == {"users": 1, "created": 1, "failed": 1}
    assert items(db_session, first) == [] and len(items(db_session, second)) == 1


def test_run_never_writes_job_applications(db_session, make_user):
    user = seeker(db_session, make_user)
    live_job(db_session)
    svc.run_scheduled(db_session, NOW)
    assert application_count(db_session, user) == 0
    assert db_session.query(JobApplication).count() == 0


def test_dismissed_jobs_never_come_back(db_session, make_user):
    user = seeker(db_session, make_user, shortlist_size=1)
    only = live_job(db_session, company="Alpha")
    run(db_session, user)
    item = items(db_session, user)[0]
    item.status, item.dismiss_reason = "dismissed", "not_interested"
    db_session.commit()
    later = run(db_session, user, NOW + timedelta(days=1))
    assert later.created == 0
    assert [r.job_id for r in items(db_session, user)] == [only.id]


def test_jobs_already_shortlisted_are_not_offered_again(db_session, make_user):
    user = seeker(db_session, make_user, shortlist_size=1)
    first = live_job(db_session, company="Alpha")
    run(db_session, user)
    second = live_job(db_session, title="Another Backend", company="Beta")
    run(db_session, user, NOW + timedelta(days=1))
    assert {r.job_id for r in items(db_session, user)} == {first.id, second.id}


def test_applied_jobs_are_excluded_but_saved_jobs_stay_eligible(db_session, make_user):
    user = seeker(db_session, make_user)
    applied = live_job(db_session, company="Alpha")
    saved = live_job(db_session, company="Beta")
    db_session.add_all([JobApplication(user_id=user.id, job_id=applied.id, status="applied"), JobApplication(user_id=user.id, job_id=saved.id, status="saved")])
    db_session.commit()
    run(db_session, user)
    assert [r.job_id for r in items(db_session, user)] == [saved.id]
    assert db_session.query(JobApplication).filter(JobApplication.user_id == user.id).count() == 2


def test_duplicate_of_a_tracked_job_is_excluded_by_dedup_key(db_session, make_user):
    user = seeker(db_session, make_user)
    applied = live_job(db_session, company="Alpha", dedup_key="k1")
    live_job(db_session, title="Same job elsewhere", company="Alpha", dedup_key="k1", source="lever")
    fresh = live_job(db_session, title="Different", company="Beta", dedup_key="k2")
    db_session.add(JobApplication(user_id=user.id, job_id=applied.id, status="applied"))
    db_session.commit()
    run(db_session, user)
    assert [r.job_id for r in items(db_session, user)] == [fresh.id]


def test_avoid_list_and_salary_floor_and_visa_are_applied(db_session, make_user):
    user = seeker(db_session, make_user, avoid_companies=["Blocked Ltd"], salary_floor=60000, needs_sponsorship=True)
    live_job(db_session, company="Blocked Ltd")
    live_job(db_session, title="Low pay", company="Cheap", salary_max_annual=40000, salary_min_annual=30000, currency="GBP")
    live_job(db_session, title="No visa", company="Strict", description="We cannot offer sponsorship.")
    ok = live_job(db_session, title="Good", company="Fine", salary_max_annual=80000, salary_min_annual=70000, currency="GBP", salary_source="text")
    undisclosed = live_job(db_session, title="Undisclosed", company="Quiet")
    run(db_session, user)
    rows = {r.job_id: r for r in items(db_session, user)}
    assert set(rows) == {ok.id, undisclosed.id}
    assert rows[undisclosed.id].explanation["salary"] == "salary not disclosed"
    assert rows[undisclosed.id].explanation["visa"] == "visa unknown"


def test_old_and_non_live_and_closed_jobs_are_not_candidates(db_session, make_user):
    user = seeker(db_session, make_user)
    live_job(db_session, title="Too old", company="A", days_old=30)
    live_job(db_session, title="Demo", company="B", source="manual")
    live_job(db_session, title="Closed", company="C", status="closed")
    ok = live_job(db_session, title="Fresh", company="D", days_old=20)
    run(db_session, user)
    assert [r.job_id for r in items(db_session, user)] == [ok.id]


def test_low_match_jobs_are_dropped(db_session, make_user):
    user = seeker(db_session, make_user)
    make_job(db_session, title="Unrelated", source="greenhouse", first_seen_at=NOW, role_family="Data", seniority="Junior", skills=(("Rust", True, True), ("Go", True, True)))
    assert run(db_session, user).created == 0


def test_keyword_overlap_in_another_discipline_is_not_shortlisted(db_session, make_user):
    user = seeker(db_session, make_user)  # a senior backend engineer who lists Python and Docker
    make_job(db_session, title="Sales Executive", source="greenhouse", first_seen_at=NOW, role_family="Sales", seniority="Senior", skills=(("Python", True, True), ("Docker", True, True)))
    good = live_job(db_session, title="Backend Engineer", company="Good")
    run(db_session, user)
    items = db_session.query(AgentShortlistItem).filter(AgentShortlistItem.user_id == user.id).all()
    assert [item.job_id for item in items] == [good.id]
    assert 0.5 <= items[0].explanation["components"]["match"] <= 1.0


def test_no_resume_skips_without_error(db_session, make_user):
    user = make_user("job_seeker")
    live_job(db_session)
    result = run(db_session, user)
    assert result.created == 0 and result.skipped_reason == "no_resume"


def test_manual_run_fills_remaining_slots_only(db_session, make_user):
    user = seeker(db_session, make_user, shortlist_size=2)
    live_job(db_session, company="A")
    run(db_session, user)
    live_job(db_session, title="Second", company="B")
    live_job(db_session, title="Third", company="C")
    again = svc.run_for_user(db_session, user, NOW, manual=True)
    assert again.created == 1
    full = svc.run_for_user(db_session, user, NOW, manual=True)
    assert full.created == 0 and full.skipped_reason == "already_full"


def test_run_records_activity_and_one_notification_per_day(db_session, make_user):
    user = seeker(db_session, make_user, shortlist_size=1)
    live_job(db_session, company="A")
    live_job(db_session, title="Second", company="B")
    run(db_session, user)
    svc.run_for_user(db_session, user, NOW + timedelta(hours=1), manual=True)
    kinds = [a.kind for a in db_session.query(AgentActivity).filter(AgentActivity.user_id == user.id).order_by(AgentActivity.id)]
    assert "shortlisted" in kinds and "shortlist_run" in kinds and "shortlist_manual_run" in kinds
    notes = db_session.query(Notification).filter(Notification.user_id == user.id, Notification.kind == "agent_shortlist_ready").all()
    assert len(notes) == 1


def test_stale_items_expire_after_the_job_closed_and_30_days_passed(db_session, make_user):
    user = seeker(db_session, make_user)
    job_row = live_job(db_session)
    run(db_session, user)
    row = items(db_session, user)[0]
    job_row.status = "closed"
    row.run_date = date(2026, 5, 1)
    db_session.commit()
    assert svc.expire_stale_items(db_session, user.id, date(2026, 6, 10)) == 1
    assert row.status == "expired"


def test_celery_task_is_registered():
    from app.workers.celery_app import celery_app

    assert celery_app.conf.beat_schedule["run-agent-shortlist"]["task"] == "skillradar.run_agent_shortlist"
    import app.workers.tasks as tasks

    assert tasks.run_agent_shortlist.name == "skillradar.run_agent_shortlist"
