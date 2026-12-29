"""Alembic is the only schema writer outside tests.

`upgrade_or_adopt` handles three database states:
1. no SkillRadar tables and no alembic_version: `alembic upgrade head`.
2. alembic_version present: `alembic upgrade head`.
3. tables without alembic_version (built by the old create_all startup): compare with the models,
   repair additive drift (missing tables, columns, indexes, unique constraints), then stamp head.
   Any other difference is refused and nothing is changed.

A Postgres advisory lock serialises concurrent starts. Logs carry only counts and table/column names.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Column, Connection, Engine, inspect, text
from sqlalchemy.schema import Index, UniqueConstraint

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base

logger = logging.getLogger(__name__)

ADVISORY_LOCK_KEY = 7_261_061_001
ALEMBIC_DIR = Path(__file__).resolve().parents[2]

MIGRATED = "migrated"
ADOPTED = "adopted"
ALREADY_CURRENT = "already_current"


class MigrationRefused(RuntimeError):
    """The database differs from the models in a way that is not safe to repair automatically."""


def _alembic_config(connection: Connection) -> Config:
    cfg = Config(str(ALEMBIC_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(ALEMBIC_DIR / "alembic"))
    cfg.attributes["connection"] = connection
    return cfg


def _flatten(diff: list[Any]) -> list[tuple[Any, ...]]:
    flat: list[tuple[Any, ...]] = []
    for item in diff:
        if isinstance(item, list):
            flat.extend(_flatten(item))
        else:
            flat.append(item)
    return flat


def _compare(connection: Connection) -> list[tuple[Any, ...]]:
    context = MigrationContext.configure(connection, opts={"compare_type": True})
    return _flatten(compare_metadata(context, Base.metadata))


def _describe(op: tuple[Any, ...]) -> str:
    kind = op[0]
    obj = op[-1] if kind not in ("modify_type", "modify_nullable", "modify_default") else None
    if kind in ("add_table", "remove_table"):
        return f"{kind} {obj.name}"
    if kind in ("add_column", "remove_column"):
        return f"{kind} {op[2]}.{obj.name}"
    if kind in ("add_index", "remove_index", "add_constraint", "remove_constraint"):
        return f"{kind} {getattr(obj, 'name', None) or '<unnamed>'}"
    if kind.startswith("modify_"):
        return f"{kind} {op[2]}.{op[3]}"
    return kind


def _additive_problem(op: tuple[Any, ...]) -> str | None:
    """Return why a diff entry cannot be repaired additively, or None when it can."""
    kind = op[0]
    if kind == "add_table" or kind == "add_index":
        return None
    if kind == "add_column":
        column: Column = op[-1]
        if not column.nullable and column.server_default is None:
            return "new NOT NULL column without a server default"
        return None
    if kind == "add_constraint" and isinstance(op[-1], UniqueConstraint):
        return None
    return "not an additive change"


def _repair(connection: Connection, diff: list[tuple[Any, ...]]) -> None:
    ctx = MigrationContext.configure(connection)
    from alembic.operations import Operations

    ops = Operations(ctx)
    # Use the metadata tables: autogenerate detaches the indexes from the Table objects it reports.
    tables = [Base.metadata.tables[op[-1].name] for op in diff if op[0] == "add_table"]
    if tables:
        Base.metadata.create_all(bind=connection, tables=tables)  # also creates their indexes
    created = {t.name for t in tables}
    for op in diff:
        kind = op[0]
        if kind == "add_column":
            ops.add_column(op[2], op[-1]._copy())
        elif kind == "add_index":
            index: Index = op[-1]
            if index.table.name not in created:
                index.create(connection)
        elif kind == "add_constraint":
            constraint: UniqueConstraint = op[-1]
            if constraint.table.name not in created:
                ops.create_unique_constraint(constraint.name, constraint.table.name, [c.name for c in constraint.columns])


def _state(connection: Connection) -> str:
    """fresh | versioned | unversioned"""
    names = set(inspect(connection).get_table_names())
    if "alembic_version" in names:
        return "versioned"
    if names & set(Base.metadata.tables):
        return "unversioned"
    return "fresh"


def _is_current(connection: Connection) -> bool:
    head = ScriptDirectory(str(ALEMBIC_DIR / "alembic")).get_current_head()
    return MigrationContext.configure(connection).get_current_revision() == head


def _adopt(connection: Connection) -> None:
    diff = _compare(connection)
    problems = [f"{_describe(op)} ({reason})" for op in diff if (reason := _additive_problem(op))]
    if problems:
        logger.error("schema adoption refused", extra={"skillradar": {"db.drift_count": len(problems)}})
        raise MigrationRefused(
            "Database has tables but no alembic_version, and differs from the models in a non-additive way; nothing was changed. "
            "Differences: " + "; ".join(problems)
        )
    if diff:
        _repair(connection, diff)
        remaining = _compare(connection)
        if remaining:
            raise MigrationRefused("Additive repair did not reach the model schema; nothing was changed. Remaining: " + "; ".join(_describe(op) for op in remaining))
    logger.info("schema adopted", extra={"skillradar": {"db.repaired_count": len(diff)}})
    command.stamp(_alembic_config(connection), "head")


def upgrade_or_adopt(engine: Engine) -> str:
    """Bring the database to Alembic head. Returns migrated, adopted or already_current. Raises MigrationRefused."""
    lock = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        lock.execute(text("select pg_advisory_lock(:key)"), {"key": ADVISORY_LOCK_KEY})
        with engine.begin() as connection:  # one transaction: DDL is transactional in Postgres
            state = _state(connection)
            if state == "unversioned":
                _adopt(connection)
                return ADOPTED
            if state == "versioned" and _is_current(connection):
                return ALREADY_CURRENT
            command.upgrade(_alembic_config(connection), "head")
            logger.info("schema migrated")
            return MIGRATED
    finally:
        try:
            lock.execute(text("select pg_advisory_unlock(:key)"), {"key": ADVISORY_LOCK_KEY})
        finally:
            lock.close()


def check(engine: Engine) -> str:
    """Read-only: already_current, would_migrate or would_adopt. Raises MigrationRefused on non-additive drift."""
    with engine.connect() as connection:
        state = _state(connection)
        if state == "fresh":
            return "would_migrate"
        if state == "versioned":
            return ALREADY_CURRENT if _is_current(connection) else "would_migrate"
        problems = [f"{_describe(op)} ({reason})" for op in _compare(connection) if (reason := _additive_problem(op))]
        if problems:
            raise MigrationRefused("Non-additive differences: " + "; ".join(problems))
        return "would_adopt"
