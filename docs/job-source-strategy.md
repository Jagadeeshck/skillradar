# SkillRadar job source strategy

## Vision

SkillRadar will ingest global job opportunities from compliant, observable sources and normalise them into a single job model for classification, search, and recommendations.

## Provider architecture

Each connector implements `JobSourceProvider` with three phases:

1. `fetch(config)` obtains an allowed feed, file, API response, or mock payload.
2. `parse(fetch_result)` converts provider payloads into raw job postings.
3. `normalise(raw_jobs)` maps raw postings to the SkillRadar normalised job model.

Every run is traced with Elastic APM and emits ECS business events for fetch, parse, dedupe, persist, index, completion, and failure.

## Phase 3 sources and terms basis
| Source | Access | Terms basis |
|---|---|---|
| Greenhouse | Public Job Board API per company board | Public, unauthenticated endpoint meant for job boards and career pages. Terms page not re-read in this phase. |
| Lever | Public Postings API per company | Public, unauthenticated endpoint meant for career pages. Terms page not re-read in this phase. |
| Ashby | Public posting API per board | Public, unauthenticated endpoint meant for career pages. Terms page not re-read in this phase. |
| SmartRecruiters | Public Posting API for published postings | Public for published postings. Terms page not re-read in this phase. |
| Workable | Public widget API per account | Public, unauthenticated endpoint meant for career pages. Terms page not re-read in this phase. |
| Adzuna | Official API with app id and key | Read from developer.adzuna.com/docs/terms_of_service, see below. |
| RemoteOK | Public API | Used respectfully with a User-Agent and the scheduler's delay. Terms (from the first element of the API response): link back to the job's Remote OK URL with a followed link (no `nofollow`) and mention Remote OK as the source. Do not use the Remote OK logo. SkillRadar shows the text "Jobs via Remote OK" and links each Remote OK job's own `apply_url` (a remoteok.com page) as the source, with `rel="noopener"` only. |
| LinkedIn, Indeed | Mock providers only | Not scraped. Clearly labelled "Mock data" in the web and mobile apps and "Mock (not real data)" on the ingestion page. |
The registry in `app/data/company_boards.json` holds only boards that answered with a jobs list when probed. Boards that returned 404 are not listed and must not be added. Re-run `python -m app.scripts.verify_company_boards` before committing registry changes. Each entry also has a `website` (company homepage, https, no tracking parameters), checked once with the `SkillRadar-logo-fetch/1.0` agent after reading robots.txt; it is `null` when it could not be verified. It feeds `companies.website` for logo fetching (see `docs/company-profiles.md`). The ATS rows rely on the endpoints being public by design; the ATS terms pages were not fetched when this was written, so check them before commercial use.
### Adzuna terms and quotas (as read from the official pages)
- Registration gives a free API key immediately. The terms say the free tier "is intended for evaluating the API"; the plan limits are shown in the user's account and may change. This phase did not find a per-minute quota on the public pages. The code keeps at least 2.5 s between calls and about 12 calls per run (the project brief assumed 25 requests per minute; confirm in your account).
- Permitted uses are personal job search, publishing Adzuna ad listings, publishing Jobsworth salary estimates, and personal or academic research. Commercial analysis needs a licence.
- Showing listings on a publicly accessible site or app, with Adzuna attribution and links, without charging users, needs no commercial licence. A licence is needed to show listings behind a login or paywall, to use full job descriptions, or to publish figures derived from listings such as vacancy counts or average salaries.
- Attribution: label each displayed advert with "Adzuna" (at least 116 x 23 pixels), hyperlinked to adzuna.co.uk or the local domain. Listings shown as live must be refreshed regularly and closed jobs removed (SkillRadar's stale closure does this).
- **Implication for this project:** SkillRadar stores full descriptions, shows jobs behind sign-in, and its insights aggregate counts and salary statistics across all real sources including Adzuna. Those uses can fall outside the free terms. Adzuna is therefore off by default (no keys). Before enabling it for anything beyond personal evaluation, get a commercial licence or written agreement, or exclude `adzuna` from `LIVE_SOURCES` aggregation. The terms were read from the web page on the date of this change and are not legal advice.
- Predicted salaries are never stored. The "Jobs by Adzuna" attribution is a text link; the logo image is not yet used.
## Supported POC providers

- Greenhouse: public ATS feed or configured URL/token.
- Lever: public ATS feed or configured company slug.
- Ashby, SmartRecruiters, Workable and Adzuna: real providers (see the table above); Ashby, SmartRecruiters and Workable also keep the structured CSV/JSON modes.
- Company career pages: configured URLs only, with explicit `allowed=true`.
- CSV import: user-provided structured CSV/manual export.
- JSON import: user-provided structured JSON/manual export/approved feed.
- Mock LinkedIn: POC sample jobs only.
- Mock Indeed: POC sample jobs only.
- Global banks watchlist: source registry seed and mock POC jobs for demonstration.

## LinkedIn/Indeed compliance approach

SkillRadar does **not** scrape LinkedIn, Indeed, Glassdoor, or similar restricted job boards. Those sources are represented only through safe provider modes:

- `manual_export`
- `approved_partner_api`
- `approved_feed`
- `user_uploaded_csv`
- `user_uploaded_json`
- `mock`

TODO: replace mock providers only after a documented approved integration path exists, such as a partner API agreement, a licensed feed, or a user-provided export that the user has the right to upload.

## Big bank source watchlist

The POC watchlist seeds major banks such as JPMorgan Chase, Bank of America, Citigroup, Goldman Sachs, Morgan Stanley, HSBC, Barclays, Deutsche Bank, UBS, and BNP Paribas. Watchlist entries default to `enabled=false` and `compliance_status=needs_review` until source terms are validated.

## Future production architecture

- Source registry stores provider, mode, base URL, country/global scope, enabled flag, compliance status, notes, and run timestamps.
- Scheduler (built in Phase 3, `services/ingestion/scheduler.py`) selects enabled boards and records every run.
- Fetch layer enforces provider-specific rate limits, backoff, and robots/terms checks where applicable.
- Parser layer keeps provider-specific adapters small and tested.
- Dedupe layer uses external IDs, content hashes, canonical company names, and apply URLs.
- Freshness layer marks stale jobs closed after a provider-specific absence threshold.
- Indexing layer batches Elasticsearch writes and retries transient failures.

## Rate limiting, retries, dedupe, stale closure

- Rate limits should be configured per provider and per source.
- Retries should use bounded exponential backoff and circuit breakers.
- Dedupe should prefer stable external IDs and fall back to content hashes.
- Stale job closure should be conservative and source-specific to avoid incorrectly closing valid roles.

## Web discovery

"From the wider web" shows public company job boards next to the local job matches. It ships **off** for every user: nothing runs until a job seeker turns it on in their own settings.

### Provider decision

The product has no funding, so the default must cost nothing. Decision (owner, December 2026):

| Provider | `WEB_DISCOVERY_PROVIDER` | Cost | Status |
|---|---|---|---|
| Own discovery | `own` (default) | Free, no key | Primary. Answers from our own database of validated public ATS boards. No query leaves SkillRadar. |
| Brave Search API | `brave` | $5 free credit a month (about 1,000 requests), then $5 per 1,000 | Optional. Only if the owner has a key and accepts the terms below. Results are transient only. |
| SearXNG | `searxng` | Free, self-hosted | **Development only.** Needs `WEB_SEARCH_SEARXNG_DEV_ENABLED=true`, refused when `APP_ENV=production`. Never use it in the commercial product. |
| Mock | `mock` | Free | Tests and demos. No network. |
| None | `none` | Free | Feature off for everyone. |

Brave was the first recommendation because it is an official API with commercial terms (KJC InfoTech Limited will sell SkillRadar). It became optional when the owner decided that free options come first. SearXNG is not an option for production because it forwards each query to upstream engines (DuckDuckGo, Google, Bing and others) whose terms may forbid automated use; SkillRadar cannot pass those terms on to its customers.

`WEB_SEARCH_PROVIDER` is the original setting name; `WEB_DISCOVERY_PROVIDER` is accepted as an alias.

### Own discovery (default, free)

`python -m app.scripts.discover_boards` finds candidate boards and validates them. It is run by hand (or from a scheduler you control); it is not started automatically.

Sources, all free:

1. **Seeds.** Company names and websites from our own registry (`app/data/company_boards.json`, 39 boards) and the `companies` table. Optionally `--wikidata N` adds up to N UK/EU businesses with an official website (P856) from the Wikidata SPARQL endpoint. Wikidata structured data is CC0 (public domain), see https://www.wikidata.org/wiki/Wikidata:Licensing. Query limits (https://www.mediawiki.org/wiki/Wikidata_Query_Service/User_Manual): 60 s deadline, 60 s of processing per minute per user agent and IP, 5 parallel queries per IP, 429 with `Retry-After` when exceeded, and a descriptive User-Agent is required. We send one query per run.
2. **Company homepages.** For each seed with a website: the homepage and up to two same-site links that look like a careers page. robots.txt is read first and obeyed (`SkillRadar-ingest/1.0`); a 5xx or timeout on robots.txt means we do not crawl that site. Non-public addresses are refused (SSRF guard), 512 KB per page, 1.5 s between requests to one host, no cookies, no forms, no login-gated pages (401/403 are skipped). Links to Greenhouse (including the embed script `?for=`), Lever, Ashby, SmartRecruiters and Workable boards or their public APIs are extracted.
3. **Common Crawl** (`--common-crawl N`). The free CDX index (https://index.commoncrawl.org/) is asked for up to N URLs under each of `boards.greenhouse.io`, `job-boards.greenhouse.io`, `jobs.lever.co`, `jobs.ashbyhq.com`, `careers.smartrecruiters.com` and `apply.workable.com` in the latest crawl (from `collinfo.json`). That is 7 requests per run, spaced by `INGESTION_REQUEST_DELAY_SECONDS`. Only the board slug is kept. Terms: https://commoncrawl.org/terms-of-use-full (limited non-exclusive licence; no illegal use, no harvesting personal data, crawled content may be subject to its owners' terms, legal advice recommended before commercial use). The index page asks users not to overload the CDX server; bulk work should use the columnar index instead.
4. **Slug guesses** (`--guess`). Up to 3 slugs per company name (`acmewidgets`, `acme-widgets`, `acme`) are tried against the five ATS public board endpoints only.

Validation: every unseen candidate gets one call to the board's public jobs API through the normal polite ingestion client (`probe_board`: HTTP 200 and at least one job). `--max-probes` (default 50) caps calls per run. A board that passes is saved as `origin=discovered`, `review_status=pending`, `enabled=false`, with its source in `notes` (for example `Source: common_crawl:CC-MAIN-2026-51`). `--dry-run` saves nothing.

Search: with `own`, a job seeker's search reads only our database and lists validated discovered boards (pending or approved, never rejected) as links to the company's public board page. No query is sent anywhere, so the global daily and monthly budgets do not apply; the per-user daily limit and cooldown still do. Approved boards are ingested through the existing polite ingestion like registry boards.

### Mechanism (all providers)

- A `WebSearchProvider` (`app/services/web_discovery/provider.py`) answers `search(query, limit)` with title, URL and snippet.
- Only a search API (or our database) is called. Result pages are never fetched or scraped by the search path. LinkedIn, Indeed, Glassdoor and Adzuna results are dropped.
- Hits on public ATS boards are labelled `ats_board`. For third-party providers they are saved as candidate boards only when `WEB_SEARCH_PROVIDER_ALLOWS_STORAGE=true`. An admin approves a candidate at `POST /admin/discovered-boards/{id}/approve`, which requires a `public` probe of the board's own API before it is enabled. Scheduled ingestion and `PATCH /admin/company-boards/{id}` refuse boards that are not approved.
- Other hits stay plain outbound links labelled "From the wider web", "Not verified by SkillRadar, no fit score", with `rel="noopener noreferrer nofollow"`.
- Requests are logged with provider, HTTP status and latency only: no query, key, result or user identifier.
- When the selected provider is not configured (for example `brave` with no key) the UI says: "Web discovery is not set up yet: add a search API key in .env".

### Brave Search API terms (checked December 2026)

Sources: Search API Terms of Use, last updated 1 Sep 2026, https://api-dashboard.search.brave.com/terms-of-service ; pricing, https://api-dashboard.search.brave.com/documentation/pricing ; product page, https://brave.com/search/api/.

- **Free tier:** there is no separate free plan. The Search plan is prepaid at $5.00 per 1,000 requests and includes $5 of free credits every month, which is 1,000 requests a month. A credit card is required to subscribe. Capacity 50 requests per second.
- **Storage and caching:** customers may not "store, cache, or create a database of Search Results, in whole or in part, other than transient storage required for operation of Customer Applications". Search Results means any output of the API. No retention period is given beyond "transient". On termination, retained Search Results must not be kept. Enterprise plans mention custom terms.
- **What this means for SkillRadar:** a board identifier taken from a Brave result URL is part of a Search Result, so persisting it is not clearly allowed. SkillRadar therefore stores nothing from Brave by default (`WEB_SEARCH_PROVIDER_ALLOWS_STORAGE=false`: no candidate boards, no result cache). Titles, snippets and links are shown transiently in the response only. Brave results never feed our own board database; own discovery finds boards from its own free sources.
- **Attribution:** optional. If shown it must be "POWERED BY BRAVE" plus Brave's logo, conspicuous, per Brave's guidelines; no implied partnership or endorsement. SkillRadar shows none today.
- **Commercial use:** allowed under the licence ("use the Search Results with the Customer Applications"), with conditions: do not redistribute, resell or sublicense results; do not use results to train or improve AI models; do not bypass rate limits (no multiple accounts); every End User must be bound by a written agreement with restrictions substantially similar to Brave's use restrictions (section 3(b)), and the customer is liable for End Users.
- **Verdict:** usable as an optional, transient-display provider in the commercial product, provided the SkillRadar customer terms include the flow-down restrictions. Not usable to build our board database.

Brave request format: `GET https://api.search.brave.com/res/v1/web/search`, key in the `X-Subscription-Token` header, results under `web.results` (`title`, `url`, `description`), `count` up to 20.

### Privacy

- Queries use closed-vocabulary signals only: role family labels, up to 3 skill names that exist in the `skills` table, one city or country from the user's agent preferences, and a seniority word. Resume text, name, employer, email and phone never reach the query builder.
- With "use AI" on, a local Ollama model may rephrase. The output is rejected unless every word is in the allowlist built from those signals, then passed through `redact_text`. No cloud model is used.
- The queries are returned to the user with every search ("We searched for") and logged in `web_discovery_log` (queries and result count, not results).
- With `own` the queries never leave SkillRadar.

### Limits

| Limit | Default | Setting |
|---|---|---|
| Searches per user per day | 5 | `WEB_SEARCH_USER_DAILY_SEARCHES` |
| Gap between a user's searches | 60 s | `WEB_SEARCH_USER_COOLDOWN_SECONDS` |
| Provider calls per search | 3 (one per query) | fixed |
| Links returned | 10 | fixed |
| Provider calls per day, all users (third-party providers only) | 100 | `WEB_SEARCH_DAILY_BUDGET` |
| Provider calls per calendar month, all users (Brave only) | 1,000, the free credit | `WEB_SEARCH_MONTHLY_BUDGET` |
| Pause after a provider 429 | `Retry-After`, else 60 s | fixed |
| Per-user result cache | 900 s (0 for Brave without storage rights) | `WEB_SEARCH_CACHE_SECONDS` |
| Provider timeout | 5 s, one retry on 5xx, none on 429 | fixed |
| Own discovery per run | 50 companies, 50 probes, 200 Common Crawl URLs per host | `OWN_DISCOVERY_MAX_COMPANIES`, `OWN_DISCOVERY_MAX_PROBES`, `OWN_DISCOVERY_COMMON_CRAWL_PER_HOST` |

Counters live in Redis. If Redis is unreachable the feature fails closed (`reason: unavailable`); local job results are unaffected. A cache hit spends no budget. Refusal reasons: `disabled`, `not_configured`, `no_profile`, `cooldown`, `user_limit`, `budget_exhausted`, `monthly_budget_exhausted`, `provider_backoff`, `unavailable`, `provider_error`.

### Owner setup

Own discovery (default):

1. Leave `WEB_DISCOVERY_PROVIDER=own` (or unset).
2. Run `docker compose exec api python -m app.scripts.discover_boards --dry-run` to see what would be found, then without `--dry-run` to save candidates. Add `--common-crawl 200`, `--guess` or `--wikidata 50` to widen the search.
3. Review candidates under `/admin/discovered-boards` and approve the ones you want ingested.
4. Each job seeker opts in with `PUT /jobs/web-discovery/settings`.

Brave (optional):

1. Create a key at https://api-dashboard.search.brave.com (credit card required; $5 of free credit a month).
2. In `.env` (never in chat or git) set `WEB_DISCOVERY_PROVIDER=brave` and `BRAVE_SEARCH_API_KEY=...`. Keep `WEB_SEARCH_MONTHLY_BUDGET=1000` to stay inside the free credit and `WEB_SEARCH_PROVIDER_ALLOWS_STORAGE=false`.
3. Optional smoke test with your own key, one request: `BRAVE_SEARCH_API_KEY=... python3 scripts/smoke-brave-search.py`. It prints the status and result domains only. Tests never call Brave.
4. Restart the API.

SearXNG (development only):

1. `docker compose --profile searxng-dev up -d searxng` starts `searxng/searxng:2026.12.29-66aa12c6f` (pinned by digest) on `127.0.0.1:8888`. It does not start with a plain `docker compose up`.
2. `infra/searxng/settings.yml` enables only DuckDuckGo and Mojeek, JSON output, no public instance, no metrics. Add engines only after reading their terms.
3. In `.env`: `WEB_DISCOVERY_PROVIDER=searxng`, `WEB_SEARCH_SEARXNG_URL=http://searxng:8080` (from the API container) and `WEB_SEARCH_SEARXNG_DEV_ENABLED=true`. Set `SEARXNG_DEV_SECRET` to a random value.
4. Warning: SearXNG aggregates upstream engines whose terms may forbid automated use. Do not use it in production or in the commercial product. The API refuses it when `APP_ENV=production`.

Migration `0020_web_discovery` is applied with the usual `make db-migrate`; own discovery needs no new migration (provenance is kept in `company_boards.notes`).

### Free job APIs worth adding next (not implemented)

Checked December 2026 from each provider's own page. Each would be a separate source adapter; none is wired in.

| Source | Access | Limits | Attribution and storage | Commercial use | Source |
|---|---|---|---|---|---|
| Arbeitnow (EU, UK) | No key, JSON, 300 jobs a page, hourly updates | None stated | None stated | Author asks commercial users to agree a monthly fee | https://www.arbeitnow.com/blog/job-board-api |
| Remotive (remote) | No key | Max 4 fetches a day advised, more than 2 a minute blocked | Must link back to the Remotive URL and name Remotive as source; jobs delayed 24 h; no passing jobs to other boards (Google Jobs, LinkedIn etc.); showing jobs to collect sign-ups is a breach | Paid private API for that | https://github.com/remotive-com/remote-jobs-api |
| Jobicy (remote) | No key, 100 a page, 7-day window, 3 h delay | Fair use section | Original application URLs only with commercial access | Optional paid commercial access | https://github.com/Jobicy/remote-jobs-api |
| Himalayas (remote) | No key; free key gives 60 a minute, 10,000 a day | Shared public allowance without key | Apply must use their `applicationLink`; visible Himalayas credit; do not pass jobs to other boards or JobPosting markup; remove expired jobs | Allowed for commercial and personal integrations under these conditions | https://himalayas.app/docs/remote-jobs-api , https://himalayas.app/terms#api |
| RemoteOK (remote) | No key | Not stated | Must link back (followed link, no `nofollow`) and name Remote OK; logo needs written permission | Not stated beyond the above | https://remoteok.com/api (legal field in the response) |
| Reed.co.uk (UK) | Free API key (sign-up) | Up to 100 results a request | Terms not shown on the developer page; read them at sign-up | Not verified | https://www.reed.co.uk/developers/jobseeker |
| The Muse | Optional key | Not verified | Not verified | Not verified: the API docs URLs redirected to a marketing page | https://www.themuse.com/developers/api/v2 |
| Working Nomads | Not verified (HTTP 403 to our fetch) | Not verified | Not verified | Not verified | https://www.workingnomads.com/jobsapi |
| EURES (EU) | Not verified (HTTP 429 to our fetch) | Not verified | Not verified | Not verified | https://eures.europa.eu |

Note that our UI's outbound links use `nofollow`, which RemoteOK's terms forbid; an adapter for RemoteOK would need followed links for its jobs.
## Recent changes
These changes landed after the first version of this document. None added a migration: the schema head is still `0022_resume_management`.
| Change | What it means | Where to read more |
|---|---|---|
| Web discovery providers | `own` is the default provider: free, no key, and a user's search reads only our database of validated boards. `brave` is optional and transient. `searxng` is dev only. Per-user opt-in stays off by default. | [Web discovery](#web-discovery), [`architecture.md`](architecture.md) section 14 |
| Worker catch-up waits for the schema | On start the worker waits (bounded) for the API to reach the Alembic head before it checks whether an ingestion pass is overdue. An hourly beat check retries when the schema was not ready. | [`architecture.md`](architecture.md) section 5.5 |
| Resume list performance | Resume list scoring no longer runs spelling suggestions. Scores are cached by a hash of the resume content and warmed on upload and replace. The list has a 2 second scoring budget, and the web shows a Retry state when a list or score request fails. | [`architecture.md`](architecture.md) section 8, [`resume-tools.md`](resume-tools.md) |
The free feeds above remain researched only. No feed adapter is implemented.
