from __future__ import annotations

import os
from collections.abc import Generator
from unittest.mock import Mock

import pytest
from auth_helpers import DEFAULT_USER_ID, TEST_JWT_SECRET, mint_token

os.environ.setdefault("ELASTIC_APM_ENABLED", "false")
os.environ.setdefault("DB_AUTO_MIGRATE", "false")
os.environ.setdefault(
    "DATABASE_URL",
    os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://skillradar:skillradar@localhost:5432/skillradar_test"),
)

_engine = None
_TestingSessionLocal = None


def _db_engine_and_sessionmaker():  # type: ignore[no-untyped-def]
    global _engine, _TestingSessionLocal
    if _engine is None or _TestingSessionLocal is None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session, sessionmaker

        _engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
        _TestingSessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, class_=Session)
    return _engine, _TestingSessionLocal


@pytest.fixture(scope="session")
def _database_schema() -> Generator[None, None, None]:
    import app.models  # noqa: F401  (registers every table on Base.metadata)
    from app.db.base import Base

    engine, _ = _db_engine_and_sessionmaker()
    # TODO: Switch to per-test transactional rollbacks once the API no longer commits inside route handlers.
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def _clean_database(_database_schema: None) -> Generator[None, None, None]:
    import app.models  # noqa: F401  (registers every table on Base.metadata)
    from app.db.base import Base

    engine, _ = _db_engine_and_sessionmaker()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def db_session(_clean_database: None):  # type: ignore[no-untyped-def]
    _, testing_session_local = _db_engine_and_sessionmaker()
    db = testing_session_local()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def make_user(db_session):  # type: ignore[no-untyped-def]
    import uuid

    from app.models import User

    def _make(role: str = "job_seeker", user_id: str | None = None, email: str | None = None) -> User:
        uid = user_id or str(uuid.uuid4())
        user = User(id=uid, email=email or f"{uid[:8]}@example.test", role=role, display_name="Test User")
        db_session.add(user)
        db_session.commit()
        return user

    return _make


@pytest.fixture
def jwt_settings(monkeypatch: pytest.MonkeyPatch) -> str:
    from app.core.config import settings

    monkeypatch.setattr(settings, "supabase_jwt_secret", TEST_JWT_SECRET)
    monkeypatch.setattr(settings, "supabase_jwks_url", "")
    monkeypatch.setattr(settings, "supabase_jwt_audience", "authenticated")
    monkeypatch.setattr(settings, "supabase_jwt_issuer", "")
    return TEST_JWT_SECRET


@pytest.fixture
def auth_headers(jwt_settings):  # type: ignore[no-untyped-def]
    def _headers(user, role: str | None = None) -> dict[str, str]:  # type: ignore[no-untyped-def]
        # The role is not carried in the token; it comes from the users table (make_user(role)).
        return {"Authorization": f"Bearer {mint_token(user.id, user.email)}"}

    return _headers


@pytest.fixture
def raw_client(db_session, monkeypatch: pytest.MonkeyPatch, jwt_settings) -> Generator:  # type: ignore[no-untyped-def]
    """TestClient with the real auth dependencies (only get_db is overridden)."""
    from fastapi.testclient import TestClient

    from app.db.session import get_db
    from app.main import app

    def override_get_db():  # type: ignore[no-untyped-def]
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr("app.api.routes.JobSearchIndexer", lambda: Mock(index_job=Mock(return_value=True)))
    monkeypatch.setattr("app.main.JobSearchIndexer", lambda: Mock(ensure_index=Mock(return_value=True)))
    monkeypatch.setattr("app.main.CandidateSearchService", lambda: Mock(ensure_index=Mock(return_value=True)))
    # Search routes never reach a real Elasticsearch in tests: an unreachable index makes them use the Postgres fallback.
    monkeypatch.setattr("app.api.job_search.JobSearchIndexer", lambda: Mock(read_index=Mock(side_effect=ConnectionError("es disabled in tests"))))
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _overridden_client(db_session, monkeypatch: pytest.MonkeyPatch, make_user, role: str) -> Generator:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from app.core.auth import get_current_user, require_user
    from app.db.session import get_db
    from app.main import app

    default_user = make_user(role, user_id=DEFAULT_USER_ID)

    def override_get_db():  # type: ignore[no-untyped-def]
        yield db_session

    def override_user():  # type: ignore[no-untyped-def]
        return default_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[require_user] = override_user
    monkeypatch.setattr("app.api.routes.JobSearchIndexer", lambda: Mock(index_job=Mock(return_value=True)))
    monkeypatch.setattr("app.main.JobSearchIndexer", lambda: Mock(ensure_index=Mock(return_value=True)))
    monkeypatch.setattr("app.api.job_search.JobSearchIndexer", lambda: Mock(read_index=Mock(side_effect=ConnectionError("es disabled in tests"))))
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def client(db_session, monkeypatch: pytest.MonkeyPatch, make_user) -> Generator:  # type: ignore[no-untyped-def]
    yield from _overridden_client(db_session, monkeypatch, make_user, "job_seeker")


@pytest.fixture
def admin_client(db_session, monkeypatch: pytest.MonkeyPatch, make_user) -> Generator:  # type: ignore[no-untyped-def]
    """Like `client` but the overridden user is an admin."""
    yield from _overridden_client(db_session, monkeypatch, make_user, "admin")


@pytest.fixture
def classified_job(db_session):  # type: ignore[no-untyped-def]
    from app.services.job_classification import apply_classification
    from app.models import Company, Job
    from app.services.classifier import classify_job

    company = Company(name="TestCo")
    job = Job(
        company=company,
        title="Senior Platform Engineer",
        description="Build Kubernetes, Terraform, AWS, Python and Elasticsearch platforms. Required skills include Kubernetes and AWS.",
        city="Remote",
        country="US",
        remote_policy="remote",
        seniority="Senior",
        status="open",
    )
    db_session.add_all([company, job])
    db_session.flush()
    apply_classification(db_session, job, classify_job(job.title, job.description))
    db_session.commit()
    db_session.refresh(job)
    return job


@pytest.fixture(autouse=True)
def _isolate_redis_and_rate_limit(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    """No test reaches a real Redis; insights cache and rate limiter fail open unless a test installs a fake."""
    from app.core import rate_limit

    def _unavailable():  # type: ignore[no-untyped-def]
        raise ConnectionError("redis disabled in tests")

    monkeypatch.setattr("app.services.insights_cache.get_redis_client", _unavailable)
    monkeypatch.setattr("app.core.rate_limit.get_redis_client", _unavailable)
    rate_limit.reset_in_process_counters()
    yield
    rate_limit.reset_in_process_counters()

@pytest.fixture(autouse=True)
def _reset_career_caches():  # type: ignore[no-untyped-def]
    """The career job index and per-user cache live in process, so every test starts empty."""
    from app.services import career_cache, job_role_index
    job_role_index.clear()
    career_cache.clear_cache()
    yield
    job_role_index.clear()
    career_cache.clear_cache()
