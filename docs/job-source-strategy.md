# SkillRadar job source strategy

## Vision

SkillRadar will ingest global job opportunities from compliant, observable sources and normalise them into a single job model for classification, search, and recommendations.

## Provider architecture

Each connector implements `JobSourceProvider` with three phases:

1. `fetch(config)` obtains an allowed feed, file, API response, or mock payload.
2. `parse(fetch_result)` converts provider payloads into raw job postings.
3. `normalise(raw_jobs)` maps raw postings to the SkillRadar normalised job model.

Every run is traced with Elastic APM and emits ECS business events for fetch, parse, dedupe, persist, index, completion, and failure.

## Supported POC providers

- Greenhouse: public ATS feed or configured URL/token.
- Lever: public ATS feed or configured company slug.
- Ashby: framework placeholder for approved feeds/public ATS API sources.
- SmartRecruiters: framework placeholder for approved feeds/public ATS API sources.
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
- Scheduler selects enabled approved sources and records every run.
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
