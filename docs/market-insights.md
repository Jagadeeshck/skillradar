# Market insights

The home page (`/` on web, the Market tab on mobile) shows a public view of the UK and European tech job market. It reads the unauthenticated `GET /insights/*` API. All figures are computed in PostgreSQL from real jobs only.

## What counts as real data

Only these sources feed insights: `greenhouse`, `lever`, `ashby`, `smartrecruiters`, `workable`, `adzuna`, `remoteok`. Mock providers, `manual`, `csv_import`, `json_import` and `global_banks_watchlist` are excluded. Jobs hidden by cross-source dedup (see [`job-feed-ingestion.md`](job-feed-ingestion.md)) are not counted twice. Every response carries `data_status` with `real_jobs_count`, `last_ingested_at` and any `attribution` entries (Adzuna and Remote OK when open jobs from those sources exist).

## Regions

`app/services/regions.py` holds the registry: `uk` (GB) and `eu` (DE, NL, IE, FR, ES, PL and the other EU/EEA countries plus CH). Query values: `region=uk|eu|all` (default `all`) and `country=<ISO-2 in the registry>`. Adding a region is one registry entry. Ingestion keeps a live job only when its country is in `INGESTION_REGIONS` (default `uk,eu`) or cannot be resolved.

## Percent scales
Every percent field in `/insights/*` and `/skills/demand` (`share`, `salary_disclosed_share`, `remote_share`, `contract_share`, `current_share`, `previous_share`, `pct`) is a percent on a 0..100 scale (25.8 means 25.8%), and `change_pp` is a difference of two such values in percentage points. The API schemas enforce 0..100 (`change_pp` -100..100). Other API shares (`remote_share` on companies, benefit and work mode shares, career path share, agent rates, match scores) are 0..1 fractions. Clients format both through `packages/shared/src/percent.ts`: `formatPercent` for 0..100 (one decimal, clamped), `formatFractionPercent` / `fractionToPercent` for 0..1, and `formatPointChange` for deltas. Bars on share cards are drawn against 100%, so the bar width matches the printed number.
## Definitions

- **Event date**: `COALESCE(posted_date, first_seen_at::date)`, capped at today.
- **Trend windows**: `window_days` is 30, 60 or 90. The current window is the last `window_days` days. The previous window is the same length directly before it.
- **Skill share**: jobs with the skill divided by all real, canonical jobs in the window. Rising skills are ranked by the change in share in percentage points (`change_pp`), then by relative growth. A skill needs at least 10 jobs in the current window.
- **Trend not available**: when the previous window has fewer than 30 jobs, `trend_available` is `false`, `change_pp` is null and the label reads "Most in demand (trend needs more history)". Items are then ranked by current share.
- **Role trends**: same method on `Job.role_family`.
- **Hot job**: an open, canonical, real job with an event date in the last 14 days. Score `0.40*recency + 0.30*skill_demand + 0.20*salary_disclosed + 0.10*company_volume`. `recency = 1 - age_days/14`. `skill_demand` is the mean current-window share of the job's skills divided by the largest share. `company_volume = min(1, ln(1+open_jobs)/ln(51))`. The 500 most recent jobs are scored and the top `limit` (default 10, max 25) are returned.
- **Remote jobs**: `work_mode = remote`; `remote_share` and `contract_share` are their share of all open jobs. **Contract jobs**: `employment_type = contract` only (fixed-term, temporary and interim map to contract during normalization; freelance is separate).
- **Top companies**: open jobs per company, with the remote count.

## Salaries

- Only jobs with `salary_source` of `structured` or `text` count. Adzuna predicted salaries are discarded at ingestion and never stored.
- Periods normalize to annual: year x1, month x12, week x52, day x220, hour x1820. Annual values outside 10,000 to 1,000,000 are dropped as parse errors.
- Statistics are `percentile_cont` (p25, median, p75) over annualized midpoints, grouped by `role`, `skill` or `country` and always by currency. There is no currency conversion.
- `MIN_SALARY_SAMPLE` (default 5). Below it the item has `status="insufficient_data"` and no numbers. The UI shows "Not enough data (n of 5)".
- Default `employment_type` is `permanent`. `role` accepts known role families and `skill` accepts taxonomy skill names. Anything else is a 422, which also bounds the cache key space.

## Cache and rate limits

- Aggregation runs in PostgreSQL. Results are cached in Redis under `skillradar:insights:{schema_version}.{data_version}:{endpoint}:{sha1(params)}`. The data version is a Redis counter bumped after every ingestion run, so new data shows up without waiting for a TTL. The schema version (`SCHEMA_VERSION` in `insights_cache.py`) is bumped whenever a payload shape changes, so entries cached by older code are never read after a deploy; they expire by TTL. Responses also carry `Cache-Control: public, s-maxage=300`, so a CDN can serve the previous shape for up to 5 minutes after a deploy. If Redis is down, results are computed directly.
- TTLs: overview 600 s, hot jobs 600 s, remote and contract lists 600 s, top companies 1800 s, skill and role trends 3600 s, salaries 3600 s.
- Public routes are limited to `PUBLIC_RATE_LIMIT_PER_MINUTE` (default 120) per client IP, returning 429 with `Retry-After`. Counters live in Redis with an in-process fallback. The client IP is the socket address, or the last `X-Forwarded-For` entry only when `TRUST_PROXY_HEADERS=true`. Keys use a hash of the IP and no IP is logged by this limiter.
- Responses send `Cache-Control: public, max-age=60, s-maxage=300`. The Next.js home page fetches with `next: { revalidate: 300 }`, so the web server, not each visitor, uses the per-IP budget.

## Adzuna attribution and licence

Jobs from Adzuna show "Jobs by Adzuna" with a link on job pages and the insights footer (`source_attribution`). Read the terms note in [`job-source-strategy.md`](job-source-strategy.md) before enabling Adzuna: publishing aggregate figures derived from Adzuna listings can need a commercial licence.

## Not verified

Real Redis behavior, behavior behind a reverse proxy, salary statistics on large real data sets, and query performance on a large `jobs` table were tested only with seeded rows and a fake Redis.

## Remote OK attribution

Open Remote OK jobs add "Jobs via Remote OK" (link to remoteok.com) to `data_status.attribution`, and Remote OK job pages link the job's own Remote OK page as the source. Remote OK's terms ask for a followed link back and a mention of Remote OK as the source, so these links use `rel="noopener"` without `nofollow` or `noreferrer`. The Remote OK logo is not used. The mobile Market screen lists the attribution text.
