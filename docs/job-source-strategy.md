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

"From the wider web" shows links found through a search API next to the local job matches. It ships **off**: nothing runs until the owner configures a provider and a job seeker turns it on in their own settings.

### Mechanism

- A `WebSearchProvider` (`app/services/web_discovery/provider.py`) answers `search(query, limit)` with title, URL and snippet. Providers: `none` (default), `mock` (tests), `searxng` (your own instance), `brave` (API key).
- Only the search API is called. Result pages are never fetched or scraped. LinkedIn, Indeed, Glassdoor and Adzuna results are dropped.
- Hits on public ATS boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable) are labelled `ats_board`. When storage is allowed they are saved as candidate boards (`origin=discovered`, `review_status=pending`, `enabled=false`). An admin approves one at `POST /admin/discovered-boards/{id}/approve`, which requires a `public` probe of the board's own API before it is enabled and ingested through the normal polite path. Scheduled ingestion and `PATCH /admin/company-boards/{id}` refuse boards that are not approved.
- Other hits stay plain outbound links. The UI labels them "From the wider web", "Not verified by SkillRadar, no fit score", with `rel="noopener noreferrer nofollow"`.

### Provider terms (checked 2027-01, Brave API terms of service, "Use Restrictions")

Brave customers may not "store, cache, or create a database of Search Results ... other than transient storage" and may not use results to train or improve AI. SkillRadar therefore keeps results transient by default: `WEB_SEARCH_PROVIDER_ALLOWS_STORAGE=false` saves nothing from a result, and the per-user result cache is switched off for `brave` unless you set it to `true` (only do that if your plan grants storage rights). The request format was checked against the Brave Web Search documentation: `GET https://api.search.brave.com/res/v1/web/search`, key in the `X-Subscription-Token` header, results under `web.results` (`title`, `url`, `description`), `count` up to 20.

SearXNG: run your own instance with the JSON format enabled (`search.formats` includes `json` in its `settings.yml`) and set `WEB_SEARCH_SEARXNG_URL`. Self-hosting has no per-query fee or storage restriction, but you remain bound by the terms of the engines it forwards to. Keep it private; do not expose it publicly.

### Privacy

- Queries use closed-vocabulary signals only: role family labels, up to 3 skill names that exist in the `skills` table, one city or country from the user's agent preferences, and a seniority word. Resume text, name, employer, email and phone never reach the query builder.
- With "use AI" on, a local Ollama model may rephrase. The output is rejected unless every word is in the allowlist built from those signals, then passed through `redact_text`. No cloud model is used.
- The queries are returned to the user with every search ("We searched for") and logged in `web_discovery_log` (queries and result count, not results).

### Limits

| Limit | Default | Setting |
|---|---|---|
| Searches per user per day | 5 | `WEB_SEARCH_USER_DAILY_SEARCHES` |
| Gap between a user's searches | 60 s | `WEB_SEARCH_USER_COOLDOWN_SECONDS` |
| Provider calls per search | 3 (one per query) | fixed |
| Links returned | 10 | fixed |
| Provider calls per day, all users | 100 | `WEB_SEARCH_DAILY_BUDGET` |
| Per-user result cache | 900 s (0 for Brave without storage rights) | `WEB_SEARCH_CACHE_SECONDS` |
| Provider timeout | 5 s, one retry on 5xx, none on 429 | fixed |

Counters live in Redis. If Redis is unreachable the feature fails closed (`reason: unavailable`); local job results are unaffected. A cache hit spends no budget. Refusal reasons: `disabled`, `not_configured`, `no_profile`, `cooldown`, `user_limit`, `budget_exhausted`, `unavailable`, `provider_error`.

### Owner setup

1. Pick a provider. In `.env` set `WEB_SEARCH_PROVIDER=searxng` and `WEB_SEARCH_SEARXNG_URL=...`, or `WEB_SEARCH_PROVIDER=brave` and `BRAVE_SEARCH_API_KEY=...` (never paste the key into chat or commit it).
2. Leave `WEB_SEARCH_PROVIDER_ALLOWS_STORAGE=false` unless your plan or your own SearXNG allows keeping results.
3. Raise `WEB_SEARCH_DAILY_BUDGET` if your plan allows more than 100 calls a day.
4. Restart the API. Each job seeker then opts in with `PUT /jobs/web-discovery/settings`; admins review candidates under `/admin/discovered-boards`.
5. Apply migration `0020_web_discovery` with the usual `make db-migrate`.
