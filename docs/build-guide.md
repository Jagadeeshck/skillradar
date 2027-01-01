# Build guide

How to build and run SkillRadar on your own machine, for free. This page describes commands only. Every command below comes from the `Makefile`, `scripts/up.sh`, `docker-compose.yml` or a package `package.json` in this repository.

SkillRadar has no funding, so the default set-up uses only free, local parts: Docker Compose, a local Supabase stack for sign-in, Elasticsearch as the search and vector store, and an optional local Ollama model. Nothing here needs a paid key.

## Prerequisites

| Tool | Needed for | Source in the repository |
| --- | --- | --- |
| Docker with Compose v2 | The API, worker, web app, PostgreSQL, Redis and Elasticsearch | `docker-compose.yml` |
| Node.js 24 or later and pnpm 12.31.0 | Web app, mobile app, extension, shared package, local Supabase CLI (`npx`) | `package.json` (`engines`, `packageManager`), `scripts/up.sh` |
| Python 3 | `scripts/up.sh` checks for it; the licence script runs with it. The API itself runs in the `python:3.15-slim` image | `scripts/up.sh`, `infra/docker/api.Dockerfile` |
| Ollama (optional) | Local language model for resume parsing; without it the rules parser is used | `.env.example`, `make ollama-pull` |

`scripts/up.sh` stops early with a clear message if Docker, the Docker daemon, `npx` or `python3` is missing.

## Local-first free run with Docker Compose

`docker-compose.yml` defines these services:

| Service | Image or build | Host port |
| --- | --- | --- |
| `api` | Built from `services/api` (FastAPI, Uvicorn) | 8000 |
| `worker` | Same image, runs `celery -A app.workers.celery_app worker --beat` | none |
| `web` | Built from `infra/docker/web.Dockerfile` (Next.js) | 3000 |
| `postgres` | `postgres:19-alpine` | `POSTGRES_HOST_PORT`, default 5432 |
| `redis` | `redis:8-alpine` | 6379 |
| `elasticsearch` | `elasticsearch:9.6.0`, single node, security off for local use | 9201 |
| `searxng` | Profile `searxng-dev` only, not started by default | 127.0.0.1:8888 |

Elasticsearch is the only vector store. The `jobs-v2` index holds a dense vector field `embedding` (cosine similarity, dimension from `SEARCH_EMBEDDING_DIM`, default 384) produced by the local `BAAI/bge-small-en-v1.5` model. PostgreSQL holds relational data only and has no vector extension. See [`architecture.md`](architecture.md) and [`data-model.md`](data-model.md).

Supabase (sign-in) and Ollama run on the host, not in Compose. The containers reach them through `host.docker.internal`.

The `api` and `web` containers also join an external Docker network called `dataobs-poc`. `scripts/up.sh` creates it if it does not exist.

### One command

```bash
make up
```

`make up` runs `scripts/up.sh`, which, in this order:

1. Checks Docker, `npx` and `python3`.
2. Copies `.env.example` to `.env` if `.env` does not exist. An existing `.env` is left unchanged.
3. Creates the `dataobs-poc` Docker network if needed.
4. Runs `docker compose up -d --build` and waits for the API health URL and Elasticsearch.
5. Brings the database schema to the Alembic head.
6. Starts local Supabase with `npx supabase@3.8.0 start` unless it already answers.
7. Creates local-only demo logins (admin, job seeker, recruiter).
8. Seeds the learning resources, the company board registry and the sample jobs, creates the people-search index and loads the synthetic candidates.
9. Starts one job-feed ingestion run in the background, unless `SKIP_INGESTION` is set.
10. Runs smoke checks and prints the URLs.

Search, fit and profile recommendations use live-source jobs only, so they stay empty until the first ingestion run has produced jobs. The script says this on exit.

After `make up`:

| What | Address |
| --- | --- |
| Web app | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/docs |
| Elasticsearch | http://localhost:9201 |
| Supabase API | http://127.0.0.1:54321 (Studio at http://127.0.0.1:54323) |

The demo logins use the addresses in `DEMO_ADMIN_EMAIL`, `DEMO_SEEKER_EMAIL` and `DEMO_RECRUITER_EMAIL`, and the password in `DEMO_USER_PASSWORD`. They are local-only: the bootstrap refuses to run unless `APP_ENV=local` and the Supabase URL is a local host. Never reuse that password anywhere real.

### Stop and reset

```bash
make down          # stop the Compose stack, keep data
make supabase-down # stop local Supabase
make reset-demo    # delete this project's containers AND volumes
```

`make reset-demo` runs `scripts/reset-demo.sh`. It asks you to type the Compose project name before it deletes anything. Supabase data is removed too only when you set `RESET_SUPABASE=yes`.

## Makefile targets

Run `make help` for the same list in the terminal.

| Target | What it does |
| --- | --- |
| `up` | Full local spin-up (see above) |
| `dev` | `docker compose up --build` in the foreground |
| `dev-observability` | Starts the stack with the optional Elastic Agent overlay (`docker-compose.elastic-agent.yml`) |
| `down` | Stops the Compose stack |
| `reset-demo` | Deletes containers and volumes after confirmation |
| `bootstrap-demo` | Creates or repairs the local demo logins |
| `demo` | Starts services, seeds job data and verifies the local job demo (`scripts/start-local-demo.sh`) |
| `people-search-poc` | Starts services, seeds synthetic candidates and verifies recruiter search |
| `demo-traffic` | Generates demo API traffic for the observability demo |
| `api` | Runs FastAPI on the host from `services/api` with `uvicorn --reload` on port 8000 |
| `web` | Runs `pnpm --filter skillradar-web dev` |
| `mobile` | Starts the Expo dev server for `apps/mobile` |
| `extension-build` | Builds the browser extension into `apps/extension/dist` |
| `extension-test` | Runs the extension tests |
| `seed` (alias `seed-api`) | Seeds 10 sample jobs inside the API container |
| `seed-boards` | Loads the company board registry when the table is empty |
| `seed-resources` | Loads the learning resource catalogue |
| `reclassify-jobs` | Re-runs skill extraction on stored jobs (`ARGS=--dry-run` to preview) |
| `backfill-companies` | Normalises company rows and reports duplicates (`ARGS=--apply` writes and merges) |
| `backfill-logos` | Fetches company logos from company websites |
| `reindex-jobs` | Rebuilds the `jobs-v2` index with embeddings and swaps the `jobs` alias (`ARGS=--dry-run` or `--no-swap`) |
| `db-migrate` | Brings the schema to Alembic head |
| `grant-role` | `make grant-role USER_ID=<uuid> ROLE=<job_seeker\|recruiter\|admin>` |
| `test` | Runs the backend tests (`cd services/api && python -m pytest`) |
| `lint` | Runs the web lint |
| `web-typecheck` | `pnpm -r typecheck` |
| `web-build` | Builds the web app |
| `gen-api` | Exports the OpenAPI schema and regenerates the shared types in `packages/shared` |
| `smoke-test` | Local API and Elasticsearch smoke checks |
| `check-apm-data` | Checks APM data in the observability Elasticsearch |
| `logs-api`, `logs-web`, `logs-elasticsearch`, `logs-agent`, `ps` | Follow logs or list containers |
| `supabase-up`, `supabase-down`, `supabase-status` | Manage local Supabase through `npx supabase@3.8.0` |
| `ollama-pull` | Pulls `qwen2.5:7b-instruct` into the host's Ollama |
| `licenses`, `licenses-check` | Regenerate or verify `THIRD_PARTY_LICENSES.md` |

The `format` target only prints a reminder; no formatter is wired in.

## Environment set-up

All configuration is in environment variables. `.env.example` is committed and holds safe local defaults. `.env` is gitignored, and Compose reads both files, with `.env` winning.

```bash
cp .env.example .env   # make up does this for you when .env is missing
```

Rules:

- Keep real keys only in `.env`. Never put them in code, docs, chat or logs.
- `.env.example` lists every variable with a comment. This guide names only the groups.
- Sign-in keys in `.env.example` (for example the Supabase anon key) are the public local-development values of the Supabase CLI. Production values must come from your own project.
- Leave `SUPABASE_JWT_SECRET` and `SUPABASE_JWKS_URL` both empty and every protected API route answers 401. Compose sets the JWKS URL for the API container. For `make api` on the host, use the JWKS URL noted in `.env.example`.

| Group | Variables (examples) | Notes |
| --- | --- | --- |
| Core | `APP_ENV`, `DATABASE_URL`, `REDIS_URL`, `ELASTICSEARCH_URL`, `DB_AUTO_MIGRATE` | Defaults point at the Compose service names. `DB_AUTO_MIGRATE=true` runs Alembic at API start |
| Web | `API_INTERNAL_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL` | `NEXT_PUBLIC_*` values are visible in the browser |
| Auth | `SUPABASE_URL`, `SUPABASE_JWT_AUDIENCE`, `ALLOW_RECRUITER_SELF_SIGNUP` | Roles and JWT checks are in [`auth-and-roles.md`](auth-and-roles.md) |
| AI | `AI_LLM_PROVIDER`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `AI_EMBEDDING_MODEL`, `RERANKER_ENABLED` | Local-first. The optional cloud fallback is off (`AI_FALLBACK_PROVIDER=none`) |
| Search | `SEARCH_HYBRID_ENABLED`, `SEARCH_EMBEDDING_DIM`, `SEARCH_RRF_K` | Keyword and vector queries both run in Elasticsearch and are fused in the API |
| Ingestion | `INGESTION_SCHEDULE_ENABLED`, `INGESTION_INTERVAL_MINUTES`, `INGESTION_CATCHUP_AFTER_HOURS`, `JOB_CLOSE_AFTER_MISSES` | See [`job-feed-ingestion.md`](job-feed-ingestion.md) |
| Web discovery | `WEB_SEARCH_PROVIDER` (`own` by default), `WEB_SEARCH_USER_DAILY_SEARCHES`, `OWN_DISCOVERY_MAX_PROBES` | `own` needs no key. Brave is optional and needs your own key in `.env` only. See [`job-source-strategy.md`](job-source-strategy.md) |
| Optional keys | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `COMPANIES_HOUSE_API_KEY`, `BRAVE_SEARCH_API_KEY`, `GEMINI_API_KEY`, `EXPO_ACCESS_TOKEN` | Empty by default. An empty value disables that feature |
| Observability | `ELASTIC_APM_*`, `NEXT_PUBLIC_ELASTIC_RUM_*`, `FLEET_*` | Only used with the DataObs demo network and Elastic Agent overlay |
| Mobile | `EXPO_PUBLIC_API_URL`, `EXPO_PUBLIC_SUPABASE_URL`, `EXPO_PUBLIC_EAS_PROJECT_ID` | Bundled into the app, so public values only |

## Running each part

### API

Inside Docker (the normal route), `api` starts with the stack and serves http://localhost:8000. Follow its log with `make logs-api`.

On the host instead:

```bash
make api    # cd services/api && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

This needs the Python packages from `services/api/requirements.txt` in your own environment, and `DATABASE_URL`, `REDIS_URL` and `ELASTICSEARCH_URL` pointing at the host ports of the Compose services (for example `localhost:9201` for Elasticsearch). The optional `requirements-ai.txt` adds the local embedding model; without it search runs keyword-only.

Backend tests: `make test`.

### Worker

The `worker` service runs Celery with the beat scheduler. It runs the scheduled ingestion and its start-up catch-up check, job alerts, the agent shortlist and nudges, the daily company logo backfill, and push delivery and receipt checks. Its schedule is described in [`architecture.md`](architecture.md). Follow it with `docker compose logs -f worker`.

### Web

In Docker, `web` serves http://localhost:3000 and mounts `apps/web`, so edits reload. On the host:

```bash
pnpm install
make web    # pnpm --filter skillradar-web dev
```

Other web commands: `pnpm --filter skillradar-web test`, `make lint`, `make web-typecheck`, `make web-build`.

### Mobile

`apps/mobile` is an Expo app (expo-router). Create `apps/mobile/.env` (gitignored) with the `EXPO_PUBLIC_*` values from `.env.example`. On a physical device replace `localhost` with your computer's LAN IP.

```bash
make mobile                                  # expo start
pnpm --filter @skillradar/mobile typecheck
pnpm --filter @skillradar/mobile test
```

### Browser extension

```bash
make extension-build   # builds into apps/extension/dist
make extension-test
```

`SKILLRADAR_API_URL` is read at build time (default `http://localhost:8000`, must be http or https). Load `apps/extension/dist` as an unpacked extension from `chrome://extensions` with Developer mode on. Details are in [`browser-extension.md`](browser-extension.md).

### Shared package

`packages/shared` holds the generated OpenAPI types. After an API change, run `make gen-api`. CI regenerates them and type-checks every workspace.

## Migrations

Alembic is the only schema writer outside tests. Migrations live in `services/api/alembic/versions`, numbered `0001` to `0022`. The head is `0022_resume_management`.

```bash
make db-migrate                                             # upgrade to head
docker compose exec -T api python -m app.scripts.db_migrate --check   # report only, change nothing
```

`app.db.migrate.upgrade_or_adopt` handles three states:

1. An empty database: `alembic upgrade head`.
2. A database with `alembic_version`: `alembic upgrade head`.
3. Tables without `alembic_version` (built by the old `create_all` start-up): additive drift is repaired, then the database is stamped at head. Any other difference is refused and nothing changes.

A PostgreSQL advisory lock keeps two concurrent starts from racing. With `DB_AUTO_MIGRATE=true` (the default) the API runs this at start-up. Tests set it to false. The worker waits for the schema head before its catch-up ingestion. The full table list is in [`data-model.md`](data-model.md).

## Seeding

| Need | Command |
| --- | --- |
| Learning resource catalogue | `make seed-resources` |
| Company board registry (39 companies in `services/api/app/data/company_boards.json`) | `make seed-boards` |
| 10 sample jobs (demo origin, hidden from search unless `include_demo` is set) | `make seed` |
| Synthetic recruiter candidates | `make people-search-poc` (also part of `make up`) |
| Real jobs from public ATS boards | Run by the worker schedule, or once through `make up` |
| Rebuild the search index and embeddings | `make reindex-jobs` |

`make up` already runs the first four. Seeding is safe to repeat: the scripts are idempotent where their target says so.

### Discovering more job boards (optional, by hand)

```bash
docker compose exec api python -m app.scripts.discover_boards --dry-run
```

Flags: `--no-homepages`, `--common-crawl N`, `--guess`, `--wikidata N`, `--max-companies`, `--max-probes`, `--dry-run`. Each candidate is checked with one public API probe and saved with `origin=discovered`, `review_status=pending` and disabled. An admin approves it before any ingestion. The whole flow is in [`job-source-strategy.md`](job-source-strategy.md) and the diagrams in [`architecture.md`](architecture.md).

## Grant a role

Sign-up registers the role chosen in the form. Recruiter self-signup is refused unless `ALLOW_RECRUITER_SELF_SIGNUP=true`. An admin changes a role through `POST /admin/users/{user_id}/role`, or you run:

```bash
make grant-role USER_ID=<uuid> ROLE=admin
```

## Checks before you commit

CI (`.github/workflows/ci.yml`) runs a backend job (worker and beat import checks, offline seed checks, migrations up, down and up, then the backend tests) and a frontend job with a frozen install, type checks, the shared, mobile, extension and web tests, the extension build, the web lint and the web build. Run the same commands locally before you open a pull request.
