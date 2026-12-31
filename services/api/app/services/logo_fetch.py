"""Fetch a company's logo from its own website, rasterise it and cache it in our database.

Only the company's own site is contacted (no third-party logo API). The fetcher is polite and defensive:
generic User-Agent, robots.txt for the page and every icon URL (per origin), timeouts, size limits, per-host rate limiting, retries with backoff,
and SSRF protection (private, loopback, link-local and other non-public addresses are refused, including
on every redirect hop). Images are decoded with Pillow and re-encoded as a 128 px PNG, so nothing the site
sent is served as-is. SVG is rejected, so no script can reach a browser.

Known limit: the host is resolved and checked before each request, but the HTTP client resolves it again
when it connects, so a DNS answer that changes between the two lookups is not caught.
"""
from __future__ import annotations

import hashlib
import io
import ipaddress
import logging
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Company, CompanyLogo

logger = logging.getLogger(__name__)

USER_AGENT = "SkillRadar-logo-fetch/1.0"
TIMEOUT_SECONDS = 8.0
MAX_HTML_BYTES = 512 * 1024
MAX_IMAGE_BYTES = 1024 * 1024
MAX_ROBOTS_BYTES = 128 * 1024
MAX_REDIRECTS = 3
MAX_CANDIDATES = 4
OUTPUT_SIZE = 128
MIN_SIDE = 32
MAX_PIXELS = 25_000_000
REFRESH_AFTER = timedelta(days=90)
MAX_RETRY_WAIT = timedelta(days=30)
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "GIF", "ICO", "BMP"}
LOGO_PATH = "/companies/{company_id}/logo"


class LogoError(Exception):
    """A fetch failed for a reason that is safe to store (no URLs or content)."""


class BlockedAddress(LogoError):
    pass


def is_public_address(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_global and not address.is_multicast


def default_resolver(host: str) -> list[str]:
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)})
    except socket.gaierror as exc:
        raise LogoError("dns lookup failed") from exc


@dataclass
class Fetched:
    url: str
    content_type: str
    body: bytes


class SafeFetcher:
    """GET with SSRF checks, size limits, per-host spacing, retries and a robots.txt cache."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        resolver: Callable[[str], list[str]] = default_resolver,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        min_interval: float = 1.5,
        retries: int = 2,
        backoff: float = 1.0,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.user_agent = user_agent
        self.client = client or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=False, headers={"User-Agent": user_agent})
        self.resolver = resolver
        self.sleep = sleep
        self.clock = clock
        self.min_interval = min_interval
        self.retries = retries
        self.backoff = backoff
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}

    def close(self) -> None:
        self.client.close()

    def check_url(self, url: str) -> str:
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise LogoError("unsupported url")
        if parts.username or parts.password:
            raise LogoError("credentials in url")
        if parts.port not in (None, 80, 443):
            raise LogoError("unsupported port")
        host = parts.hostname
        addresses = [host] if _is_ip_literal(host) else self.resolver(host)
        if not addresses or not all(is_public_address(address) for address in addresses):
            raise BlockedAddress("address is not public")
        return host.lower()

    def _throttle(self, host: str) -> None:
        wait = self._last_request.get(host, -1e9) + self.min_interval - self.clock()
        if wait > 0:
            self.sleep(wait)
        self._last_request[host] = self.clock()

    def get(self, url: str, max_bytes: int, accept: str = "*/*", truncate: bool = False) -> Fetched:
        """truncate=True keeps the first max_bytes instead of failing (for HTML, where the icons are in the head)."""
        current = url
        for _hop in range(MAX_REDIRECTS + 1):
            host = self.check_url(current)
            response = self._request(current, host, max_bytes, accept, truncate)
            if isinstance(response, str):
                current = urljoin(current, response)
                continue
            return response
        raise LogoError("too many redirects")

    def _request(self, url: str, host: str, max_bytes: int, accept: str, truncate: bool = False) -> Fetched | str:
        for attempt in range(self.retries + 1):
            self._throttle(host)
            try:
                with self.client.stream("GET", url, headers={"User-Agent": self.user_agent, "Accept": accept}) as response:
                    status = response.status_code
                    if status in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise LogoError("redirect without location")
                        return location
                    if status == 429 or status >= 500:
                        if attempt < self.retries:
                            self.sleep(self.backoff * 2**attempt)
                            continue
                        raise LogoError(f"http {status}")
                    if status != 200:
                        raise LogoError(f"http {status}")
                    declared = response.headers.get("content-length")
                    if not truncate and declared and declared.isdigit() and int(declared) > max_bytes:
                        raise LogoError("response too large")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            if truncate:
                                del body[max_bytes:]
                                break
                            raise LogoError("response too large")
                    return Fetched(url, response.headers.get("content-type", "").split(";")[0].strip().lower(), bytes(body))
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt < self.retries:
                    self.sleep(self.backoff * 2**attempt)
                    continue
                raise LogoError("network error") from None
        raise LogoError("retries exhausted")

    def robots_allows(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser: RobotFileParser | None = RobotFileParser()
            try:
                fetched = self.get(f"{origin}/robots.txt", MAX_ROBOTS_BYTES, "text/plain")
            except BlockedAddress:
                raise
            except LogoError as exc:
                # A missing robots.txt (4xx) allows everything; a server error, rate limit or timeout means we do not crawl.
                message = str(exc)
                if message.startswith("http 4") and message != "http 429":
                    parser.parse([])
                else:
                    parser = None
            else:
                parser.parse(fetched.body.decode("utf-8", errors="replace").splitlines())
            self._robots[origin] = parser
        parser = self._robots[origin]
        return parser is not None and parser.can_fetch(self.user_agent, url)


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


@dataclass
class Candidate:
    url: str
    kind: str  # apple, icon, og
    size: int  # declared side in px, 0 when unknown


class _HeadParser(HTMLParser):
    def __init__(self, base: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base
        self.candidates: list[Candidate] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: (value or "") for key, value in attrs}
        if tag == "link" and values.get("href"):
            rel = values.get("rel", "").lower().split()
            if "apple-touch-icon" in rel or "apple-touch-icon-precomposed" in rel:
                self.candidates.append(Candidate(urljoin(self.base, values["href"]), "apple", _declared_size(values.get("sizes", "")) or 180))
            elif "icon" in rel:
                self.candidates.append(Candidate(urljoin(self.base, values["href"]), "icon", _declared_size(values.get("sizes", ""))))
        elif tag == "meta" and values.get("content"):
            if values.get("property", "").lower() == "og:image" or values.get("name", "").lower() == "twitter:image":
                self.candidates.append(Candidate(urljoin(self.base, values["content"]), "og", 0))


def _declared_size(sizes: str) -> int:
    best = 0
    for token in sizes.lower().split():
        left, _, right = token.partition("x")
        if left.isdigit() and right.isdigit():
            best = max(best, min(int(left), int(right)))
    return best


def candidates_from_html(html: str, base: str) -> list[Candidate]:
    parser = _HeadParser(base)
    try:
        parser.feed(html)
    except Exception:  # noqa: BLE001  (html.parser can raise on very broken markup)
        pass
    seen: set[str] = set()
    unique = []
    for candidate in parser.candidates:
        if candidate.url not in seen and urlsplit(candidate.url).scheme in {"http", "https"}:
            seen.add(candidate.url)
            unique.append(candidate)
    # Square icons first, largest declared size first; the (usually wide) og:image comes last.
    rank = {"apple": 0, "icon": 1, "og": 2}
    return sorted(unique, key=lambda c: (rank[c.kind], -c.size))


def decode_logo(content_type: str, body: bytes) -> tuple[Image.Image, float]:
    """Return the decoded image and a quality score. Raises LogoError for anything unusable (including SVG)."""
    if "svg" in content_type or body.lstrip()[:5].lower() in (b"<?xml", b"<svg "):
        raise LogoError("svg is not accepted")
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(io.BytesIO(body)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise LogoError("image format not accepted")
            probe.verify()
        image = Image.open(io.BytesIO(body))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError, ValueError) as exc:
        raise LogoError("not a valid image") from exc
    width, height = image.size
    side = min(width, height)
    if side < MIN_SIDE:
        raise LogoError("image too small")
    aspect = max(width, height) / side
    # Prefer high resolution (beyond 2x the output size adds nothing), but a wide banner is a poor logo: it is only used when nothing squarer exists.
    return image, min(side, 2 * OUTPUT_SIZE) * (1.0 if aspect <= 1.25 else 0.4)


def to_png(image: Image.Image) -> tuple[bytes, int]:
    """Centre on a transparent square and scale down to at most OUTPUT_SIZE px. Metadata is dropped."""
    rgba = image.convert("RGBA")
    edge = max(rgba.size)
    square = Image.new("RGBA", (edge, edge), (0, 0, 0, 0))
    square.paste(rgba, ((edge - rgba.width) // 2, (edge - rgba.height) // 2))
    if edge > OUTPUT_SIZE:
        square = square.resize((OUTPUT_SIZE, OUTPUT_SIZE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    square.save(out, format="PNG", optimize=True)
    return out.getvalue(), square.width


def find_logo(website: str, fetcher: SafeFetcher) -> tuple[bytes, str, int]:
    """Return (png bytes, source url, width). Raises LogoError when no usable logo is found."""
    site = website.strip()
    if "://" not in site:
        site = f"https://{site}"
    parts = urlsplit(site)
    fetcher.check_url(site)
    origin = f"{parts.scheme}://{parts.netloc}"
    if not fetcher.robots_allows(site):
        raise LogoError("robots.txt does not allow fetching")
    candidates: list[Candidate] = []
    try:
        page = fetcher.get(site, MAX_HTML_BYTES, "text/html", truncate=True)
        # The page may have redirected to another origin, which has its own robots.txt.
        if fetcher.robots_allows(page.url) and page.content_type in {"text/html", "application/xhtml+xml", ""}:
            candidates = candidates_from_html(page.body.decode("utf-8", errors="replace"), page.url)
    except BlockedAddress:
        raise
    except LogoError:
        candidates = []
    candidates.append(Candidate(f"{origin}/favicon.ico", "icon", 0))
    best: tuple[float, Image.Image, str] | None = None
    tried = 0
    for candidate in candidates:
        if tried >= MAX_CANDIDATES:
            break
        tried += 1
        try:
            if not fetcher.robots_allows(candidate.url):
                continue
            fetched = fetcher.get(candidate.url, MAX_IMAGE_BYTES, "image/*")
            image, score = decode_logo(fetched.content_type, fetched.body)
        except BlockedAddress:
            continue
        except LogoError:
            continue
        if best is None or score > best[0]:
            best = (score, image, candidate.url)
    if best is None:
        raise LogoError("no usable logo found")
    data, width = to_png(best[1])
    return data, best[2], width


# ---- persistence ----------------------------------------------------------------------------------------------


def logo_path(company_id: int, data: bytes) -> str:
    return f"{LOGO_PATH.format(company_id=company_id)}?v={hashlib.sha256(data).hexdigest()[:8]}"


def is_due(company: Company, now: datetime) -> bool:
    """Failures back off 1, 2, 4... days (max 30) so a broken site is not hammered; good logos refresh after 90 days."""
    if not (company.website or "").strip():
        return False
    attempted = company.logo_attempted_at
    if company.logo_status == "none" or attempted is None:
        return True
    if company.logo_status == "ok":
        return now - attempted >= REFRESH_AFTER
    wait = min(timedelta(days=2 ** max(company.logo_attempts - 1, 0)), MAX_RETRY_WAIT)
    return now - attempted >= wait


def refresh_company_logo(db: Session, company: Company, fetcher: SafeFetcher, now: datetime | None = None) -> str:
    """Fetch and store one company's logo. Returns the stored status. Never raises for a fetch failure."""
    now = now or datetime.now(UTC)
    company.logo_attempted_at = now
    try:
        data, source, width = find_logo(company.website or "", fetcher)
    except LogoError as exc:
        company.logo_attempts = (company.logo_attempts or 0) + 1
        if company.logo_status != "ok":
            company.logo_status = "failed"
        logger.info("logo fetch failed for company %s: %s", company.id, exc)
    else:
        row = db.get(CompanyLogo, company.id)
        if row is None:
            db.add(CompanyLogo(company_id=company.id, content_type="image/png", data=data, source_url=source[:800], width=width))
        else:
            row.data, row.source_url, row.width, row.updated_at = data, source[:800], width, now
        company.logo_url = logo_path(company.id, data)
        company.logo_status = "ok"
        company.logo_attempts = 0
    db.commit()
    return company.logo_status


def backfill_logos(db: Session, limit: int = 25, fetcher: SafeFetcher | None = None, force: bool = False, now: datetime | None = None) -> dict[str, Any]:
    """Process up to `limit` companies that are due (or every company with a website when force=True)."""
    now = now or datetime.now(UTC)
    own = fetcher is None
    fetcher = fetcher or SafeFetcher()
    counts = {"checked": 0, "ok": 0, "failed": 0, "skipped": 0}
    try:
        for company in db.scalars(select(Company).order_by(Company.revenue_rank.is_(None), Company.revenue_rank, Company.id)):
            if counts["checked"] >= limit:
                break
            if not (company.website or "").strip():
                if company.logo_status != "skipped":
                    company.logo_status = "skipped"
                    db.commit()
                counts["skipped"] += 1
                continue
            if company.logo_status == "skipped":
                company.logo_status = "none"
            if not force and not is_due(company, now):
                continue
            counts["checked"] += 1
            status = refresh_company_logo(db, company, fetcher, now)
            counts["ok" if status == "ok" else "failed"] += 1
    finally:
        if own:
            fetcher.close()
    return counts
