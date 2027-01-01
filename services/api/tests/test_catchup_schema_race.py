from __future__ import annotations

import importlib
import logging
from unittest.mock import MagicMock, Mock

import pytest

from app.core.config import settings
from app.db import schema_wait


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _states(monkeypatch, states: list[object]) -> list[int]:  # type: ignore[no-untyped-def]
    """schema_at_head returns or raises the given items in order, then repeats the last one."""
    calls: list[int] = []

    def fake(engine):  # type: ignore[no-untyped-def]
        calls.append(1)
        item = states[min(len(calls) - 1, len(states) - 1)]
        if isinstance(item, Exception):
            raise item
        return bool(item)

    monkeypatch.setattr(schema_wait, "schema_at_head", fake)
    return calls


def _wait(clock: Clock, timeout: float = 120.0) -> bool:
    return schema_wait.wait_for_schema(Mock(), timeout=timeout, sleep=clock.sleep, monotonic=clock.monotonic)


def test_schema_ahead_at_start_does_not_sleep(monkeypatch) -> None:
    clock = Clock()
    _states(monkeypatch, [True])
    assert _wait(clock) is True
    assert clock.sleeps == []


def test_schema_behind_then_ahead_waits_with_backoff(monkeypatch, caplog) -> None:
    clock = Clock()
    calls = _states(monkeypatch, [False, False, False, True])
    with caplog.at_level(logging.INFO, logger="app.db.schema_wait"):
        assert _wait(clock) is True
    assert len(calls) == 4
    assert clock.sleeps == [2.0, 4.0, 8.0]
    assert "waiting for schema migrations" in caplog.text


def test_schema_never_ahead_gives_up_within_timeout(monkeypatch, caplog) -> None:
    clock = Clock()
    _states(monkeypatch, [False])
    with caplog.at_level(logging.INFO, logger="app.db.schema_wait"):
        assert _wait(clock, timeout=120.0) is False
    assert clock.now == pytest.approx(120.0)
    assert max(clock.sleeps) <= schema_wait.SCHEMA_WAIT_MAX_DELAY
    assert "gave up waiting for schema" in caplog.text
    assert "schema behind code head" in caplog.text


def test_db_unreachable_is_retried_and_reported(monkeypatch, caplog) -> None:
    clock = Clock()
    _states(monkeypatch, [ConnectionError("down"), True])
    assert _wait(clock) is True
    _states(monkeypatch, [ConnectionError("down")])
    with caplog.at_level(logging.WARNING, logger="app.db.schema_wait"):
        assert _wait(Clock(), timeout=10.0) is False
    assert "database not ready (ConnectionError)" in caplog.text


def test_schema_at_head_compares_alembic_version_to_code_head(monkeypatch) -> None:
    context = Mock()
    monkeypatch.setattr(schema_wait.MigrationContext, "configure", lambda connection: context)
    engine = MagicMock()
    context.get_current_revision.return_value = schema_wait.code_head()
    assert schema_wait.schema_at_head(engine) is True
    context.get_current_revision.return_value = "0001_old"
    assert schema_wait.schema_at_head(engine) is False
    context.get_current_revision.return_value = None  # no alembic_version table yet
    assert schema_wait.schema_at_head(engine) is False


@pytest.fixture
def celery_module(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(settings, "ingestion_schedule_enabled", True)
    import app.workers.celery_app as module

    module = importlib.reload(module)
    yield module
    monkeypatch.undo()
    importlib.reload(module)


def test_catchup_runs_after_wait_succeeds(celery_module, monkeypatch) -> None:
    waited = Mock(return_value=True)
    monkeypatch.setattr(schema_wait, "wait_for_schema", waited)
    enqueue = Mock(return_value=True)
    monkeypatch.setattr(celery_module, "enqueue_catchup_if_needed", enqueue)
    assert celery_module.catchup_after_schema_wait() is True
    waited.assert_called_once()
    enqueue.assert_called_once_with()


def test_catchup_gives_up_cleanly_and_hourly_fallback_is_scheduled(celery_module, monkeypatch, caplog) -> None:
    monkeypatch.setattr(schema_wait, "wait_for_schema", Mock(return_value=False))
    enqueue = Mock()
    monkeypatch.setattr(celery_module, "enqueue_catchup_if_needed", enqueue)
    with caplog.at_level(logging.WARNING):
        assert celery_module.catchup_after_schema_wait() is False
    enqueue.assert_not_called()
    assert "schema not ready; the hourly check will retry" in caplog.text
    entry = celery_module.celery_app.conf.beat_schedule["ingestion-catchup-check"]
    assert entry["task"] == "skillradar.ingestion_catchup_check"
    assert entry["schedule"] == 3600.0


def test_hourly_fallback_not_scheduled_when_ingestion_disabled(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ingestion_schedule_enabled", False)
    import app.workers.celery_app as module

    module = importlib.reload(module)
    assert "ingestion-catchup-check" not in module.celery_app.conf.beat_schedule
    monkeypatch.undo()
    importlib.reload(module)


def test_hourly_task_skips_when_schema_behind_and_runs_when_ready(celery_module, monkeypatch, caplog) -> None:
    enqueue = Mock(return_value=True)
    monkeypatch.setattr(celery_module, "enqueue_catchup_if_needed", enqueue)
    monkeypatch.setattr(schema_wait, "schema_at_head", lambda engine: False)
    with caplog.at_level(logging.WARNING):
        assert celery_module.catchup_if_schema_ready() is False
    enqueue.assert_not_called()
    assert "schema behind code head; will retry next hour" in caplog.text
    monkeypatch.setattr(schema_wait, "schema_at_head", lambda engine: True)
    assert celery_module.catchup_if_schema_ready() is True
    enqueue.assert_called_once_with()


def test_real_errors_after_schema_ready_still_surface(celery_module, monkeypatch, caplog) -> None:
    from app.services.ingestion import scheduler

    monkeypatch.setattr(schema_wait, "wait_for_schema", Mock(return_value=True))
    monkeypatch.setattr("app.db.session.SessionLocal", lambda: Mock())
    monkeypatch.setattr(scheduler, "catchup_needed", Mock(side_effect=ValueError("boom")))
    with caplog.at_level(logging.WARNING):
        assert celery_module.catchup_after_schema_wait() is False
    assert "ingestion catch-up check failed: ValueError" in caplog.text


def test_worker_ready_starts_background_thread(celery_module, monkeypatch) -> None:
    thread = Mock()
    monkeypatch.setattr(celery_module.threading, "Thread", Mock(return_value=thread))
    celery_module._start_catchup_thread()
    thread.start.assert_called_once_with()
    assert celery_module.threading.Thread.call_args.kwargs["daemon"] is True


def test_beat_task_registered() -> None:
    from app.workers.celery_app import celery_app

    celery_app.loader.import_default_modules()
    assert "skillradar.ingestion_catchup_check" in celery_app.tasks
