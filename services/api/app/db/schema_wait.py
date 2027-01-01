"""Read-only check that the database is at the Alembic head of this code, plus a bounded wait for it.

The API container applies migrations at startup (DB_AUTO_MIGRATE). The Celery worker never migrates; when it starts
first it waits here instead. Migrations run in one transaction together with the alembic_version update, so a matching
version means every column of that revision exists.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable

from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from app.db.migrate import ALEMBIC_DIR

logger = logging.getLogger(__name__)

SCHEMA_WAIT_SECONDS = 120.0
SCHEMA_WAIT_FIRST_DELAY = 2.0
SCHEMA_WAIT_MAX_DELAY = 15.0


def code_head() -> str | None:
    return ScriptDirectory(str(ALEMBIC_DIR / "alembic")).get_current_head()


def schema_at_head(engine: Engine) -> bool:
    """True when alembic_version equals the code's head. Raises when the database cannot be queried."""
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision() == code_head()


def wait_for_schema(
    engine: Engine,
    timeout: float = SCHEMA_WAIT_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> bool:
    """Poll with backoff until the schema is at head. Returns False after `timeout` seconds. Never migrates or writes."""
    start = monotonic()
    delay = SCHEMA_WAIT_FIRST_DELAY
    attempts = 0
    reason = "schema behind code head"
    while True:
        attempts += 1
        try:
            if schema_at_head(engine):
                if attempts > 1:
                    logger.info("schema at head after %d checks, %.0fs", attempts, monotonic() - start)
                return True
            reason = "schema behind code head"
        except Exception as exc:  # noqa: BLE001
            reason = f"database not ready ({exc.__class__.__name__})"
        remaining = timeout - (monotonic() - start)
        if remaining <= 0:
            logger.warning("gave up waiting for schema after %d checks over %.0fs: %s", attempts, monotonic() - start, reason)
            return False
        if attempts == 1:
            logger.info("waiting for schema migrations to finish (%s), up to %.0fs", reason, timeout)
        sleep(min(delay, remaining))
        delay = min(delay * 2, SCHEMA_WAIT_MAX_DELAY)
