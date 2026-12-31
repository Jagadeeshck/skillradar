from __future__ import annotations
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from seeker_helpers import make_job
from app.core.config import settings
from app.models import CompanyBoard, Job
from app.services.ingestion import service
from app.services.ingestion.providers import smartrecruiters
from app.services.ingestion.schemas import NormalizedJob
KEY = "greenhouse:acme"
CONFIG = {"board_key": KEY}
def _job(n: int, source: str = "greenhouse", **overrides) -> NormalizedJob:  # type: ignore[no-untyped-def]
    data = {
        "source": source,
        "external_job_id": f"{source}-{n}",
        "company_name": "Acme Ltd",
        "title": f"Platform Engineer {n}",
        "description": f"Python and Kubernetes platform work {n}.",
        "city": "London",
        "country": "United Kingdom",
        "apply_url": f"https://{source}.example.com/{n}",
    }
    data.update(overrides)
    return NormalizedJob(**data)
@pytest.fixture
def indexer(monkeypatch):  # type: ignore[no-untyped-def]
    mock = Mock()
    mock.index_jobs.side_effect = lambda jobs: {"indexed": len(jobs), "failed": 0}
    monkeypatch.setattr(service, "JobSearchIndexer", lambda: mock)
    return mock
@pytest.fixture
def run(db_session, indexer, monkeypatch):  # type: ignore[no-untyped-def]
    def _run(jobs, source: str = "greenhouse", config: dict | None = None, error: Exception | None = None):  # type: ignore[no-untyped-def]
        class _Client:
            source_name = source
            def fetch_jobs(self, config):  # type: ignore[no-untyped-def]
                if error:
                    raise error
                return jobs
        monkeypatch.delitem(service.PROVIDER_REGISTRY, source, raising=False)
        monkeypatch.setitem(service._CLIENTS, source, _Client)
        return service.run_ingestion(db_session, source, CONFIG if config is None else config)
    return _run
def _age(db, hours: float = 48) -> None:  # type: ignore[no-untyped-def]
    for job in db.query(Job).all():
        job.last_seen_at = datetime.now(timezone.utc) - timedelta(hours=hours)
    db.commit()
def _status(db) -> dict[str, str]:  # type: ignore[no-untyped-def]
    db.expire_all()
    return {job.title: job.status for job in db.query(Job)}
def test_new_job_created_and_changed_job_updated(db_session, run) -> None:  # type: ignore[no-untyped-def]
    first = run([_job(1), _job(2)])
    assert (first.jobs_created, first.board_key, first.complete) == (2, KEY, True)
    assert {job.board_key for job in db_session.query(Job)} == {KEY}
    second = run([_job(1, description="Changed Go and Rust platform work."), _job(2), _job(3)])
    assert (second.jobs_created, second.jobs_updated) == (1, 2)
    assert db_session.query(Job).filter(Job.title == "Platform Engineer 1").one().description.startswith("Changed")
def test_closes_on_second_miss_after_grace(db_session, run) -> None:  # type: ignore[no-untyped-def]
    run([_job(1), _job(2), _job(3), _job(4)])
    _age(db_session)
    run([_job(1), _job(2), _job(3)])
    assert _status(db_session)["Platform Engineer 4"] == "open"
    assert db_session.query(Job).filter(Job.title == "Platform Engineer 4").one().missed_runs == 1
    third = run([_job(1), _job(2), _job(3)])
    gone = db_session.query(Job).filter(Job.title == "Platform Engineer 4").one()
    assert (gone.status, gone.closed_reason, gone.missed_runs) == ("closed", "removed", 2)
    assert gone.closed_at is not None and gone.closed_date is not None
    assert (third.jobs_closed, third.skipped_reason) == (1, None)
    assert sum(1 for status in _status(db_session).values() if status == "open") == 3
def test_grace_blocks_closure_when_last_seen_is_recent(db_session, run) -> None:  # type: ignore[no-untyped-def]
    run([_job(1), _job(2), _job(3), _job(4)])
    for _ in range(3):
        run([_job(1), _job(2), _job(3)])
    assert _status(db_session)["Platform Engineer 4"] == "open"
    assert db_session.query(Job).filter(Job.title == "Platform Engineer 4").one().missed_runs == 3
def test_seen_job_resets_missed_runs(db_session, run) -> None:  # type: ignore[no-untyped-def]
    run([_job(1), _job(2), _job(3), _job(4)])
    run([_job(1), _job(2), _job(3)])
    run([_job(1), _job(2), _job(3), _job(4)])
    assert db_session.query(Job).filter(Job.title == "Platform Engineer 4").one().missed_runs == 0
def test_reappearing_job_is_reopened_and_closed_at_cleared(db_session, run) -> None:  # type: ignore[no-untyped-def]
    run([_job(1), _job(2), _job(3), _job(4)])
    _age(db_session)
    run([_job(1), _job(2), _job(3)])
    run([_job(1), _job(2), _job(3)])
    assert _status(db_session)["Platform Engineer 4"] == "closed"
    back = run([_job(1), _job(2), _job(3), _job(4)])
    job = db_session.query(Job).filter(Job.title == "Platform Engineer 4").one()
    assert (job.status, job.closed_at, job.closed_date, job.closed_reason, job.missed_runs, back.jobs_reopened) == ("open", None, None, None, 0, 1)
def test_failed_fetch_closes_nothing(db_session, run) -> None:  # type: ignore[no-untyped-def]
    run([_job(1), _job(2)])
    _age(db_session)
    failed = run([], error=RuntimeError("boom"))
    assert failed.status == "failed"
    assert set(_status(db_session).values()) == {"open"}
    assert {job.missed_runs for job in db_session.query(Job)} == {0}
def test_empty_and_small_fetches_close_nothing_and_record_reason(db_session, run) -> None:  # type: ignore[no-untyped-def]
    run([_job(n) for n in range(1, 7)])
    _age(db_session)
    empty = run([])
    assert (empty.status, empty.skipped_reason) == ("completed", "empty_fetch")
    small = run([_job(1), _job(2)])  # 2 of 6 is below the 50% floor
    assert small.skipped_reason == "small_fetch"
    assert set(_status(db_session).values()) == {"open"}
    assert {job.missed_runs for job in db_session.query(Job)} == {0}
def test_max_fraction_cap_limits_closures_per_run(db_session, run, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(settings, "job_close_min_fetch_fraction", 0.0)
    run([_job(n) for n in range(1, 11)])
    _age(db_session)
    run([_job(1)])
    result = run([_job(1)])
    assert result.jobs_closed == 4  # max(3, 40% of 10)
    assert sum(1 for status in _status(db_session).values() if status == "closed") == 4
    assert run([_job(1)]).jobs_closed == 3  # 6 still open: max(3, 40% of 6)
def test_incomplete_flag_closes_nothing(db_session, run, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    run([_job(n) for n in range(1, 5)])
    _age(db_session)
    outcome = service.reconcile_board(db_session, "greenhouse", KEY, {"greenhouse-1"}, False, datetime.now(timezone.utc))
    assert outcome == {"closed_ids": [], "skipped_reason": "incomplete_fetch"}
    assert set(_status(db_session).values()) == {"open"}
def _smart_get(total: int, page_size: int = 100):  # type: ignore[no-untyped-def]
    def get_json(url, params=None):  # type: ignore[no-untyped-def]
        if params is None:
            return {"id": url.rsplit("/", 1)[-1], "jobAd": {"sections": {"a": {"text": "Python platform work"}}}}
        offset = params["offset"]
        ids = range(offset, min(offset + page_size, total))
        return {"totalFound": total, "content": [{"id": f"sr-{i}", "name": f"Engineer {i}"} for i in ids]}
    return get_json
def test_capped_smartrecruiters_fetch_is_incomplete_and_closes_nothing(db_session, indexer, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(smartrecruiters, "get_json", _smart_get(150))
    config = {"provider": "smartrecruiters", "board_id": "acme", "company_name": "Acme", "board_key": "smartrecruiters:acme"}
    first = service.run_ingestion(db_session, "smartrecruiters", config)
    assert (first.status, first.complete, first.jobs_found) == ("completed", False, 100)
    keep = db_session.query(Job).first()
    keep.external_job_id = "sr-old"
    _age(db_session)
    second = service.run_ingestion(db_session, "smartrecruiters", config)
    assert second.skipped_reason == "incomplete_fetch" and second.jobs_closed == 0
    assert set(_status(db_session).values()) == {"open"}
def test_uncapped_smartrecruiters_fetch_is_complete(db_session, indexer, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(smartrecruiters, "get_json", _smart_get(30))
    config = {"provider": "smartrecruiters", "board_id": "acme", "company_name": "Acme", "board_key": "smartrecruiters:acme"}
    assert service.run_ingestion(db_session, "smartrecruiters", config).complete is True
def test_smartrecruiters_pagination_stopping_early_is_incomplete(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(smartrecruiters, "get_json", _smart_get(250, page_size=60))
    provider = smartrecruiters.SmartRecruitersProvider()
    provider.fetch_items("acme", {})
    assert provider.fetch_complete is False
def test_cross_source_duplicate_keeps_canonical_open(db_session, run) -> None:  # type: ignore[no-untyped-def]
    run([_job(n) for n in range(1, 5)])
    _age(db_session, 72)
    other = {"board_key": "lever:acme"}
    run([_job(1, "lever")], "lever", other)  # merges into greenhouse job 1 and refreshes its last_seen_at
    run([_job(2), _job(3), _job(4)])
    run([_job(2), _job(3), _job(4)])
    status = _status(db_session)
    assert status["Platform Engineer 1"] == "open"
    assert db_session.query(Job).filter(Job.title == "Platform Engineer 1").one().missed_runs == 2
def test_deleted_from_es_for_closed_ids(db_session, run, indexer) -> None:  # type: ignore[no-untyped-def]
    run([_job(n) for n in range(1, 5)])
    _age(db_session)
    run([_job(1), _job(2), _job(3)])
    run([_job(1), _job(2), _job(3)])
    closed = db_session.query(Job).filter(Job.title == "Platform Engineer 4").one()
    indexer.delete_job.assert_called_once_with(closed.id)
    indexed_ids = [job.id for call in indexer.index_jobs.call_args_list for job in call.args[0]]
    assert indexed_ids.count(closed.id) == 1  # indexed only in the first run
def test_sync_closed_to_es_redeletes_recent_closures(db_session) -> None:  # type: ignore[no-untyped-def]
    now = datetime.now(timezone.utc)
    recent = make_job(db_session, title="Recent", status="closed", closed_at=now - timedelta(days=1))
    make_job(db_session, title="Old", status="closed", closed_at=now - timedelta(days=30))
    make_job(db_session, title="Open")
    indexer = Mock()
    assert service.sync_closed_to_es(db_session, indexer) == 1
    indexer.delete_job.assert_called_once_with(recent.id)
def test_expire_dead_boards_closes_old_jobs_of_disabled_or_failing_boards(db_session) -> None:  # type: ignore[no-untyped-def]
    now = datetime.now(timezone.utc)
    db_session.add_all([
        CompanyBoard(provider="greenhouse", board_id="off", company_name="Off", enabled=False),
        CompanyBoard(provider="greenhouse", board_id="bad", company_name="Bad", enabled=True, last_status="failed"),
        CompanyBoard(provider="greenhouse", board_id="ok", company_name="Ok", enabled=True, last_status="completed"),
    ])
    db_session.commit()
    old = now - timedelta(days=40)
    for board, seen in (("off", old), ("bad", old), ("ok", old), ("off", now)):
        make_job(db_session, title=f"{board}-{seen.day}", board_key=f"greenhouse:{board}", last_seen_at=seen)
    ids = service.expire_dead_boards(db_session, now)
    assert len(ids) == 2
    db_session.expire_all()
    states = {job.title: (job.status, job.closed_reason) for job in db_session.query(Job)}
    assert states[f"off-{old.day}"] == ("closed", "expired") and states[f"bad-{old.day}"] == ("closed", "expired")
    assert states[f"ok-{old.day}"][0] == "open" and states[f"off-{now.day}"][0] == "open"
def test_scheduler_expires_only_after_an_ok_board(db_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.services.ingestion import scheduler
    monkeypatch.setattr(scheduler, "_sleep", lambda seconds: None)
    monkeypatch.setattr(scheduler, "seed_if_empty", lambda db: 0)
    monkeypatch.setattr(scheduler, "adzuna_configured", lambda: False)
    monkeypatch.setattr(scheduler, "_acquire_lock", lambda: True)
    monkeypatch.setattr(scheduler, "_sync_es", lambda db, ids: None)
    expire = Mock(return_value=[])
    monkeypatch.setattr(scheduler, "expire_dead_boards", expire)
    db_session.add(CompanyBoard(provider="greenhouse", board_id="b1", company_name="B1", enabled=True))
    db_session.commit()
    monkeypatch.setattr(scheduler, "run_ingestion", lambda db, source, config: SimpleNamespace(status="failed", jobs_found=0))
    scheduler.run_scheduled_ingestion(db_session)
    expire.assert_not_called()
    monkeypatch.setattr(scheduler, "run_ingestion", lambda db, source, config: SimpleNamespace(status="completed", jobs_found=1))
    scheduler.run_scheduled_ingestion(db_session)
    expire.assert_called_once()
