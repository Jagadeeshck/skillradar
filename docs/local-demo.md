# Local demos and POCs

SkillRadar currently has two local demonstration workflows:

1. **Job intelligence demo** — sample jobs, dashboard data, resume analysis, recommendations, and the `jobs-v1` Elasticsearch index.
2. **Recruiter people-search POC** — synthetic candidate profiles, the `candidate-profiles-v1` index, recruiter filters, facets, geo/range search, and `search_after` pagination.

## Choose the workflow

Run the job intelligence demo:

```bash
make demo
```

Run the recruiter people-search POC:

```bash
make people-search-poc
```

For the complete people-search walkthrough, request examples, limitations, and acceptance checklist, see [`people-search-poc-start.md`](people-search-poc-start.md).

## One-command spin-up (`make up`)
```bash
make up
```
`make up` runs `scripts/up.sh`. It is idempotent and honours `COMPOSE_PROJECT_NAME`, `COMPOSE_FILE`, `API_URL`, `HOST_ELASTICSEARCH_URL` and `SUPABASE_URL`. Order of steps:
1. Checks that `docker` (with a running daemon), `npx` and `python3` exist. Creates `.env` from `.env.example` only when missing, and creates the `dataobs-poc` Docker network when missing.
2. `docker compose up -d --build`, then waits for `GET /health` and Elasticsearch.
3. `python -m app.scripts.db_migrate` (also runs at API startup, so it normally reports `already_current`).
4. Starts local Supabase with `npx supabase@3.8.0 start` only when `$SUPABASE_URL/auth/v1/health` is unreachable. A running Supabase is never restarted. `SKIP_SUPABASE_START=1` skips this.
5. `python -m app.scripts.bootstrap_demo` creates the demo admin, job seeker and recruiter (see [`auth-and-roles.md`](auth-and-roles.md#demo-accounts)).
6. Seeds learning resources, company boards and the 10 sample jobs, ensures the candidate index exists, and loads the four synthetic people-search candidates with `scripts/load-people-search-poc.sh`.
7. Starts one real ingestion run in the background (`run_scheduled_ingestion`, log in the API container at `/tmp/ingestion-first-run.log`). `SKIP_INGESTION=1` skips it.
8. Runs `scripts/smoke_demo_users.py` (each demo user signs in and role-guarded routes are checked) and `scripts/smoke-test.sh`, then prints the URLs and logins.

Ingestion timing measured on a scratch stack: the first run is long. On a scratch stack with an empty database it was still running after 20 minutes, with the job count growing from 10 (sample jobs) to about 3,760 in that time, and the finish time was not captured. Jobs appear during the run, so the web app shows data within the first minutes. Follow it with `docker compose exec api tail -f /tmp/ingestion-first-run.log` (the log is noisy; watch the job count in the dashboard instead).

Demo logins (local only; the password is `DEMO_USER_PASSWORD`, default `DemoPass123!`): `demo.admin@example.com`, `demo.seeker@example.com`, `demo.recruiter@example.com`. To re-create only these logins run `make bootstrap-demo`.

### Reset
`make reset-demo` prints the Compose project name and its volumes, then requires you to type the project name (or `CONFIRM=<project>` for non-interactive use) before it runs `docker compose down -v --remove-orphans`. Supabase data is removed only with `RESET_SUPABASE=yes` (`npx supabase@3.8.0 stop --no-backup`). After a reset, `make up` rebuilds everything.

### Troubleshooting `make up`
- `refused: ...` from the bootstrap (exit code 2): `APP_ENV` is not `local`, `SUPABASE_URL` is not a local host, `DEMO_USER_PASSWORD` is shorter than 8 characters or the publishable key is missing.
- `email confirmation is required`: set `enable_confirmations = false` for email in `supabase/config.jsonc` and restart Supabase.
- `password differs, left unchanged`: the account already exists with another password. The bootstrap never resets it, and it does not create the API row for that account. Sign in with the existing password, or remove the user in Supabase Studio (<http://127.0.0.1:54323>) and run `make bootstrap-demo`.
- If you removed Supabase data but kept the database volume, `users` can hold stale demo rows for the old Supabase ids. They are harmless; the new accounts get new rows.
- `make demo` stays the lighter flow below. It does not start Supabase or create logins.

## Sign in first
`make up` already created demo logins (see above). Otherwise, resume analysis and recommendations need a signed-in job seeker, and people search needs a recruiter. Run `make supabase-up`, open <http://localhost:3000/signup>, and create a user (no email confirmation locally). See [`auth-and-roles.md`](auth-and-roles.md). Use synthetic resumes only. `make ollama-pull` is optional.
## Start the full job intelligence demo

```bash
make demo
```

`make demo` runs `scripts/start-local-demo.sh`, which:

1. Creates `.env` from `.env.example` if `.env` does not exist.
2. Starts the Docker Compose services with `docker compose up -d --build`.
3. Waits for the API health endpoint at `http://localhost:8000/health`.
4. Waits for host Elasticsearch at `http://localhost:9201`.
5. Seeds sample jobs with `docker compose exec api python -m app.scripts.seed` (`POST /seed` is admin-only).
6. Verifies jobs, dashboard stats, and the `jobs-v1` Elasticsearch index.

When it passes, open:

- Web: <http://localhost:3000>
- API docs: <http://localhost:8000/docs>
- Elasticsearch: <http://localhost:9201>

## Start the recruiter people-search POC

```bash
make people-search-poc
```

`make people-search-poc` runs `scripts/start-people-search-poc.sh`, which:

1. Starts the same local Docker Compose stack.
2. Waits for FastAPI and Elasticsearch.
3. Verifies `GET /people-search/capabilities`.
4. Verifies `candidate-profiles-v1` and the `candidate-profiles` alias.
5. Indexes four synthetic candidate profiles.
6. Calls `POST /people-search/query` with lexical, skill, country, experience, and facet requirements.
7. Confirms expected candidates and skill facet buckets are returned.

Useful endpoints:

- Capabilities: <http://localhost:8000/people-search/capabilities>
- Search API: `POST http://localhost:8000/people-search/query`
- API docs: <http://localhost:8000/docs>
- Candidate alias: <http://localhost:9201/_alias/candidate-profiles>

The POC validates the current Phase 0 search foundation. It does not validate production ingestion, authentication, tenant isolation, deletion propagation, 200-million-profile scale, or production semantic relevance.

## Seed sample jobs

Seed from inside the Docker Compose API container:

```bash
make seed
```

This runs:

```bash
docker compose exec api python -m app.scripts.seed
```

`POST /seed` requires the `admin` role. To call it or other admin routes, grant a user the role with `make grant-role USER_ID=<uuid> ROLE=admin` and send that user's bearer token.

This is the safest default for Docker-based local testing because the API container can resolve the Compose PostgreSQL hostname `postgres`.

## Seed sample jobs

Seed inside the running API container:

```bash
make seed
```

This runs:

```bash
docker compose exec api python -m app.scripts.seed
```

The seed workflow is idempotent for the sample data: repeated runs update existing sample jobs matched by company and title instead of creating duplicates.

## Real jobs, scheduler and Phase 3 data
Environment variables are in `.env.example` (Phase 3 section in the README). Steps:
1. `make seed-boards` loads the company board registry (39 public boards). `make seed-resources` loads the learning catalog (76 free resources).
2. The Compose `worker` service runs Celery with beat. With `INGESTION_SCHEDULE_ENABLED=true` (the default) it ingests all enabled boards every `INGESTION_INTERVAL_MINUTES` (default 360). Check it with `make logs-api` and `docker compose logs worker`. To ingest one board by hand, use `/admin/company-boards` or `POST /ingestion/runs` as an admin.
3. Optional Adzuna: set `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` and read the terms note in `docs/job-source-strategy.md` first.
4. Open <http://localhost:3000/> for the public market page. Until real jobs are loaded it shows an empty state. The seeded sample jobs are mock or demo data and are not counted.
## Database schema
Alembic is the only schema writer outside tests. The API calls `upgrade_or_adopt` at startup under a Postgres advisory lock, so concurrent starts do not race. `make db-migrate` runs the same code on demand (`python -m app.scripts.db_migrate --check` reports `would_migrate`, `would_adopt` or `already_current` without changing anything). Set `DB_AUTO_MIGRATE=false` to disable the startup step. Migrations 0014 to 0016 are idempotent and backfill NULLs before adding NOT NULL, so a `create_all` database stamped at 0013 upgrades cleanly. `APP_ENV` defaults to `local`; production deployments must set it explicitly (the API logs a warning at startup when it is unset).
## Phase 6 upgrade runbook
Run these once after merging Phase 6 (nothing here was run against your database during development):
1. Migrations apply by themselves when the API starts (`DB_AUTO_MIGRATE=true`), or run `make db-migrate`. A database built by the older `create_all` startup is adopted: missing tables, columns and indexes are added, then it is stamped at head. A database that differs in any other way is refused and left unchanged.
2. `docker compose exec api python -m app.scripts.backfill_companies --apply` (run without `--apply` first for a dry-run report).
3. Optional semantic search: install `services/api/requirements-ai.txt` in the api image or on the host, then `docker compose exec api python -m app.scripts.reindex_jobs`. Without it search stays keyword-only. See [`semantic-search.md`](semantic-search.md).
4. `make smoke-test`.
Company data and reviews are described in [`company-profiles.md`](company-profiles.md). The Profile page needs no setup; it is generated from your resume.
## Verify jobs

```bash
curl http://localhost:8000/jobs
```

You should see the sample jobs, each with `status` set to `open`.

## Verify people search manually

After running `make people-search-poc`:

```bash
curl -s -X POST http://localhost:8000/people-search/query \
  -H 'Content-Type: application/json' \
  -d '{
    "skills": {
      "include": ["Elasticsearch"],
      "operator": "and",
      "match_mode": "exact"
    },
    "countries": {
      "include": ["UK"],
      "operator": "or",
      "match_mode": "exact"
    },
    "include_facets": true
  }' | python3 -m json.tool
```

Expected results include synthetic profiles `candidate-poc-001` and `candidate-poc-002`, plus skill facet buckets.

## Verify recommendations

1. Open <http://localhost:3000/resume>.
2. Upload a safe synthetic resume file.
3. SkillRadar analyses the resume and requests job recommendations from the seeded open jobs.

If no open jobs are loaded, the resume page shows an empty state with a link to `/jobs` and instructions to run `make seed` or `make demo` before analysing again.

## Optional local DataObs Fleet enrollment

When using `docker-compose.elastic-agent.yml` with a local DataObs Fleet Server exposed over HTTP, configure Elastic Agent enrollment with the DataObs Fleet URL and enrollment token:

```env
FLEET_ENROLL=1
FLEET_URL=http://host.docker.internal:8220
FLEET_ENROLLMENT_TOKEN=<token>
FLEET_INSECURE=true
```

`FLEET_INSECURE=true` is only for local POC Fleet Server endpoints that use HTTP. Production Fleet Server endpoints should use HTTPS and trusted certificates.

## Troubleshooting

- If the dashboard has no jobs, run `make seed`.
- If the people-search POC fails before indexing, check `docker compose logs api` and `docker compose logs elasticsearch`.
- If the candidate alias is missing, restart the API with `docker compose restart api` so the startup hook can recreate the local index and alias.
- If exact candidate filters return no matches, confirm the denormalized fields such as `skill_names`, `current_company_names`, `current_title_names`, `country`, and `city` are populated.
- If `make demo` reports false failures for seeding, `/jobs`, or dashboard stats even though API responses show jobs, check that `python3` is installed for the script's JSON validation.
- To force the Python executable used by either demo script, run `PYTHON_BIN=python3 make demo` or `PYTHON_BIN=python3 make people-search-poc`.
- If seed fails from the host, use `docker compose exec api python -m app.scripts.seed`.
- Host Elasticsearch is `http://localhost:9201`.
- Container Elasticsearch is `http://elasticsearch:9201`.
- `API_INTERNAL_URL` must be `http://api:8000` in Docker.
- `NEXT_PUBLIC_API_URL` must be `http://localhost:8000` for browser calls.
- Do not change the API container Elasticsearch URL to `localhost:9201`; keep Docker-internal Elasticsearch as `http://elasticsearch:9201`.
- If Elasticsearch is running but the API cannot index, check that `docker-compose.yml` sets `http.port: 9201`, `ports` is `"9201:9201"`, `ELASTICSEARCH_URL` is `http://elasticsearch:9201`, and host `curl` commands use `http://localhost:9201`.

## Version baseline (Elastic 9.6, Postgres 19, Redis 8)
- Compose runs Elasticsearch 9.6.0 and Elastic Agent 9.6.0 (same tag). Kibana and APM Server are not part of this repo's compose; they run in the external `dataobs-poc` stack and must also be 9.6.x.
- The API image uses Python 3.15 and the `elasticsearch` Python client 9.6.x (client major must match the server major, 9).
- Postgres moved from 16 to 19. The image data layout changed in 18+, so the volume now mounts at `/var/lib/postgresql` (not `/var/lib/postgresql/data`). A `postgres_data` volume created by Postgres 16 will not start. Either recreate it with `docker compose down -v` (this deletes the local dev database) or dump the data first with `pg_dump` and restore it into the new container.

## Recommendations on a fresh stack
Search, `GET /jobs/fit` and the profile `recommended_jobs` list real (live-source) jobs only. The seeded sample jobs are hidden, so the demo seeker has no fit results or recommendations until the first ingestion run finishes. The smoke scripts check sign-in and role guards, not fit data.
