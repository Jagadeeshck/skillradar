from __future__ import annotations

from datetime import date

import pytest

from app.services import insights, insights_cache
from insights_helpers import FakeRedis, salaried, seed_job

ENDPOINTS = ["overview", "trends/skills", "trends/roles", "hot-jobs", "salaries", "top-companies", "remote-jobs", "contract-jobs"]


@pytest.fixture
def fake_redis(monkeypatch: pytest.MonkeyPatch) -> FakeRedis:
    fake = FakeRedis()
    monkeypatch.setattr("app.services.insights_cache.get_redis_client", lambda: fake)
    monkeypatch.setattr("app.core.rate_limit.get_redis_client", lambda: fake)
    return fake


@pytest.mark.parametrize("path", ENDPOINTS)
def test_anonymous_access_returns_200(raw_client, path) -> None:  # type: ignore[no-untyped-def]
    response = raw_client.get(f"/insights/{path}")
    assert response.status_code == 200
    assert "data_status" in response.json()


def test_responses_carry_cache_control_and_no_user_data(raw_client, db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    make_user("job_seeker", email="private@example.test")
    seed_job(db_session, skills=["Python"], work_mode="remote", posted_date=date.today(), **salaried(60000))
    bodies = []
    for path in ENDPOINTS:
        response = raw_client.get(f"/insights/{path}")
        assert response.headers["cache-control"] == "public, max-age=60, s-maxage=300"
        bodies.append(response.text)
    assert "private@example.test" not in "".join(bodies)
    assert "Acme" in bodies[3]


@pytest.mark.parametrize(
    "query",
    [
        "overview?region=us",
        "overview?country=US",
        "overview?country=ZZZ",
        "trends/skills?window_days=45",
        "trends/skills?window_days=abc",
        "trends/skills?limit=0",
        "hot-jobs?limit=26",
        "salaries?group_by=company",
        "salaries?role=Astronaut",
        "salaries?skill=Cobol",
        "salaries?employment_type=bogus",
    ],
)
def test_unknown_or_unbounded_params_422(raw_client, query) -> None:  # type: ignore[no-untyped-def]
    assert raw_client.get(f"/insights/{query}").status_code == 422


def test_valid_params_accepted(raw_client) -> None:  # type: ignore[no-untyped-def]
    assert raw_client.get("/insights/salaries?group_by=skill&skill=Python&role=Data%20Engineering&region=eu&country=de&limit=25").status_code == 200
    assert raw_client.get("/insights/trends/roles?window_days=90&region=uk").status_code == 200


def test_cache_hit_avoids_database(raw_client, db_session, fake_redis, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session, skills=["Python"])
    first = raw_client.get("/insights/overview?region=uk")
    assert first.json()["open_jobs"] == 1
    assert any(key.startswith("skillradar:insights:v2.0:overview:") for key in fake_redis.store)
    key = next(k for k in fake_redis.store if ":overview:" in k)
    assert fake_redis.ttls[key] == 600

    def boom(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("database was queried on a cache hit")

    monkeypatch.setattr(insights, "overview", boom)
    second = raw_client.get("/insights/overview?region=uk")
    assert second.status_code == 200 and second.json() == first.json()


def test_ttl_per_endpoint(raw_client, fake_redis) -> None:  # type: ignore[no-untyped-def]
    for path in ("top-companies", "trends/skills", "salaries", "hot-jobs"):
        raw_client.get(f"/insights/{path}")
    ttls = {key.split(":")[3]: ttl for key, ttl in fake_redis.ttls.items() if key.startswith("skillradar:insights:") and key.count(":") >= 4}
    assert ttls == {"top-companies": 1800, "trends-skills": 3600, "salaries": 3600, "hot-jobs": 600}


def test_version_bump_refreshes(raw_client, db_session, fake_redis) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session)
    assert raw_client.get("/insights/overview").json()["open_jobs"] == 1
    seed_job(db_session, title="Second")
    assert raw_client.get("/insights/overview").json()["open_jobs"] == 1  # stale until bump
    insights_cache.bump_version()
    assert raw_client.get("/insights/overview").json()["open_jobs"] == 2


def test_ingestion_bumps_version(fake_redis) -> None:  # type: ignore[no-untyped-def]
    from app.services.ingestion.service import bump_insights_version

    bump_insights_version()
    assert fake_redis.store[insights_cache.VERSION_KEY] == "1"


def test_redis_down_still_serves(raw_client, db_session) -> None:  # type: ignore[no-untyped-def]
    seed_job(db_session)
    response = raw_client.get("/insights/overview")  # autouse fixture makes Redis raise
    assert response.status_code == 200 and response.json()["open_jobs"] == 1
    insights_cache.bump_version()  # must not raise


def test_old_shape_cached_overview_is_not_served(raw_client, db_session, fake_redis) -> None:  # type: ignore[no-untyped-def]
    from app.services.insights_cache import cache_key, params_digest  # noqa: F401

    raw_client.get("/insights/overview")
    new_keys = [k for k in fake_redis.store if k.startswith("skillradar:insights:v2.0:overview:")]
    assert new_keys
    # An entry written by pre-v2 code lives under the old "0" version token and must be ignored.
    old_key = new_keys[0].replace("v2.0", "0")
    fake_redis.store[old_key] = '{"total_open_jobs": 1}'
    response = raw_client.get("/insights/overview")
    assert response.status_code == 200
    assert "remote_share" in response.json()
