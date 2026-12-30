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
