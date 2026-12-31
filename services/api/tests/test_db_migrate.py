from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Generator

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.engine import make_url

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base
from app.db.migrate import ADOPTED, ALREADY_CURRENT, ALEMBIC_DIR, MIGRATED, MigrationRefused, _compare, check, upgrade_or_adopt

SERVER_URL = os.environ["DATABASE_URL"]
HEAD = ScriptDirectory(str(ALEMBIC_DIR / "alembic")).get_current_head()


@pytest.fixture
def scratch_engine() -> Generator[Callable[[], Engine], None, None]:
    admin = create_engine(SERVER_URL, isolation_level="AUTOCOMMIT")
    created: list[tuple[str, Engine]] = []

    def _make() -> Engine:
        name = f"skr_mig_{uuid.uuid4().hex[:10]}"
        with admin.connect() as conn:
            conn.execute(text(f'create database "{name}"'))
        engine = create_engine(make_url(SERVER_URL).set(database=name))
        created.append((name, engine))
        return engine

    yield _make
    for name, engine in created:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'drop database if exists "{name}" with (force)'))
    admin.dispose()


def _version(engine: Engine) -> str | None:
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def _columns(engine: Engine, table: str) -> set[str]:
    return {c["name"] for c in inspect(engine).get_columns(table)}


def test_fresh_database_reaches_head(scratch_engine: Callable[[], Engine]) -> None:
    engine = scratch_engine()
    assert check(engine) == "would_migrate"
    assert upgrade_or_adopt(engine) == MIGRATED
    assert _version(engine) == HEAD
    assert upgrade_or_adopt(engine) == ALREADY_CURRENT


def test_create_all_database_is_adopted_and_second_run_is_noop(scratch_engine: Callable[[], Engine]) -> None:
    engine = scratch_engine()
    Base.metadata.create_all(bind=engine)
    assert _version(engine) is None
    assert check(engine) == "would_adopt"
    assert upgrade_or_adopt(engine) == ADOPTED
    assert _version(engine) == HEAD
    assert upgrade_or_adopt(engine) == ALREADY_CURRENT
    with engine.connect() as conn:  # a later `alembic upgrade head` must not hit "relation already exists"
        from app.db.migrate import _alembic_config

        command.upgrade(_alembic_config(conn), "head")


def test_missing_notification_columns_are_repaired(scratch_engine: Callable[[], Engine]) -> None:
    engine = scratch_engine()
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("drop index uq_notifications_user_dedupe_key"))
        conn.execute(text("alter table notifications drop column dedupe_key, drop column link"))
    assert upgrade_or_adopt(engine) == ADOPTED
    assert {"dedupe_key", "link"} <= _columns(engine, "notifications")
    assert any(i["name"] == "uq_notifications_user_dedupe_key" for i in inspect(engine).get_indexes("notifications"))
    assert _version(engine) == HEAD


def test_missing_table_is_repaired(scratch_engine: Callable[[], Engine]) -> None:
    engine = scratch_engine()
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("drop table push_outbox"))
    assert upgrade_or_adopt(engine) == ADOPTED
    assert "push_outbox" in inspect(engine).get_table_names()


@pytest.mark.parametrize(
    "ddl",
    [
        "alter table users alter column email type text",
        "alter table users add column extra_required text not null default 'x'; alter table users alter column extra_required drop default",
    ],
)
def test_non_additive_drift_is_refused_and_unchanged(scratch_engine: Callable[[], Engine], ddl: str) -> None:
    engine = scratch_engine()
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        for statement in ddl.split(";"):
            conn.execute(text(statement))
        conn.execute(text("alter table notifications drop column link"))  # additive drift must stay unrepaired too
    before = _columns(engine, "notifications")
    with pytest.raises(MigrationRefused):
        upgrade_or_adopt(engine)
    assert _version(engine) is None
    assert _columns(engine, "notifications") == before
    with pytest.raises(MigrationRefused):
        check(engine)


def test_versioned_database_at_older_revision_is_upgraded(scratch_engine: Callable[[], Engine]) -> None:
    from app.db.migrate import _alembic_config

    engine = scratch_engine()
    with engine.begin() as conn:
        command.upgrade(_alembic_config(conn), "0012_extension_auth")
    assert _version(engine) == "0012_extension_auth"
    assert check(engine) == "would_migrate"
    assert upgrade_or_adopt(engine) == MIGRATED
    assert _version(engine) == HEAD


def test_models_match_migrations_after_upgrade_head(scratch_engine: Callable[[], Engine]) -> None:
    engine = scratch_engine()
    upgrade_or_adopt(engine)
    with engine.connect() as conn:
        diff = _compare(conn)
    assert diff == [], f"models and migrations drift: {diff}"


def test_migrations_up_down_up(scratch_engine: Callable[[], Engine]) -> None:
    from app.db.migrate import _alembic_config

    engine = scratch_engine()
    for target, step in (("head", command.upgrade), ("0003_users_and_roles", command.downgrade), ("head", command.upgrade)):
        with engine.begin() as conn:
            step(_alembic_config(conn), target)
    assert _version(engine) == HEAD
def test_0014_backfills_nulls_before_not_null(scratch_engine: Callable[[], Engine]) -> None:
    from app.db.migrate import _alembic_config
    engine = scratch_engine()
    with engine.begin() as conn:
        command.upgrade(_alembic_config(conn), "0013_companies_reviews")
        conn.execute(text("insert into ingestion_runs (source, status) values ('x', 'done')"))
        conn.execute(text("insert into companies (name) values ('Acme')"))
        conn.execute(text("update companies set created_at = null, updated_at = null"))
    with engine.begin() as conn:
        command.upgrade(_alembic_config(conn), "head")
    with engine.connect() as conn:
        assert conn.execute(text("select jobs_found, jobs_created, jobs_updated from ingestion_runs")).one() == (0, 0, 0)
        assert conn.execute(text("select count(*) from companies where created_at is null or updated_at is null")).scalar() == 0
def test_create_all_database_stamped_at_0013_upgrades(scratch_engine: Callable[[], Engine]) -> None:
    """The user's real database: built by create_all, stamped 0013. 0014 must not fail on objects that already exist."""
    from app.db.migrate import _alembic_config
    engine = scratch_engine()
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        command.stamp(_alembic_config(conn), "0013_companies_reviews")
    assert upgrade_or_adopt(engine) == MIGRATED
    assert _version(engine) == HEAD
    with engine.connect() as conn:
        assert _compare(conn) == []
def test_0019_marks_each_users_newest_resume_primary(scratch_engine: Callable[[], Engine]) -> None:
    from app.db.migrate import _alembic_config
    engine = scratch_engine()
    with engine.begin() as conn:
        command.upgrade(_alembic_config(conn), "0018_career_role_preferences")
        for uid in ("u1", "u2"):
            conn.execute(text("insert into users (id, email, role) values (:id, :email, 'job_seeker')"), {"id": uid, "email": f"{uid}@example.test"})
        for uid, stamp in (("u1", "2026-01-01"), ("u1", "2026-02-01"), ("u2", "2026-03-01")):
            conn.execute(text("insert into resume_profiles (owner_user_id, created_at, target_roles, extracted_skills) values (:u, :t, '[]', '[]')"), {"u": uid, "t": stamp})
        conn.execute(text("insert into resume_profiles (owner_user_id, created_at, target_roles, extracted_skills) values (null, '2026-04-01', '[]', '[]')"))
    assert upgrade_or_adopt(engine) == MIGRATED
    with engine.connect() as conn:
        rows = conn.execute(text("select owner_user_id, created_at::date::text, is_primary from resume_profiles order by id")).all()
        assert rows == [("u1", "2026-01-01", False), ("u1", "2026-02-01", True), ("u2", "2026-03-01", True), (None, "2026-04-01", False)]
        assert conn.execute(text("select count(*) from resume_profiles where updated_at is null")).scalar() == 0
    assert {"label", "is_primary", "updated_at", "file_checks"} <= _columns(engine, "resume_profiles")
    with engine.connect() as conn:
        assert _compare(conn) == []
def test_0019_is_idempotent_on_a_create_all_database_stamped_at_0018(scratch_engine: Callable[[], Engine]) -> None:
    from app.db.migrate import _alembic_config
    engine = scratch_engine()
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        command.stamp(_alembic_config(conn), "0018_career_role_preferences")
    assert upgrade_or_adopt(engine) == MIGRATED
    assert _version(engine) == HEAD
    with engine.connect() as conn:
        assert _compare(conn) == []
