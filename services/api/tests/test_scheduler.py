from __future__ import annotations

import importlib
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.models import CompanyBoard
from app.services.ingestion import scheduler


def _boards(db_session, count: int = 3) -> list[CompanyBoard]:
    rows = [CompanyBoard(provider="greenhouse", board_id=f"b{i}", company_name=f"Co{i}", enabled=True) for i in range(count)]
    db_session.add_all(rows)
    db_session.commit()
    return rows


@pytest.fixture(autouse=True)
def _fast(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(scheduler, "_sleep", lambda seconds: None)
    monkeypatch.setattr(scheduler, "seed_if_empty", lambda db: 0)
    monkeypatch.setattr(scheduler, "adzuna_configured", lambda: False)
    monkeypatch.setattr(scheduler, "_acquire_lock", lambda: True)


def _run_stub(failing: set[str], calls: list[str]):  # type: ignore[no-untyped-def]
    def run(db, source, config):  # type: ignore[no-untyped-def]
        calls.append(config["board_id"])
        ok = config["board_id"] not in failing
        return SimpleNamespace(status="completed" if ok else "failed", jobs_found=5 if ok else 0)

    return run


def test_lock_prevents_overlap(db_session, monkeypatch) -> None:
    monkeypatch.setattr(scheduler, "_acquire_lock", lambda: False)
    monkeypatch.setattr(scheduler, "run_ingestion", Mock())
    _boards(db_session)
    result = scheduler.run_scheduled_ingestion(db_session)
    assert result["status"] == "locked"
    scheduler.run_ingestion.assert_not_called()


def test_real_lock_uses_set_nx_with_interval_ttl(monkeypatch) -> None:
    importlib.reload(scheduler)  # restore the real _acquire_lock replaced by the autouse fixture
    client = Mock()
    client.set.side_effect = [True, None]
    monkeypatch.setattr(scheduler, "get_redis_client", lambda: client)
    monkeypatch.setattr(scheduler.settings, "ingestion_interval_minutes", 360)
    assert scheduler._acquire_lock() is True
    assert scheduler._acquire_lock() is False
    client.set.assert_called_with(scheduler.LOCK_KEY, "1", nx=True, ex=360 * 60)


def test_redis_outage_does_not_block_run(monkeypatch) -> None:
    importlib.reload(scheduler)
    monkeypatch.setattr(scheduler, "get_redis_client", Mock(side_effect=ConnectionError("down")))
    assert scheduler._acquire_lock() is True


def test_one_failing_board_does_not_stop_others(db_session, monkeypatch) -> None:
    _boards(db_session)
    calls: list[str] = []
    monkeypatch.setattr(scheduler, "run_ingestion", _run_stub({"b1"}, calls))
    result = scheduler.run_scheduled_ingestion(db_session)
    assert calls == ["b0", "b1", "b2"]
    assert result["boards"] == 3 and result["failed"] == 1 and result["jobs_found"] == 10
    rows = {board.board_id: board for board in db_session.query(CompanyBoard).all()}
    assert rows["b1"].last_status == "failed" and rows["b1"].consecutive_failures == 1
    assert rows["b0"].last_status == "completed" and rows["b0"].last_job_count == 5 and rows["b0"].last_run_at is not None


def test_exception_in_run_does_not_stop_others(db_session, monkeypatch) -> None:
    _boards(db_session, 2)
    seen: list[str] = []

    def run(db, source, config):  # type: ignore[no-untyped-def]
        seen.append(config["board_id"])
        if config["board_id"] == "b0":
            raise RuntimeError("boom")
        return SimpleNamespace(status="completed", jobs_found=1)

    monkeypatch.setattr(scheduler, "run_ingestion", run)
    result = scheduler.run_scheduled_ingestion(db_session)
    assert seen == ["b0", "b1"] and result["failed"] == 1


def test_auto_disable_after_five_consecutive_failures(db_session, monkeypatch) -> None:
    _boards(db_session, 1)
    monkeypatch.setattr(scheduler, "run_ingestion", _run_stub({"b0"}, []))
    for _ in range(4):
        scheduler.run_scheduled_ingestion(db_session)
    assert db_session.query(CompanyBoard).one().enabled is True
    result = scheduler.run_scheduled_ingestion(db_session)
    board = db_session.query(CompanyBoard).one()
    assert board.enabled is False and board.consecutive_failures == 5 and result["disabled"] == 1
    calls: list[str] = []
    monkeypatch.setattr(scheduler, "run_ingestion", _run_stub(set(), calls))
    scheduler.run_scheduled_ingestion(db_session)
    assert calls == []


def test_success_resets_failure_counter(db_session, monkeypatch) -> None:
    _boards(db_session, 1)
    monkeypatch.setattr(scheduler, "run_ingestion", _run_stub({"b0"}, []))
    scheduler.run_scheduled_ingestion(db_session)
    monkeypatch.setattr(scheduler, "run_ingestion", _run_stub(set(), []))
    scheduler.run_scheduled_ingestion(db_session)
    assert db_session.query(CompanyBoard).one().consecutive_failures == 0


def test_adzuna_runs_only_when_configured(db_session, monkeypatch) -> None:
    sources: list[str] = []

    def run(db, source, config):  # type: ignore[no-untyped-def]
        sources.append(source)
        return SimpleNamespace(status="completed", jobs_found=0)

    monkeypatch.setattr(scheduler, "run_ingestion", run)
    scheduler.run_scheduled_ingestion(db_session)
    assert sources == []
    monkeypatch.setattr(scheduler, "adzuna_configured", lambda: True)
    result = scheduler.run_scheduled_ingestion(db_session)
    assert sources == ["adzuna"] and result["adzuna"] == "completed"


def _reload_celery(monkeypatch, enabled: bool, minutes: int):  # type: ignore[no-untyped-def]
    from app.core.config import settings

    monkeypatch.setattr(settings, "ingestion_schedule_enabled", enabled)
    monkeypatch.setattr(settings, "ingestion_interval_minutes", minutes)
    import app.workers.celery_app as module

    return importlib.reload(module).celery_app.conf.beat_schedule


def test_beat_entry_absent_when_disabled(monkeypatch) -> None:
    schedule = _reload_celery(monkeypatch, False, 360)
    assert "run-scheduled-ingestion" not in schedule and "run-job-alerts" in schedule


def test_beat_entry_present_with_clamped_interval(monkeypatch) -> None:
    schedule = _reload_celery(monkeypatch, True, 5)
    assert schedule["run-scheduled-ingestion"]["task"] == "skillradar.run_scheduled_ingestion"
    assert schedule["run-scheduled-ingestion"]["schedule"] == 15 * 60.0
    assert _reload_celery(monkeypatch, True, 360)["run-scheduled-ingestion"]["schedule"] == 360 * 60.0
    _reload_celery(monkeypatch, False, 360)
