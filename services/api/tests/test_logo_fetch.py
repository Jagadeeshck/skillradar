"""Logo fetching: all HTTP is mocked (httpx.MockTransport) and every image and page is synthetic."""
from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from PIL import Image

from app.models import Company, CompanyLogo
from app.services import logo_fetch
from app.services.logo_fetch import BlockedAddress, LogoError, SafeFetcher, backfill_logos, find_logo, is_due, is_public_address

PUBLIC = "93.184.216.34"


def png(size: tuple[int, int], colour: str = "#6366F1") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format="PNG")
    return out.getvalue()


def ico() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 64), "#06B6D4").save(out, format="ICO", sizes=[(64, 64)])
    return out.getvalue()


def make_fetcher(routes: dict[str, httpx.Response | Exception | list], hosts: dict[str, str] | None = None, calls: list | None = None) -> SafeFetcher:
    """routes maps a full URL to a response (or exception, or a list consumed one per request)."""
    seen = calls if calls is not None else []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        assert request.headers["user-agent"] == "SkillRadar-logo-fetch/1.0"
        route = routes.get(str(request.url), httpx.Response(404))
        if isinstance(route, list):
            route = route.pop(0) if len(route) > 1 else route[0]
        if isinstance(route, Exception):
            raise route
        return route

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    table = hosts or {}
    return SafeFetcher(client=client, resolver=lambda host: [table.get(host, PUBLIC)], sleep=lambda _s: None, min_interval=0)


def html(body: str) -> httpx.Response:
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=f"<html><head>{body}</head></html>")


def image(data: bytes, content_type: str = "image/png") -> httpx.Response:
    return httpx.Response(200, headers={"content-type": content_type}, content=data)


# ---- SSRF -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.9", "169.254.169.254", "0.0.0.0", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1", "100.64.0.1", "224.0.0.1"])
def test_non_public_addresses_are_refused(address):
    assert is_public_address(address) is False


def test_public_address_is_allowed():
    assert is_public_address(PUBLIC) is True


@pytest.mark.parametrize("url", ["http://127.0.0.1/logo.png", "http://[::1]/", "http://169.254.169.254/latest/meta-data", "http://10.1.2.3/"])
def test_ip_literals_to_private_ranges_never_reach_the_network(url):
    calls: list[str] = []
    fetcher = make_fetcher({}, calls=calls)
    with pytest.raises(BlockedAddress):
        fetcher.get(url, 1000)
    assert calls == []


def test_hostname_resolving_to_private_address_is_refused():
    calls: list[str] = []
    fetcher = make_fetcher({}, hosts={"intranet.example": "10.0.0.8"}, calls=calls)
    with pytest.raises(BlockedAddress):
        fetcher.get("https://intranet.example/favicon.ico", 1000)
    assert calls == []


def test_any_private_answer_among_several_blocks_the_host():
    fetcher = make_fetcher({})
    fetcher.resolver = lambda _host: [PUBLIC, "127.0.0.1"]
    with pytest.raises(BlockedAddress):
        fetcher.get("https://mixed.example/", 1000)


def test_redirect_to_loopback_is_blocked_and_not_followed():
    calls: list[str] = []
    fetcher = make_fetcher({"https://acme.example/": httpx.Response(302, headers={"location": "http://localhost/admin"})}, hosts={"localhost": "127.0.0.1"}, calls=calls)
    with pytest.raises(BlockedAddress):
        fetcher.get("https://acme.example/", 1000)
    assert calls == ["https://acme.example/"]


def test_redirect_to_link_local_literal_is_blocked():
    fetcher = make_fetcher({"https://acme.example/": httpx.Response(301, headers={"location": "http://169.254.169.254/"})})
    with pytest.raises(BlockedAddress):
        fetcher.get("https://acme.example/", 1000)


@pytest.mark.parametrize("url", ["ftp://acme.example/x", "file:///etc/passwd", "https://user:pw@acme.example/", "https://acme.example:8080/", "gopher://acme.example/"])
def test_unsupported_urls_are_refused(url):
    with pytest.raises(LogoError):
        make_fetcher({}).check_url(url)


def test_redirect_chain_is_limited_and_public_redirects_are_followed():
    routes = {"https://a.example/": httpx.Response(302, headers={"location": "https://b.example/final.png"}), "https://b.example/final.png": image(png((64, 64)))}
    assert make_fetcher(routes).get("https://a.example/", 100_000).url == "https://b.example/final.png"
    loop = {"https://a.example/": httpx.Response(302, headers={"location": "/"})}
    with pytest.raises(LogoError, match="too many redirects"):
        make_fetcher(loop).get("https://a.example/", 1000)


# ---- politeness and limits -----------------------------------------------------------------------------------


def test_response_over_the_size_limit_is_rejected():
    fetcher = make_fetcher({"https://a.example/big": image(b"x" * 5000)})
    with pytest.raises(LogoError, match="too large"):
        fetcher.get("https://a.example/big", 1000)


def test_server_errors_are_retried_with_backoff_then_succeed():
    sleeps: list[float] = []
    routes = {"https://a.example/x": [httpx.Response(503), httpx.Response(503), image(png((64, 64)))]}
    fetcher = make_fetcher(routes)
    fetcher.sleep = sleeps.append
    assert fetcher.get("https://a.example/x", 100_000).body
    assert sleeps == [1.0, 2.0]


def test_timeouts_give_up_after_the_retry_budget():
    calls: list[str] = []
    fetcher = make_fetcher({"https://a.example/x": httpx.ReadTimeout("slow")}, calls=calls)
    with pytest.raises(LogoError, match="network error"):
        fetcher.get("https://a.example/x", 1000)
    assert len(calls) == 3


def test_large_html_is_truncated_not_rejected_so_head_icons_are_still_found():
    filler = "<!-- " + "x" * (logo_fetch.MAX_HTML_BYTES + 10) + " -->"
    page = httpx.Response(200, headers={"content-type": "text/html"}, text='<html><head><link rel="apple-touch-icon" href="/a.png"></head>' + filler)
    routes = {"https://big.example/robots.txt": httpx.Response(404), "https://big.example": page, "https://big.example/a.png": image(png((180, 180)))}
    assert find_logo("https://big.example", make_fetcher(routes))[1] == "https://big.example/a.png"


def test_requests_to_one_host_are_spaced():
    now = [100.0]
    waits: list[float] = []

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        now[0] += seconds

    fetcher = make_fetcher({"https://a.example/x": image(png((64, 64)))})
    fetcher.min_interval, fetcher.sleep, fetcher.clock = 2.0, sleep, lambda: now[0]
    fetcher.get("https://a.example/x", 100_000)
    fetcher.get("https://a.example/x", 100_000)
    assert waits == [2.0]


def test_robots_disallow_stops_the_fetch_with_no_favicon_fallback():
    calls: list[str] = []
    routes = {
        "https://acme.example/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /"),
        "https://acme.example/favicon.ico": image(ico(), "image/x-icon"),
    }
    with pytest.raises(LogoError):
        find_logo("acme.example", make_fetcher(routes, calls=calls))
    assert calls == ["https://acme.example/robots.txt"]


def test_robots_is_checked_for_icons_on_another_host():
    calls: list[str] = []
    routes = {
        "https://acme.example/robots.txt": httpx.Response(404),
        "https://acme.example": html('<link rel="apple-touch-icon" href="https://cdn.example/a.png">'),
        "https://cdn.example/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /"),
        "https://cdn.example/a.png": image(png((180, 180))),
        "https://acme.example/favicon.ico": image(ico(), "image/x-icon"),
    }
    _, source, _ = find_logo("acme.example", make_fetcher(routes, calls=calls))
    assert "https://cdn.example/a.png" not in calls
    assert source == "https://acme.example/favicon.ico"


def test_robots_is_checked_for_the_origin_a_page_redirects_to():
    calls: list[str] = []
    routes = {
        "https://acme.example/robots.txt": httpx.Response(404),
        "https://acme.example": httpx.Response(301, headers={"location": "https://other.example/"}),
        "https://other.example/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /"),
        "https://other.example/": html('<link rel="apple-touch-icon" href="/a.png">'),
        "https://other.example/a.png": image(png((180, 180))),
        "https://acme.example/favicon.ico": image(ico(), "image/x-icon"),
    }
    _, source, _ = find_logo("acme.example", make_fetcher(routes, calls=calls))
    assert "https://other.example/a.png" not in calls
    assert source == "https://acme.example/favicon.ico"


def test_robots_server_error_means_the_page_is_not_crawled():
    calls: list[str] = []
    routes = {"https://acme.example/robots.txt": httpx.Response(500), "https://acme.example/favicon.ico": image(ico(), "image/x-icon")}
    with pytest.raises(LogoError):
        find_logo("https://acme.example", make_fetcher(routes, calls=calls))
    assert set(calls) == {"https://acme.example/robots.txt"}


# ---- choosing and sanitising the image -----------------------------------------------------------------------


def test_prefers_the_largest_square_icon_over_a_wide_og_image():
    page = html(
        '<link rel="icon" sizes="32x32" href="/f32.png">'
        '<link rel="apple-touch-icon" sizes="180x180" href="/a180.png">'
        '<meta property="og:image" content="/banner.png">'
    )
    routes = {
        "https://acme.example/robots.txt": httpx.Response(404),
        "https://acme.example": page,
        "https://acme.example/a180.png": image(png((180, 180), "#ff0000")),
        "https://acme.example/f32.png": image(png((32, 32))),
        "https://acme.example/banner.png": image(png((1200, 630))),
    }
    data, source, width = find_logo("https://acme.example", make_fetcher(routes))
    assert source == "https://acme.example/a180.png"
    assert width == 128
    out = Image.open(io.BytesIO(data))
    assert out.format == "PNG" and out.size == (128, 128)


def test_wide_og_image_is_centred_on_a_square_when_it_is_all_there_is():
    routes = {"https://acme.example/robots.txt": httpx.Response(404), "https://acme.example": html('<meta property="og:image" content="https://acme.example/og.png">'), "https://acme.example/og.png": image(png((400, 200)))}
    data, _, _ = find_logo("https://acme.example", make_fetcher(routes))
    out = Image.open(io.BytesIO(data))
    assert out.size == (128, 128)
    assert out.getpixel((64, 2))[3] == 0  # transparent padding above the banner


def test_svg_is_rejected_by_content_type_and_by_content():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    for content_type in ("image/svg+xml", "image/png"):
        with pytest.raises(LogoError):
            logo_fetch.decode_logo(content_type, svg)
    with pytest.raises(LogoError):
        logo_fetch.decode_logo("image/png", b"<?xml version='1.0'?><svg></svg>")


def test_html_pretending_to_be_an_image_and_tiny_images_are_rejected():
    with pytest.raises(LogoError):
        logo_fetch.decode_logo("image/png", b"<html>not an image</html>")
    with pytest.raises(LogoError, match="too small"):
        logo_fetch.decode_logo("image/png", png((16, 16)))


def test_no_logo_found_raises():
    routes = {"https://acme.example/robots.txt": httpx.Response(404), "https://acme.example": html("<title>x</title>")}
    with pytest.raises(LogoError, match="no usable logo"):
        find_logo("https://acme.example", make_fetcher(routes))


def test_private_website_is_refused_before_any_request():
    calls: list[str] = []
    with pytest.raises(BlockedAddress):
        find_logo("http://192.168.0.10/", make_fetcher({}, calls=calls))
    assert calls == []


# ---- persistence and backoff --------------------------------------------------------------------------------------


def good_routes(host: str) -> dict:
    return {f"https://{host}/robots.txt": httpx.Response(404), f"https://{host}": html('<link rel="apple-touch-icon" href="/a.png">'), f"https://{host}/a.png": image(png((180, 180)))}


def test_backfill_stores_logo_marks_status_and_skips_companies_without_website(db_session):
    db_session.add_all([Company(name="Acme Synthetic", website="https://acme.example"), Company(name="No Site Ltd"), Company(name="Broken Co", website="https://broken.example")])
    db_session.commit()
    routes = {**good_routes("acme.example"), "https://broken.example/robots.txt": httpx.Response(404), "https://broken.example": html("<p>nothing</p>")}
    counts = backfill_logos(db_session, limit=10, fetcher=make_fetcher(routes))
    assert counts == {"checked": 2, "ok": 1, "failed": 1, "skipped": 1}
    acme, nosite, broken = (db_session.query(Company).filter_by(name=n).one() for n in ("Acme Synthetic", "No Site Ltd", "Broken Co"))
    assert acme.logo_status == "ok" and acme.logo_url == f"/companies/{acme.id}/logo?v={acme.logo_url.split('=')[1]}"
    assert db_session.get(CompanyLogo, acme.id).content_type == "image/png"
    assert nosite.logo_status == "skipped" and nosite.logo_url is None
    assert broken.logo_status == "failed" and broken.logo_attempts == 1 and broken.logo_attempted_at is not None


def test_failures_back_off_and_are_not_retried_early(db_session):
    now = datetime(2026, 7, 15, tzinfo=UTC)
    db_session.add(Company(name="Flaky", website="https://flaky.example"))
    db_session.commit()
    calls: list[str] = []
    routes = {"https://flaky.example/robots.txt": httpx.Response(500)}
    assert backfill_logos(db_session, fetcher=make_fetcher(routes, calls=calls), now=now)["failed"] == 1
    first_calls = len(calls)
    assert backfill_logos(db_session, fetcher=make_fetcher(routes, calls=calls), now=now + timedelta(hours=12))["checked"] == 0
    assert len(calls) == first_calls
    assert backfill_logos(db_session, fetcher=make_fetcher(routes, calls=calls), now=now + timedelta(days=1, minutes=1))["checked"] == 1
    company = db_session.query(Company).one()
    assert company.logo_attempts == 2
    assert not is_due(company, now + timedelta(days=1, hours=2))
    assert is_due(company, now + timedelta(days=4))


def test_force_ignores_backoff_and_refresh_keeps_a_good_logo_when_it_fails(db_session):
    now = datetime(2026, 7, 15, tzinfo=UTC)
    db_session.add(Company(name="Acme Synthetic", website="https://acme.example"))
    db_session.commit()
    backfill_logos(db_session, fetcher=make_fetcher(good_routes("acme.example")), now=now)
    company = db_session.query(Company).one()
    assert not is_due(company, now + timedelta(days=30))
    assert is_due(company, now + timedelta(days=91))
    backfill_logos(db_session, fetcher=make_fetcher({"https://acme.example/robots.txt": httpx.Response(500)}), force=True, now=now + timedelta(days=1))
    db_session.refresh(company)
    assert company.logo_status == "ok" and company.logo_url and company.logo_attempts == 1


def test_logo_endpoint_serves_png_from_our_storage_and_graph_carries_the_url(raw_client, db_session):
    from company_helpers import add_job

    add_job(db_session, "Acme Synthetic", "Backend Engineer", skills=["Python"])
    company = db_session.query(Company).filter_by(name="Acme Synthetic").one()
    company.website = "https://acme.example"
    db_session.commit()
    backfill_logos(db_session, fetcher=make_fetcher(good_routes("acme.example")))
    response = raw_client.get(f"/companies/{company.id}/logo")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert Image.open(io.BytesIO(response.content)).size == (128, 128)
    listing = raw_client.get("/companies").json()[0]
    graph = raw_client.get("/companies/graph").json()
    assert listing["logo_url"].startswith(f"/companies/{company.id}/logo?v=")
    assert graph["companies"][0]["logo_url"] == listing["logo_url"]
    assert graph["cities"][0]["companies"][0]["logo_url"] == listing["logo_url"]
    assert raw_client.get("/companies/999999/logo").status_code == 404


def test_companies_without_a_logo_report_null(raw_client, db_session):
    from company_helpers import add_job

    add_job(db_session, "Plain Synthetic", "Backend Engineer")
    assert raw_client.get("/companies").json()[0]["logo_url"] is None


def test_skipped_company_is_retried_once_the_registry_supplies_a_website(db_session):
    from app.services.company_boards import apply_registry_websites

    db_session.add(Company(name="Deliveroo"))
    db_session.commit()
    assert backfill_logos(db_session, fetcher=make_fetcher({}))["skipped"] == 1
    assert db_session.query(Company).one().logo_status == "skipped"
    assert apply_registry_websites(db_session) == 1
    counts = backfill_logos(db_session, fetcher=make_fetcher(good_routes("deliveroo.co.uk")))
    assert counts == {"checked": 1, "ok": 1, "failed": 0, "skipped": 0}
    assert db_session.query(Company).one().logo_status == "ok"
