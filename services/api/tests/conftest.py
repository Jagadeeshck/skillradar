from __future__ import annotations

import os
from collections.abc import Generator
from unittest.mock import Mock

import pytest

os.environ.setdefault("ELASTIC_APM_ENABLED", "false")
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
    from app.db.base import Base

    engine, _ = _db_engine_and_sessionmaker()
    # TODO: Switch to per-test transactional rollbacks once the API no longer commits inside route handlers.
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def _clean_database(_database_schema: None) -> Generator[None, None, None]:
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
def client(db_session, monkeypatch: pytest.MonkeyPatch) -> Generator:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from app.db.session import get_db
    from app.main import app

    def override_get_db():  # type: ignore[no-untyped-def]
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr("app.api.routes.JobSearchIndexer", lambda: Mock(index_job=Mock(return_value=True)))
    monkeypatch.setattr("app.main.JobSearchIndexer", lambda: Mock(ensure_index=Mock(return_value=True)))
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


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
