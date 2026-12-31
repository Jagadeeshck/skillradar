from __future__ import annotations
import importlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from app.models import CompanyBoard, IngestionBatch
from app.services.ingestion import scheduler
NOW = datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc)
@pytest.fixture(autouse=True)
def _fast(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(scheduler, "_sleep", lambda seconds: None)
    monkeypatch.setattr(scheduler, "seed_if_empty", lambda db: 0)
    monkeypatch.setattr(scheduler, "adzuna_configured", lambda: False)
    monkeypatch.setattr(scheduler, "_acquire_lock", lambda: True)
    monkeypatch.setattr(scheduler, "_sync_es", lambda db, ids: len(ids))
def _boards(db, count: int) -> None:  # type: ignore[no-untyped-def]
    db.add_all([CompanyBoard(provider="greenhouse", board_id=f"b{i}", company_name=f"Co{i}", enabled=True) for i in range(count)])
    db.commit()
def _run(failing: set[str], **extra):  # type: ignore[no-untyped-def]
    def run(db, source, config):  # type: ignore[no-untyped-def]
        ok = config["board_id"] not in failing
        fields = {"jobs_created": 2, "jobs_updated": 3, "jobs_closed": 1, "jobs_reopened": 1, "skipped_reason": None, **(extra if ok else {})}
        return SimpleNamespace(status="completed" if ok else "failed", jobs_found=5 if ok else 0, **fields)
    return run
def test_batch_row_counts_completed(db_session, monkeypatch) -> None:
    _boards(db_session, 3)
    monkeypatch.setattr(scheduler, "run_ingestion", _run(set()))
    summary = scheduler.run_scheduled_ingestion(db_session)
    batch = db_session.query(IngestionBatch).one()
    assert summary["boards"] == 3 and summary["failed"] == 0
    assert (batch.status, batch.trigger, batch.boards_total, batch.boards_ok, batch.boards_failed) == ("completed", "scheduled", 3, 3, 0)
    assert (batch.jobs_seen, batch.jobs_created, batch.jobs_updated, batch.jobs_closed, batch.jobs_reopened) == (15, 6, 9, 3, 3)
    assert batch.completed_at is not None
def test_batch_partial_failed_and_suspicious(db_session, monkeypatch) -> None:
    _boards(db_session, 3)
    monkeypatch.setattr(scheduler, "run_ingestion", _run({"b0"}, skipped_reason="small_fetch"))
    scheduler.run_scheduled_ingestion(db_session)
    batch = db_session.query(IngestionBatch).one()
    assert batch.status == "partial" and batch.boards_failed == 1 and batch.boards_suspicious == 2
    db_session.query(IngestionBatch).delete()
    db_session.commit()
    monkeypatch.setattr(scheduler, "run_ingestion", _run({"b0", "b1", "b2"}))
    scheduler.run_scheduled_ingestion(db_session)
    assert db_session.query(IngestionBatch).one().status == "failed"
def test_incomplete_fetch_counts_as_skipped(db_session, monkeypatch) -> None:
    _boards(db_session, 1)
    monkeypatch.setattr(scheduler, "run_ingestion", _run(set(), skipped_reason="incomplete_fetch"))
    scheduler.run_scheduled_ingestion(db_session)
    batch = db_session.query(IngestionBatch).one()
    assert batch.boards_skipped == 1 and batch.boards_suspicious == 0
def test_trigger_is_recorded(db_session, monkeypatch) -> None:
    monkeypatch.setattr(scheduler, "run_ingestion", _run(set()))
    scheduler.run_scheduled_ingestion(db_session, trigger="catchup")
    assert db_session.query(IngestionBatch).one().trigger == "catchup"
def test_lock_writes_locked_row_and_runs_nothing(db_session, monkeypatch) -> None:
    _boards(db_session, 2)
    monkeypatch.setattr(scheduler, "_acquire_lock", lambda: False)
    run = Mock()
    monkeypatch.setattr(scheduler, "run_ingestion", run)
    assert scheduler.run_scheduled_ingestion(db_session)["status"] == "locked"
    run.assert_not_called()
    assert db_session.query(IngestionBatch).one().status == "locked"
    assert scheduler.catchup_needed(db_session, NOW, 24) is True  # a locked row is not a success
def test_catchup_needed_cases(db_session) -> None:
    assert scheduler.catchup_needed(db_session, NOW, 24) is True  # no history
    db_session.add(IngestionBatch(trigger="scheduled", started_at=NOW, completed_at=NOW - timedelta(hours=5), status="completed"))
    db_session.commit()
    assert scheduler.catchup_needed(db_session, NOW, 24) is False
    assert scheduler.catchup_needed(db_session, NOW, 4) is True
    db_session.add(IngestionBatch(trigger="scheduled", started_at=NOW, completed_at=NOW - timedelta(hours=1), status="failed"))
    db_session.commit()
    assert scheduler.catchup_needed(db_session, NOW, 24) is False  # failed rows are ignored, the older success still counts
def test_catchup_needed_old_success(db_session) -> None:
    db_session.add(IngestionBatch(trigger="scheduled", started_at=NOW, completed_at=NOW - timedelta(hours=30), status="partial"))
    db_session.commit()
    assert scheduler.catchup_needed(db_session, NOW, 24) is True
def _handler(monkeypatch, enabled: bool, needed: bool):  # type: ignore[no-untyped-def]
    from app.core.config import settings
    monkeypatch.setattr(settings, "ingestion_schedule_enabled", enabled)
    import app.workers.celery_app as module
    module = importlib.reload(module)
    import app.workers.tasks as tasks
    task = Mock()
    monkeypatch.setattr(tasks, "run_scheduled_ingestion", task)
    monkeypatch.setattr(scheduler, "catchup_needed", lambda db, now, hours: needed)
    monkeypatch.setattr("app.db.session.SessionLocal", lambda: Mock())
    return module, task
def test_worker_ready_enqueues_one_catchup_with_countdown(monkeypatch) -> None:
    module, task = _handler(monkeypatch, True, True)
    assert module.enqueue_catchup_if_needed() is True
    task.apply_async.assert_called_once_with(kwargs={"trigger": "catchup"}, countdown=90)
    monkeypatch.undo()
    importlib.reload(module)
def test_worker_ready_does_nothing_when_recent_or_disabled(monkeypatch) -> None:
    module, task = _handler(monkeypatch, True, False)
    assert module.enqueue_catchup_if_needed() is False
    task.apply_async.assert_not_called()
    module, task = _handler(monkeypatch, False, True)
    assert module.enqueue_catchup_if_needed() is False
    task.apply_async.assert_not_called()
    monkeypatch.undo()
    importlib.reload(module)
def test_worker_ready_never_raises(monkeypatch) -> None:
    module, task = _handler(monkeypatch, True, True)
    task.apply_async.side_effect = RuntimeError("broker down")
    assert module.enqueue_catchup_if_needed() is False
    monkeypatch.undo()
    importlib.reload(module)
def test_schedule_is_enabled_by_default() -> None:
    from app.core.config import Settings
    assert Settings.model_fields["ingestion_schedule_enabled"].default is True
