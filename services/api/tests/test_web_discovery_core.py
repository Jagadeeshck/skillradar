from __future__ import annotations
import pytest
from seeker_helpers import make_job, make_resume
from app.core.config import settings
from app.models import AgentPreferences, CompanyBoard, Skill, WebDiscoveryLog, WebDiscoverySettings
from app.services.web_discovery import discovery, queries as q
from app.services.web_discovery.provider import MockProvider, ProviderError, WebHit
class FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}
    def ping(self): return True
    def get(self, key): return self.data.get(key)
    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.data:
            return None
        self.data[key] = str(value)
        return True
    def incr(self, key):
        self.data[key] = str(int(self.data.get(key, 0)) + 1)
        return int(self.data[key])
    def incrby(self, key, n):
        self.data[key] = str(int(self.data.get(key, 0)) + n)
        return int(self.data[key])
    def decr(self, key): return self.incrby(key, -1)
    def decrby(self, key, n): return self.incrby(key, -n)
    def expire(self, key, seconds): return True
    def delete(self, key): self.data.pop(key, None)
@pytest.fixture
def redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr("app.services.web_discovery.discovery.get_redis_client", lambda: fake)
    return fake
@pytest.fixture
def provider(monkeypatch):
    mock = MockProvider()
    monkeypatch.setattr(settings, "web_search_provider", "mock")
    monkeypatch.setattr("app.api.web_discovery.get_provider", lambda: mock)
    return mock
@pytest.fixture
def seeker(client, db_session, make_user):
    from auth_helpers import DEFAULT_USER_ID
    from app.models import User
    return db_session.get(User, DEFAULT_USER_ID)
def _prep(db, user, **resume):
    db.add_all([Skill(name="Python"), Skill(name="Elasticsearch")])
    db.commit()
    make_resume(db, user, skills=("Python", "Elasticsearch", "Secret Tool"), target_roles=("Backend Engineering",), **resume)
def _opt_in(client):
    assert client.put("/jobs/web-discovery/settings", json={"enabled": True}).status_code == 200
def test_default_off_makes_no_provider_call(client, provider, redis, seeker, db_session) -> None:
    _prep(db_session, seeker)
    body = client.post("/jobs/web-discovery/search").json()
    assert body["enabled"] is False and body["reason"] == "disabled" and body["items"] == [] and provider.calls == []
def test_provider_none_returns_not_configured(client, redis, seeker, db_session, monkeypatch) -> None:
    monkeypatch.setattr(settings, "web_search_provider", "none")
    _opt_in(client)
    body = client.post("/jobs/web-discovery/search").json()
    assert body["enabled"] is True and body["provider_configured"] is False and body["reason"] == "not_configured"
def test_opt_in_search_returns_labelled_items_and_queries(client, provider, redis, seeker, db_session) -> None:
    _prep(db_session, seeker)
    _opt_in(client)
    body = client.post("/jobs/web-discovery/search").json()
    assert body["queries"] and len(body["queries"]) <= 3 and body["reason"] is None
    assert {i["kind"] for i in body["items"]} == {"ats_board", "link"}
    assert all(i["label"] == "From the wider web" for i in body["items"])
    assert not any("linkedin" in i["domain"] for i in body["items"])
    assert body["budget"]["user_used"] == 1 and body["budget"]["global_used"] == len(body["queries"])
    assert db_session.query(WebDiscoveryLog).count() == 1
def test_queries_never_contain_identifying_text(client, provider, redis, seeker, db_session) -> None:
    db_session.add_all([Skill(name="Python")])
    db_session.commit()
    resume = make_resume(db_session, seeker, skills=("Python",))
    resume.extracted_text = "Jane Quentin Doe jane.doe@example.org +44 7700 900123 Senior Engineer at Zephyrcorp Ltd, 12 Baker Street"
    resume.titles = ["Staff Engineer at Zephyrcorp"]
    db_session.commit()
    _opt_in(client)
    body = client.post("/jobs/web-discovery/search").json()
    blob = " ".join(body["queries"] + provider.calls).lower()
    for secret in ("jane", "quentin", "doe", "example.org", "7700", "zephyrcorp", "baker", "@"):
        assert secret not in blob
    assert body["queries"] == provider.calls
def test_skills_missing_from_skills_table_are_dropped(db_session, make_user) -> None:
    user = make_user("job_seeker")
    _prep(db_session, user)
    signals = q.collect_signals(db_session, user)
    assert signals["skills"] == ["python", "elasticsearch"] and "secret tool" not in " ".join(q.build_queries(db_session, user))
def test_place_is_reduced_and_unsafe_values_dropped(db_session, make_user) -> None:
    user = make_user("job_seeker")
    _prep(db_session, user)
    db_session.add(AgentPreferences(user_id=user.id, cities=["12 Baker Street, London", "jane@x.com", "Leeds"], countries=["UK"]))
    db_session.commit()
    assert q.collect_signals(db_session, user)["place"] == ["leeds"]
def test_llm_output_with_extra_token_is_rejected(db_session, make_user, monkeypatch) -> None:
    user = make_user("job_seeker")
    _prep(db_session, user)
    db_session.add(AgentPreferences(user_id=user.id, use_ai=True))
    db_session.commit()
    class Llm:
        name = "fake"
        def __init__(self, out): self.out = out
        def complete_json(self, prompt, schema): return {"queries": self.out}
    monkeypatch.setattr(q, "get_llm_provider", lambda: Llm(["backend engineering jobs at Zephyrcorp"]))
    queries = q.build_queries(db_session, user)
    assert queries and all("zephyrcorp" not in item for item in queries)
    monkeypatch.setattr(q, "get_llm_provider", lambda: Llm(["backend engineering python jobs"]))
    assert q.build_queries(db_session, user) == ["backend engineering python jobs"]
def test_llm_not_used_when_use_ai_false(db_session, make_user, monkeypatch) -> None:
    user = make_user("job_seeker")
    _prep(db_session, user)
    monkeypatch.setattr(q, "get_llm_provider", lambda: pytest.fail("llm must not be called"))
    assert q.build_queries(db_session, user)
def test_cooldown_blocks_second_search_and_cache_serves_repeat(client, provider, redis, seeker, db_session, monkeypatch) -> None:
    _prep(db_session, seeker)
    _opt_in(client)
    first = client.post("/jobs/web-discovery/search").json()
    calls = len(provider.calls)
    second = client.post("/jobs/web-discovery/search").json()
    assert second["cached"] is True and second["items"] == first["items"] and len(provider.calls) == calls
    assert second["budget"]["user_used"] == 1
    monkeypatch.setattr(settings, "web_search_cache_seconds", 0)
    third = client.post("/jobs/web-discovery/search").json()
    assert third["reason"] == "cooldown" and len(provider.calls) == calls
def test_user_daily_limit(client, provider, redis, seeker, db_session, monkeypatch) -> None:
    _prep(db_session, seeker)
    _opt_in(client)
    monkeypatch.setattr(settings, "web_search_cache_seconds", 0)
    monkeypatch.setattr(settings, "web_search_user_cooldown_seconds", 0)
    monkeypatch.setattr(settings, "web_search_user_daily_searches", 2)
    reasons = [client.post("/jobs/web-discovery/search").json()["reason"] for _ in range(3)]
    assert reasons == [None, None, "user_limit"]
def test_global_budget_exhaustion_and_rollback(client, provider, redis, seeker, db_session, monkeypatch) -> None:
    _prep(db_session, seeker)
    _opt_in(client)
    monkeypatch.setattr(settings, "web_search_daily_budget", 1)
    body = client.post("/jobs/web-discovery/search").json()
    assert body["reason"] == "budget_exhausted" and provider.calls == [] and body["items"] == []
    assert body["budget"]["global_used"] == 0 and body["budget"]["user_used"] == 0
def test_redis_failure_fails_closed(client, provider, seeker, db_session, monkeypatch) -> None:
    def broken():
        raise ConnectionError("down")
    monkeypatch.setattr("app.services.web_discovery.discovery.get_redis_client", broken)
    _prep(db_session, seeker)
    _opt_in(client)
    body = client.post("/jobs/web-discovery/search").json()
    assert body["reason"] == "unavailable" and provider.calls == [] and body["items"] == []
def test_brave_without_storage_rights_never_caches(monkeypatch) -> None:
    from app.services.web_discovery.provider import cache_seconds
    monkeypatch.setattr(settings, "web_search_provider", "brave")
    monkeypatch.setattr(settings, "web_search_provider_allows_storage", False)
    assert cache_seconds() == 0
    monkeypatch.setattr(settings, "web_search_provider_allows_storage", True)
    assert cache_seconds() == settings.web_search_cache_seconds
def test_provider_error_reason(client, redis, seeker, db_session, monkeypatch) -> None:
    class Bad:
        name = "mock"
        def search(self, query, limit): raise ProviderError("HTTP 500")
    monkeypatch.setattr(settings, "web_search_provider", "mock")
    monkeypatch.setattr("app.api.web_discovery.get_provider", lambda: Bad())
    _prep(db_session, seeker)
    _opt_in(client)
    assert client.post("/jobs/web-discovery/search").json()["reason"] == "provider_error"
def test_no_resume_gives_no_profile(client, provider, redis, seeker) -> None:
    _opt_in(client)
    assert client.post("/jobs/web-discovery/search").json()["reason"] == "no_profile"
def test_settings_default_and_toggle(client, seeker) -> None:
    assert client.get("/jobs/web-discovery/settings").json()["enabled"] is False
    _opt_in(client)
    assert client.get("/jobs/web-discovery/settings").json()["enabled"] is True
@pytest.mark.parametrize("url,expected", [
    ("https://boards.greenhouse.io/acme", ("greenhouse", "acme")),
    ("https://job-boards.greenhouse.io/acme/jobs/123", ("greenhouse", "acme")),
    ("https://jobs.lever.co/globex/abc-123", ("lever", "globex")),
    ("https://jobs.ashbyhq.com/initech", ("ashby", "initech")),
    ("https://jobs.smartrecruiters.com/Bosch", ("smartrecruiters", "Bosch")),
    ("https://apply.workable.com/umbrella/j/ABC", ("workable", "umbrella")),
    ("https://boards.greenhouse.io/embed/job_board?for=acme", None),
    ("https://boards.greenhouse.io/", None),
    ("https://jobs.lever.co/bad%20slug", None),
    ("https://evil.example/boards.greenhouse.io/acme", None),
    ("ftp://boards.greenhouse.io/acme", None),
    ("https://acme.com/careers", None),
])
def test_classify_hit(url, expected) -> None:
    got = discovery.classify_hit(url)
    assert (got and (got["provider"], got["board_id"])) == expected or (got is None and expected is None)
def test_blocked_domains_filtered() -> None:
    hits = [WebHit("a", "https://www.linkedin.com/jobs/1"), WebHit("b", "https://uk.indeed.com/x"), WebHit("c", "https://www.glassdoor.com/y"), WebHit("d", "https://www.adzuna.co.uk/z"), WebHit("e", "https://example.com/mock"), WebHit("f", "https://acme.dev/careers"), WebHit("g", "javascript:alert(1)")]
    assert [i["domain"] for i in discovery.filter_hits(hits)] == ["acme.dev"]
def test_storage_off_stores_nothing_on_creates_pending(client, provider, redis, seeker, db_session, monkeypatch) -> None:
    _prep(db_session, seeker)
    _opt_in(client)
    monkeypatch.setattr(settings, "web_search_cache_seconds", 0)
    monkeypatch.setattr(settings, "web_search_user_cooldown_seconds", 0)
    client.post("/jobs/web-discovery/search")
    assert db_session.query(CompanyBoard).count() == 0
    monkeypatch.setattr(settings, "web_search_provider_allows_storage", True)
    client.post("/jobs/web-discovery/search")
    boards = db_session.query(CompanyBoard).order_by(CompanyBoard.board_id).all()
    assert [(b.provider, b.board_id, b.enabled, b.origin, b.review_status) for b in boards] == [("greenhouse", "acme", False, "discovered", "pending"), ("lever", "globex", False, "discovered", "pending")]
    client.post("/jobs/web-discovery/search")
    assert db_session.query(CompanyBoard).count() == 2
def test_monthly_budget_blocks_and_rolls_back(client, provider, redis, seeker, db_session, monkeypatch) -> None:
    monkeypatch.setattr(settings, "web_search_monthly_budget", 2)
    monkeypatch.setattr(settings, "web_search_user_cooldown_seconds", 0)
    assert discovery.reserve(seeker.id, 2, "brave") is None
    assert discovery.reserve(seeker.id, 1, "brave") == "monthly_budget_exhausted"
    keys = discovery._keys(seeker.id)
    assert int(redis.data[keys["month"]]) == 2 and int(redis.data[keys["global"]]) == 2 and int(redis.data[keys["user"]]) == 1
    assert discovery.reserve(seeker.id, 5, "own") is None  # own discovery is free: no global or monthly budget
    assert int(redis.data[keys["global"]]) == 2 and int(redis.data[keys["month"]]) == 2
def test_429_sets_backoff_and_blocks_next_search(client, redis, seeker, db_session, monkeypatch) -> None:
    from app.services.web_discovery.provider import ProviderRateLimited
    class Limited:
        name = "brave"
        def search(self, query, limit):
            raise ProviderRateLimited(30)
    monkeypatch.setattr(settings, "web_search_user_cooldown_seconds", 0)
    out = discovery.run_search(db_session, seeker, Limited(), ["a jobs", "b jobs"])
    assert out.reason == "provider_error" and discovery._keys(seeker.id)["backoff"] in redis.data
    assert discovery.reserve(seeker.id, 1) == "provider_backoff"
