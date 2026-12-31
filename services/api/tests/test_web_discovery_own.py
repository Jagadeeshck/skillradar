"""Own (free) discovery. All HTTP is mocked; nothing here touches the network."""
from __future__ import annotations
import json
import httpx
import pytest
from app.core.config import settings
from app.models import CompanyBoard
from app.services.logo_fetch import SafeFetcher
from app.services.web_discovery import own_discovery as own
from app.services.web_discovery.provider import OwnProvider, get_provider, is_metered, provider_configured


def test_board_from_url_variants() -> None:
    assert own.board_from_url("https://boards.greenhouse.io/embed/job_board?for=acme&b=x") == ("greenhouse", "acme")
    assert own.board_from_url("https://boards-api.greenhouse.io/v1/boards/acme/jobs") == ("greenhouse", "acme")
    assert own.board_from_url("https://api.lever.co/v0/postings/globex?mode=json") == ("lever", "globex")
    assert own.board_from_url("https://api.ashbyhq.com/posting-api/job-board/initech") == ("ashby", "initech")
    assert own.board_from_url("https://careers.smartrecruiters.com/Umbrella") == ("smartrecruiters", "Umbrella")
    assert own.board_from_url("https://apply.workable.com/hooli/j/123") == ("workable", "hooli")
    assert own.board_from_url("https://jobs.lever.co/") is None
    assert own.board_from_url("https://www.linkedin.com/company/acme") is None


def test_boards_and_career_links_in_html() -> None:
    html = '<a href="/careers">Careers</a><a href="https://other.test/jobs">x</a><script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script><a href="https://jobs.lever.co/acme-eu/abc">Role</a>'
    assert own.boards_in_html("https://www.acme.test/", html) == {("lever", "acme-eu")}
    assert own.career_links("https://www.acme.test/", html) == ["https://www.acme.test/careers"]
    assert own.boards_in_html("https://x.test", '<iframe src="https://boards.greenhouse.io/embed/job_board?for=acme"></iframe>') == {("greenhouse", "acme")}


def test_slug_candidates() -> None:
    assert own.slug_candidates("Acme Widgets Ltd") == ["acmewidgets", "acme-widgets", "acme"]
    assert own.slug_candidates("Monzo") == ["monzo"]
    assert own.slug_candidates("Ltd") == []


def _fetcher(routes: dict[str, httpx.Response]) -> SafeFetcher:
    seen: list[str] = []
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        assert request.headers["User-Agent"] == "SkillRadar-ingest/1.0"
        return routes.get(str(request.url), httpx.Response(404))
    fetcher = SafeFetcher(client=httpx.Client(transport=httpx.MockTransport(handler)), resolver=lambda host: ["93.184.216.34"], sleep=lambda s: None, user_agent=own.USER_AGENT)
    fetcher.seen = seen  # type: ignore[attr-defined]
    return fetcher


def test_homepage_follows_careers_link_and_respects_robots() -> None:
    html = {"content-type": "text/html"}
    fetcher = _fetcher({
        "https://acme.test/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /private\n"),
        "https://acme.test/": httpx.Response(200, headers=html, text='<a href="/careers">Careers</a><a href="/private/jobs">p</a>'),
        "https://acme.test/careers": httpx.Response(200, headers=html, text='<a href="https://jobs.ashbyhq.com/acme">Open roles</a>'),
    })
    assert own.homepage_boards(fetcher, "https://acme.test/") == {("ashby", "acme")}
    assert "https://acme.test/private/jobs" not in fetcher.seen  # type: ignore[attr-defined]
    blocked = _fetcher({"https://acme.test/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /\n")})
    assert own.homepage_boards(blocked, "https://acme.test/") == set()
    assert blocked.seen == ["https://acme.test/robots.txt"]  # type: ignore[attr-defined]


def test_common_crawl_parses_cdx_lines() -> None:
    asked: list[dict] = []
    def text(url, params):
        asked.append(params)
        if params["url"].startswith("jobs.lever.co"):
            return "\n".join([json.dumps({"url": "https://jobs.lever.co/globex/123"}), json.dumps({"url": "https://jobs.lever.co/globex"}), "not json"])
        return ""
    out = own.common_crawl_boards(50, fetch_text=text, fetch_json=lambda url: [{"id": "CC-MAIN-2026-51", "cdx-api": "https://index.commoncrawl.org/CC-MAIN-2026-51-index"}])
    assert out == [("lever", "globex", "CC-MAIN-2026-51")]
    assert len(asked) == len(own.CC_HOSTS) and all(p["limit"] == 50 and p["output"] == "json" for p in asked)


def test_wikidata_seeds_filters_rows() -> None:
    payload = {"results": {"bindings": [
        {"itemLabel": {"value": "Acme"}, "website": {"value": "https://acme.test"}},
        {"itemLabel": {"value": "Q123"}, "website": {"value": "https://q.test"}},
        {"itemLabel": {"value": "Plain"}, "website": {"value": "http://plain.test"}},
    ]}}
    assert own.wikidata_seeds(10, fetch_json=lambda url, params: payload) == [("Acme", "https://acme.test")]


def test_validate_registers_only_public_and_caps_probes(db_session) -> None:
    db_session.add(CompanyBoard(provider="lever", board_id="known", company_name="Known", enabled=True))
    db_session.commit()
    probes: list[tuple[str, str]] = []
    def probe(provider, board_id):
        probes.append((provider, board_id))
        return ("public", 7) if board_id == "good" else ("empty", 0)
    candidates = [own.Candidate("lever", "known", "Known", "seed"), own.Candidate("greenhouse", "good", "Good Co", "common_crawl:CC-1"), own.Candidate("ashby", "bad", "Bad", "slug_guess (seed:registry)"), own.Candidate("ashby", "late", "Late", "slug_guess")]
    report = own.validate_and_register(db_session, candidates, max_probes=2, probe=probe)
    assert probes == [("greenhouse", "good"), ("ashby", "bad")]
    assert (report.skipped_existing, report.probed, report.registered, report.not_public) == (1, 2, 1, 1)
    row = db_session.query(CompanyBoard).filter_by(board_id="good").one()
    assert (row.enabled, row.origin, row.review_status, row.last_job_count) == (False, "discovered", "pending", 7)
    assert "common_crawl:CC-1" in row.notes


def test_validate_dry_run_saves_nothing(db_session) -> None:
    report = own.validate_and_register(db_session, [own.Candidate("lever", "x1", "X", "seed")], probe=lambda p, b: ("public", 1), dry_run=True)
    assert report.registered == 1 and db_session.query(CompanyBoard).count() == 0


def test_own_provider_lists_validated_discovered_boards(db_session) -> None:
    db_session.add_all([
        CompanyBoard(provider="lever", board_id="globex", company_name="Globex", enabled=False, origin="discovered", review_status="pending", last_status="public", last_job_count=3),
        CompanyBoard(provider="ashby", board_id="gone", company_name="Gone", enabled=False, origin="discovered", review_status="rejected", last_status="public", last_job_count=9),
        CompanyBoard(provider="greenhouse", board_id="monzo", company_name="Monzo", enabled=True),
    ])
    db_session.commit()
    provider = OwnProvider()
    provider.db = db_session
    hits = provider.search("backend engineer jobs london", 10)
    assert [h.url for h in hits] == ["https://jobs.lever.co/globex"]


def test_own_is_default_free_and_configured(monkeypatch) -> None:
    assert type(settings)().web_search_provider == "own"
    monkeypatch.setattr(settings, "web_search_provider", "own")
    got = get_provider()
    assert got is not None and got.name == "own" and provider_configured() is True
    assert is_metered("own") is False and is_metered("brave") is True


def test_own_provider_without_session_raises() -> None:
    from app.services.web_discovery.provider import ProviderError
    with pytest.raises(ProviderError):
        OwnProvider().search("q", 1)
