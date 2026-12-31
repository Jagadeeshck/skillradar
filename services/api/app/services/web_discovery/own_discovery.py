"""SkillRadar's own, free board discovery. No search engine and no API key.

Candidates come from four sources, each capped and polite:
- seeds: our board registry and companies table (name + website), optionally Wikidata (CC0) via its SPARQL endpoint;
- homepages: the company's own homepage and linked careers page, robots.txt respected, no login-gated pages;
- Common Crawl: the free CDX index, listing URLs under the public ATS board hosts;
- slug guesses: a few slugs derived from the company name, tried only against the ATS public board endpoints.
Every candidate is validated with one call to the board's public jobs API (HTTP 200 and at least one job) before it is saved
as a disabled, pending `origin=discovered` board with its provenance in `notes`. An admin approves it before ingestion.
"""
from __future__ import annotations
import json
import logging
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urljoin, urlsplit
import httpx
from sqlalchemy.orm import Session
from app.models import Company, CompanyBoard
from app.services.company_boards import BOARD_PROVIDERS, SEED_FILE, is_valid_board_id, probe_board
from app.services.ingestion.http import _wait_for_host
from app.services.logo_fetch import LogoError, SafeFetcher
from app.services.web_discovery.discovery import NOT_SLUGS, classify_hit
logger = logging.getLogger(__name__)
USER_AGENT = "SkillRadar-ingest/1.0"
TIMEOUT_SECONDS = 10.0
MAX_HTML_BYTES = 512 * 1024
MAX_CC_LINES = 1000
CC_COLLINFO = "https://index.commoncrawl.org/collinfo.json"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
# Public board hosts that Common Crawl is asked about.
CC_HOSTS = ("boards.greenhouse.io", "job-boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com", "careers.smartrecruiters.com", "apply.workable.com")
# Public job APIs that may be linked from a careers page: host -> (provider, path prefix before the slug).
API_HOSTS = {
    "boards-api.greenhouse.io": ("greenhouse", "/v1/boards/"),
    "api.lever.co": ("lever", "/v0/postings/"),
    "api.ashbyhq.com": ("ashby", "/posting-api/job-board/"),
    "api.smartrecruiters.com": ("smartrecruiters", "/v1/companies/"),
}
CAREER_WORDS = ("career", "jobs", "join-us", "join", "work-with-us", "vacancies", "hiring")
NAME_SUFFIXES = {"ltd", "limited", "plc", "llp", "inc", "gmbh", "ag", "se", "sa", "sas", "bv", "nv", "ab", "as", "oy", "spa", "srl", "group", "holdings", "the", "co", "company", "uk"}
# UK and EU member states (Wikidata items) for the optional Wikidata seed query.
WIKIDATA_COUNTRIES = ("Q145", "Q27", "Q183", "Q142", "Q55", "Q29", "Q38", "Q45", "Q31", "Q40", "Q36", "Q213", "Q34", "Q35", "Q33", "Q191", "Q211", "Q37", "Q32", "Q41", "Q218", "Q219", "Q224", "Q214", "Q215", "Q229", "Q233")
_URL_RE = re.compile(r"""https?://[^\s"'<>\\)]+""")
_HREF_RE = re.compile(r"""href\s*=\s*["']([^"'#]+)["']""", re.IGNORECASE)


@dataclass(frozen=True)
class Candidate:
    provider: str
    board_id: str
    company_name: str
    provenance: str


@dataclass
class DiscoveryReport:
    candidates: int = 0
    probed: int = 0
    registered: int = 0
    skipped_existing: int = 0
    not_public: int = 0
    by_source: dict[str, int] = field(default_factory=dict)


def board_from_url(url: str) -> tuple[str, str] | None:
    """(provider, board_id) for a public ATS board page, Greenhouse embed or public ATS API URL, else None."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in {"http", "https"}:
        return None
    if host in {"boards.greenhouse.io", "job-boards.greenhouse.io"} and parts.path.rstrip("/").endswith("/embed/job_board"):
        slug = (parse_qs(parts.query).get("for") or [""])[0]
        return ("greenhouse", slug) if is_valid_board_id(slug) and slug.lower() not in NOT_SLUGS else None
    if host in API_HOSTS:
        provider, prefix = API_HOSTS[host]
        if not parts.path.startswith(prefix):
            return None
        slug = parts.path[len(prefix):].split("/")[0]
        return (provider, slug) if is_valid_board_id(slug) and slug.lower() not in NOT_SLUGS else None
    hit = classify_hit(url)
    return (hit["provider"], hit["board_id"]) if hit else None


def boards_in_html(base_url: str, html: str) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for url in [*_URL_RE.findall(html), *(urljoin(base_url, href) for href in _HREF_RE.findall(html))]:
        board = board_from_url(url.replace("&amp;", "&"))
        if board:
            found.add(board)
    return found


def career_links(base_url: str, html: str, limit: int = 2) -> list[str]:
    """Same-host links that look like a careers page."""
    host = (urlsplit(base_url).hostname or "").lower().removeprefix("www.")
    links: list[str] = []
    for href in _HREF_RE.findall(html):
        url = urljoin(base_url, href)
        parts = urlsplit(url)
        if (parts.hostname or "").lower().removeprefix("www.") != host or parts.scheme not in {"http", "https"}:
            continue
        if any(word in parts.path.lower() for word in CAREER_WORDS) and url not in links:
            links.append(url)
        if len(links) >= limit:
            break
    return links


def slug_candidates(name: str, limit: int = 3) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in NAME_SUFFIXES]
    if not words:
        return []
    options = ["".join(words), "-".join(words), words[0]]
    return [s for s in dict.fromkeys(options) if is_valid_board_id(s) and len(s) >= 2][:limit]


def seed_companies(db: Session, wikidata_limit: int = 0, fetch_json: Callable[..., Any] | None = None) -> list[tuple[str, str | None, str]]:
    """(company_name, website, provenance) from the registry, the companies table and, if asked, Wikidata (CC0)."""
    seeds: dict[str, tuple[str, str | None, str]] = {}
    for entry in json.loads(Path(SEED_FILE).read_text(encoding="utf-8")):
        seeds.setdefault(entry["company_name"].lower(), (entry["company_name"], entry.get("website"), "seed:registry"))
    for name, website in db.query(Company.name, Company.website).all():
        seeds.setdefault(name.lower(), (name, website, "seed:companies"))
    if wikidata_limit > 0:
        for name, website in wikidata_seeds(wikidata_limit, fetch_json):
            seeds.setdefault(name.lower(), (name, website, "seed:wikidata"))
    return list(seeds.values())


def _get(url: str, params: dict[str, Any] | None = None, accept: str = "application/json") -> httpx.Response:
    _wait_for_host(urlsplit(url).netloc)
    response = httpx.get(url, params=params, headers={"User-Agent": USER_AGENT, "Accept": accept}, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    return response


def wikidata_seeds(limit: int, fetch_json: Callable[..., Any] | None = None) -> list[tuple[str, str]]:
    """Businesses in the UK or the EU with an official website (P856). Wikidata structured data is CC0."""
    values = " ".join(f"wd:{q}" for q in WIKIDATA_COUNTRIES)
    query = (
        "SELECT ?itemLabel ?website WHERE { VALUES ?country { " + values + " } "
        "?item wdt:P31 wd:Q4830453; wdt:P17 ?country; wdt:P856 ?website. "
        'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } LIMIT ' + str(max(1, min(limit, 500)))
    )
    fetch = fetch_json or (lambda url, params: _get(url, params, "application/sparql-results+json").json())
    try:
        payload = fetch(WIKIDATA_SPARQL, {"query": query, "format": "json"})
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("wikidata seeds failed: %s", exc.__class__.__name__)
        return []
    rows = payload.get("results", {}).get("bindings", []) if isinstance(payload, dict) else []
    out: list[tuple[str, str]] = []
    for row in rows:
        name = row.get("itemLabel", {}).get("value", "")
        website = row.get("website", {}).get("value", "")
        if name and not re.fullmatch(r"Q\d+", name) and website.startswith("https://"):
            out.append((name[:255], website))
    return out


def homepage_boards(fetcher: SafeFetcher, website: str) -> set[tuple[str, str]]:
    """ATS boards linked from the company's own homepage or up to two linked careers pages. robots.txt is respected."""
    found: set[tuple[str, str]] = set()
    pages = [website]
    seen: set[str] = set()
    while pages and len(seen) < 3:
        url = pages.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            if not fetcher.robots_allows(url):
                continue
            page = fetcher.get(url, MAX_HTML_BYTES, "text/html", truncate=True)
        except LogoError:
            continue
        if page.content_type not in {"text/html", "application/xhtml+xml"}:
            continue
        html = page.body.decode("utf-8", errors="replace")
        found |= boards_in_html(page.url, html)
        if url == website:
            pages.extend(career_links(page.url, html))
    return found


def common_crawl_boards(per_host: int, fetch_text: Callable[[str, dict[str, Any]], str] | None = None, fetch_json: Callable[[str], Any] | None = None) -> list[tuple[str, str, str]]:
    """(provider, board_id, index id) seen under the public ATS hosts in the latest Common Crawl index."""
    get_text = fetch_text or (lambda url, params: _get(url, params, "text/plain").text)
    get_json = fetch_json or (lambda url: _get(url).json())
    try:
        indexes = get_json(CC_COLLINFO)
        index = indexes[0]
        api, index_id = index["cdx-api"], index["id"]
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        logger.warning("common crawl index list failed: %s", exc.__class__.__name__)
        return []
    out: dict[tuple[str, str], str] = {}
    for host in CC_HOSTS:
        try:
            body = get_text(api, {"url": f"{host}/*", "output": "json", "fl": "url", "limit": max(1, min(per_host, MAX_CC_LINES))})
        except httpx.HTTPError as exc:
            logger.warning("common crawl lookup failed for %s: %s", host, exc.__class__.__name__)
            continue
        for line in body.splitlines()[:MAX_CC_LINES]:
            try:
                url = json.loads(line).get("url", "")
            except (ValueError, AttributeError):
                continue
            board = board_from_url(url)
            if board:
                out.setdefault(board, index_id)
    return [(provider, board_id, index_id) for (provider, board_id), index_id in out.items()]


def _name_from_slug(slug: str) -> str:
    return slug.replace("-", " ").replace("_", " ").title()[:255]


def gather(db: Session, *, homepages: bool = True, common_crawl: int = 0, guess: bool = False, wikidata: int = 0, max_companies: int = 50, fetcher: SafeFetcher | None = None) -> list[Candidate]:
    seeds = seed_companies(db, wikidata)[: max(0, max_companies)]
    candidates: dict[tuple[str, str], Candidate] = {}
    if homepages:
        own = fetcher or SafeFetcher(user_agent=USER_AGENT)
        try:
            for name, website, origin in seeds:
                if website and website.startswith(("https://", "http://")):
                    for provider, board_id in homepage_boards(own, website):
                        candidates.setdefault((provider, board_id), Candidate(provider, board_id, name, f"homepage:{urlsplit(website).hostname} ({origin})"))
        finally:
            if fetcher is None:
                own.close()
    if common_crawl > 0:
        for provider, board_id, index_id in common_crawl_boards(common_crawl):
            candidates.setdefault((provider, board_id), Candidate(provider, board_id, _name_from_slug(board_id), f"common_crawl:{index_id}"))
    if guess:
        for name, _website, origin in seeds:
            for slug in slug_candidates(name):
                for provider in BOARD_PROVIDERS:
                    candidates.setdefault((provider, slug), Candidate(provider, slug, name, f"slug_guess ({origin})"))
    return list(candidates.values())


def validate_and_register(db: Session, candidates: Iterable[Candidate], max_probes: int = 50, dry_run: bool = False, probe: Callable[[str, str], tuple[str, int]] = probe_board) -> DiscoveryReport:
    """Probe each unseen candidate once (up to max_probes) and save public ones as pending, disabled discovered boards."""
    report = DiscoveryReport()
    for candidate in candidates:
        report.candidates += 1
        source = candidate.provenance.split(":")[0].split(" ")[0]
        exists = db.query(CompanyBoard.id).filter(CompanyBoard.provider == candidate.provider, CompanyBoard.board_id == candidate.board_id).first()
        if exists:
            report.skipped_existing += 1
            continue
        if report.probed >= max_probes:
            continue
        report.probed += 1
        status, count = probe(candidate.provider, candidate.board_id)
        if status != "public":
            report.not_public += 1
            continue
        report.registered += 1
        report.by_source[source] = report.by_source.get(source, 0) + 1
        if not dry_run:
            db.add(CompanyBoard(provider=candidate.provider, board_id=candidate.board_id, company_name=candidate.company_name[:255], enabled=False, origin="discovered", review_status="pending", last_status=status, last_job_count=count, notes=f"Found by SkillRadar own discovery. Source: {candidate.provenance}. Validated: public jobs API answered with {count} jobs."[:2000]))
            db.commit()
    return report
