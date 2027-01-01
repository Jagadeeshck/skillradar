# Job feed ingestion

SkillRadar ingestion is built into the FastAPI service for the first production-shaped MVP. It fetches terms-compliant public ATS/job feeds, normalizes jobs, persists them, runs the existing classifier, and indexes jobs into Elasticsearch when Elasticsearch is available.

## Compliance rule

Do **not** scrape LinkedIn, Indeed, Glassdoor, Dice, or other restricted job boards. Use only:

- Public ATS-style JSON endpoints such as Greenhouse and Lever.
- Public API-style feeds that do not require authentication and can be used respectfully, such as RemoteOK with a User-Agent and non-aggressive polling.
- Manually supplied job URLs only where the source allows that use.
- Paid or partner APIs where terms explicitly allow the intended use.

## Supported sources

### Greenhouse

Endpoint pattern:

```text
https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true
```

Example request:

```bash
curl -X POST http://localhost:8000/ingestion/runs \
  -H 'Content-Type: application/json' \
  -d '{
    "source": "greenhouse",
    "config": {
      "board_token": "elastic",
      "company_name": "Elastic"
    }
  }'
```

### Lever

Endpoint pattern:

```text
https://api.lever.co/v0/postings/{company}?mode=json
```

Example request:

```bash
curl -X POST http://localhost:8000/ingestion/runs \
  -H 'Content-Type: application/json' \
  -d '{
    "source": "lever",
    "config": {
      "company": "example-company",
      "company_name": "Example Company"
    }
  }'
```

### RemoteOK

RemoteOK is implemented as an optional public API-style remote job feed. SkillRadar sets a User-Agent and the connector must be used respectfully; do not poll aggressively.

Example request:

```bash
curl -X POST http://localhost:8000/ingestion/runs \
  -H 'Content-Type: application/json' \
  -d '{
    "source": "remoteok",
    "config": {
      "tag": "contract"
    }
  }'
```

### Ashby, SmartRecruiters, Workable
Public career-page APIs, configured with `board_id` (the company's board token or id; SmartRecruiters ids are case-sensitive). `board_id` must match `^[A-Za-z0-9._-]{1,100}$`. Ashby, SmartRecruiters and Workable also still accept the structured CSV/JSON modes. Example: `{"source": "ashby", "config": {"board_id": "multiverse"}}`.
### Adzuna
Needs `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`. Without them the run is recorded with `status="skipped"` and `error_message="not_configured"`; it does not count as a source failure. Countries come from `ADZUNA_COUNTRIES` (default `gb,de,nl,fr,es,pl`; Ireland is not an Adzuna country), `ADZUNA_MAX_PAGES` pages each, with at least 2.5 s between calls. Predicted salaries (`salary_is_predicted=1`) are discarded. Credentials are never logged and the `httpx` and `httpcore` loggers are set to WARNING because httpx logs full URLs at INFO.
## Company board registry and scheduler
- `services/api/app/data/company_boards.json` lists 39 verified public boards (provider, board_id, company_name, region_hint, enabled, notes). `make seed-boards` loads it into the `company_boards` table when the table is empty. Admins manage boards through `/admin/company-boards` (list, create, patch, delete, verify). `python -m app.scripts.verify_company_boards` probes every board and exits non-zero when one is not public. Boards that returned 404 or no jobs are not committed.
- The Celery task `skillradar.run_scheduled_ingestion` runs enabled boards one after another with `INGESTION_REQUEST_DELAY_SECONDS` between them, then Adzuna when configured. It takes a Redis lock (`SET NX`, TTL equal to the interval), so runs do not overlap. One failing board does not stop the others, and a board with 5 consecutive failures is disabled. The beat entry `run-scheduled-ingestion` exists only when `INGESTION_SCHEDULE_ENABLED=true` (the default is true). `INGESTION_INTERVAL_MINUTES` defaults to 360 and is clamped to at least 15. Run it locally with the Compose `worker` service (`celery ... worker --beat`).
- The shared HTTP helper (`ingestion/http.py`) sets the `INGESTION_USER_AGENT`, throttles per host, retries 429 and 5xx up to 2 times honouring `Retry-After`, and never puts the query string into error messages.
## Normalization and dedup
All providers pass through `ingestion/normalize.py` (called from `service.py` before upsert).
- **Employment type**: `permanent, contract, freelance, part_time, internship, unknown`. Fixed-term, temporary and interim map to `contract`. Structured fields and the title are checked first. The description counts only for strict phrases ("fixed-term contract", "day rate", "outside IR35", "6 month contract").
- **Work mode** (`work_mode`): `remote, hybrid, onsite, unknown`, from the provider flag, then `detect_remote_policy`. The older `remote_policy` column is unchanged.
- **Salary**: periods normalize to annual (year 1, month 12, week 52, day 220, hour 1820) into `salary_min_annual` and `salary_max_annual`, with currency symbols mapped to codes. The stated numbers and `salary_period` are kept. Values outside 10,000 to 1,000,000 a year are dropped, and min greater than max is swapped. `salary_source` is `structured` (provider field) or `text` (a currency symbol or code next to a number in the description).
- **Region**: each job gets `country_code` and `region` from `services/regions.py`. Live-source jobs outside `INGESTION_REGIONS` are dropped. Mock, imported and demo rows are never dropped.
- **Dedup**: within a source, `(source, external_job_id)` then `content_hash`, unchanged. Across sources, `dedup_key = sha256(company_slug | title_slug | location_slug)`; a job whose key matches an open job from another source seen in the last 45 days is not inserted. The first-seen row stays canonical, gets missing salary fields filled, takes an ATS `apply_url` over an aggregator one, and records the other source in `duplicate_sources`. Priority: ATS over Adzuna over RemoteOK.
- **Stale closure**: jobs without a board key or external id (aggregators such as RemoteOK and Adzuna, imports) keep the old rule: after a successful run that returned at least one job, open jobs of the same source and companies with `last_seen_at` older than `JOB_STALE_AFTER_DAYS` (default 14) are closed. Board jobs use the reconciliation below.
- **Data origin**: `JobRead.data_origin` is `live` (real sources), `mock` (`mock_*`, `global_banks_watchlist`), `imported` (csv, json) or `demo` (`manual`).
## Job freshness (reconciliation)

Every board run (`board_key` = `<provider>:<board_id>`, set by the scheduler) reconciles that board's jobs against what the provider listed.

- A board fetch counts only when it is complete. SmartRecruiters reports `metadata.complete=false` when the `max_postings` cap is hit or pagination stops early; Greenhouse, Lever, Ashby and Workable return the whole board in one request.
- Nothing closes after a failed, incomplete or empty fetch, or when the fetch lists fewer jobs than `JOB_CLOSE_MIN_FETCH_FRACTION` (0.5) of the board's open jobs. The run records `complete` and `skipped_reason` (`incomplete_fetch`, `empty_fetch`, `small_fetch`) and no miss is counted.
- A listed job gets `missed_runs=0` and is reopened if it was closed (`closed_at`, `closed_reason` and `closed_date` cleared, counted in `jobs_reopened`). Region-filtered postings still count as listed.
- An unlisted open job gets `missed_runs += 1`. It closes (`closed_reason='removed'`, `closed_at` set) only when `missed_runs >= JOB_CLOSE_AFTER_MISSES` (2) and `last_seen_at` is older than `JOB_CLOSE_GRACE_HOURS` (20). A cross-source duplicate that refreshes `last_seen_at` therefore keeps the canonical job open.
- At most `max(3, JOB_CLOSE_MAX_FRACTION * open jobs)` (0.4) close per board run.
- Backstop: after a scheduled pass in which at least one board succeeded, open jobs of disabled or failing boards not seen for `JOB_EXPIRE_AFTER_DAYS` (30) close with `closed_reason='expired'`.

| Setting | Default |
|---|---|
| `JOB_CLOSE_AFTER_MISSES` | 2 |
| `JOB_CLOSE_GRACE_HOURS` | 20 |
| `JOB_CLOSE_MAX_FRACTION` | 0.4 |
| `JOB_CLOSE_MIN_FETCH_FRACTION` | 0.5 |
| `JOB_EXPIRE_AFTER_DAYS` | 30 |

Elasticsearch holds open jobs only. Closing a job deletes its document from `jobs-v2` (and `jobs-v1` when it exists; a 404 is ignored). Closed jobs are not re-indexed. At the end of each scheduled pass, jobs closed in the last 7 days are deleted again in case an earlier delete failed. `python -m app.scripts.reindex_jobs` indexes and counts open jobs only.

Migration `0019_job_freshness` adds the columns. It is written but must be applied by the owner (`alembic upgrade head`).

### Catching up when Docker was off

The beat interval restarts every time the worker starts, so a stack that is only up for a few hours at a time could never reach 360 minutes. Two things cover this:

- **Catch-up on worker start.** When the Celery worker is ready it looks at the newest `ingestion_batches` row with status `completed` or `partial`. If there is none, or it finished more than `INGESTION_CATCHUP_AFTER_HOURS` (default 24) ago, it queues one `run_scheduled_ingestion(trigger="catchup")` with a 90 second countdown so the stack can warm up. Nothing is queued when the last pass is recent or `INGESTION_SCHEDULE_ENABLED=false`. The Redis lock stops a catch-up from overlapping a beat run (the loser writes a `locked` batch row and does nothing). The start-up check never raises; a failure logs only the exception class.
- **Start-order race with migrations.** The API applies Alembic migrations at startup while the worker may start first. Before the start-up check, the worker (in a background thread) polls `alembic_version` against the code's head for up to 2 minutes (2s backoff doubling to 15s). It never runs migrations and never writes. Logs: `waiting for schema migrations to finish`, then either `schema at head after N checks` or `gave up waiting for schema after N checks over Ns: <reason>` (the reason is `schema behind code head` or `database not ready (<ExceptionClass>)`). Errors after the schema is ready, such as a failing query or broker, still log `ingestion catch-up check failed: <ExceptionClass>`.
- **Hourly fallback.** When `INGESTION_SCHEDULE_ENABLED` is true, beat also runs `skillradar.ingestion_catchup_check` every hour. It does one schema check (skips with a warning when behind) and then the same catch-up check, so a missed start-up check is retried within an hour. Other beat tasks repeat on their own interval and the worker has no other start-up hooks, so they need no extra handling.
- **Schedule is on by default.** `INGESTION_SCHEDULE_ENABLED` now defaults to true (interval stays 360 minutes). Set it to false to switch off both the beat entry and the catch-up.

### Batches and health

Each pass writes one `ingestion_batches` row: trigger (`scheduled`, `catchup`, `manual`), start and finish times, status (`running`, `completed`, `partial` when some boards failed, `failed` when all did, `locked`), board counts (total, ok, failed, skipped for incomplete fetches, suspicious for empty or small fetches) and job counts (seen, created, updated, closed, reopened, ES deletes sent). Per-board detail stays in `ingestion_runs`.

- `GET /jobs/freshness` (public, rate limited): `last_successful_ingestion_at`, `open_jobs`, and per provider `fresh` (a board completed within 36 hours), `stale`, or `failing` (every enabled board failed on its last run).
- `GET /admin/ingestion/health` (admin only): last 20 batches, a per-board table (last run, last complete fetch, job count, status, consecutive failures, enabled, skipped reason), open and closed job counts (closed in 24 hours and 7 days), the Elasticsearch open-document count next to the Postgres open count (`null` when Elasticsearch cannot be reached) and the catch-up state.
- `GET /jobs` lists open jobs only; `include_closed=true` is admin only. `GET /jobs/{id}` still returns closed jobs, and `JobRead` carries `last_seen_at`, `closed_at` and `closed_reason`. Saved and applied jobs in `/applications` and the agent queue show the job as closed to their owner. Search, fit, recommendations, insights, alerts and the agent shortlist only use open jobs.

Migration `0019_job_freshness` also creates `ingestion_batches`.

## Discovered boards

Boards found by own discovery (`python -m app.scripts.discover_boards`, free: company homepages, Common Crawl, slug guesses, each validated against the public jobs API) or through opt-in web discovery enter `company_boards` as `origin=discovered`, `review_status=pending`, disabled. Scheduled ingestion only reads boards with `review_status=approved`, so a candidate is ingested only after an admin approves it (the approval probes the board's public API first). See "Web discovery" in [job-source-strategy.md](job-source-strategy.md).

## API endpoints

- `POST /ingestion/runs` starts a synchronous MVP ingestion run and returns run metadata.
- `GET /ingestion/runs` returns recent runs.
- `GET /ingestion/runs/{run_id}` returns a single run.

Response fields include `status`, `jobs_found`, `jobs_created`, `jobs_updated`, `error_message`, `started_at`, and `completed_at`.

## Local workflow

1. Start the local stack:

   ```bash
   make dev
   ```

2. Open API docs at <http://localhost:8000/docs> or submit a `curl` request above.
3. Open the web ingestion page at <http://localhost:3000/ingestion>.
4. Open <http://localhost:3000/jobs> to see ingested and classified jobs.

## How ingestion feeds recommendations

Each normalized job is upserted into PostgreSQL, assigned to a `Company`, classified by the existing `classify_job()` service, and stored with `Skill`/`JobSkill` rows. The resume recommendation endpoint reads open jobs and their classified skills, so newly ingested jobs automatically become candidates for `/recommendations/jobs` after ingestion completes.

Elasticsearch indexing is best-effort. If Elasticsearch is unavailable, ingestion still completes and the jobs remain available through PostgreSQL-backed API endpoints.

## Remote contract fit signals

The MVP detects and stores basic remote policy and employment type values, including `remote_worldwide`, `remote_us_only`, `remote_uk`, `hybrid`, `onsite`, `unknown`, `contract`, `permanent`, `temporary`, and `internship`. It also appends description flags for contractor constraints such as W2 only, US citizens only, green card only, clearance required, continental US only, and no C2C.

## Future roadmap

- Queue ingestion runs with Celery and source-specific rate limits.
- Add paid/partner APIs such as TheirStack, Coresignal, or other licensed feeds.
- Track rate trends, skill demand, market radar dashboards, and hiring velocity.
- Add source audit metadata and alerting for connector failures.
- Add an application tracker tied to saved jobs and recommendation outcomes.
