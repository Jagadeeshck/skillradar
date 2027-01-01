# Operations

How to run, stop, check and recover SkillRadar. The product has no funding, so free options come first. Today everything runs on one developer machine with Docker Compose. A cheap VPS is a later step and is not built ([`roadmap.md`](roadmap.md)).

For first-time set-up see [`build-guide.md`](build-guide.md). For running the tests see [`testing.md`](testing.md).

## What runs where

| Part | Runs as | Started by |
|---|---|---|
| `api`, `worker` (Celery with beat), `web`, `postgres`, `redis`, `elasticsearch` | Docker Compose containers | `make up` or `make dev` |
| Supabase Auth (local) | Containers named `supabase_*`, started by the Supabase CLI on the host | `make up` or `make supabase-up` |
| Ollama (optional local model) | Host process | You |
| `searxng` | Compose profile `searxng-dev`, dev only | `docker compose --profile searxng-dev up -d searxng` |
| Mobile app | Expo dev server on the host | `make mobile` |

Elasticsearch is the only vector database. PostgreSQL holds relational data only and has no pgvector. The `supabase_vector_skillradar` container in your Docker list is started by the Supabase CLI as part of its own local stack. No file in this repository refers to it, and it is not where job or resume vectors live.

Ports: web 3000, API 8000, Elasticsearch 9201, Redis 6379, Postgres `POSTGRES_HOST_PORT` (5432), Supabase API 54321, Studio 54323, mail inbox 54324.

## Daily routine (local-first)

Start:

```bash
make up            # first time, or after make reset-demo. Safe to re-run.
# later days, when data already exists:
docker compose up -d
make supabase-up
```

Stop everything when you are not using it:

```bash
make down            # stops the Compose containers and keeps the data
make supabase-down   # stops the local Supabase containers
```

Then quit Ollama and the Expo dev server if you started them. Check that nothing is left with `make ps` (Compose) and `docker ps` (Supabase and anything else).

`make down` keeps the volumes `postgres_data`, `elasticsearch_data` and `hf_models` (the downloaded embedding model). `make reset-demo` deletes them. It asks you to type the Compose project name first, and it removes Supabase data only with `RESET_SUPABASE=yes`.

## Ingestion and freshness

The stack is often up for only a few hours a day, so ingestion has a catch-up:

| Mechanism | Default | Setting |
|---|---|---|
| Scheduled run of all enabled boards | every 360 minutes (minimum 15) | `INGESTION_INTERVAL_MINUTES` |
| Catch-up when the worker starts | queued 90 s later if the last finished pass is older than 24 hours or none exists | `INGESTION_CATCHUP_AFTER_HOURS` |
| Catch-up waits for the database schema head | bounded wait, then an hourly retry check | none |
| Turn the schedule and the catch-up off | on | `INGESTION_SCHEDULE_ENABLED=false` |

A job closes after `JOB_CLOSE_AFTER_MISSES` (2) complete fetches without it, once it was last seen more than `JOB_CLOSE_GRACE_HOURS` (20) ago. An empty fetch, or one below `JOB_CLOSE_MIN_FETCH_FRACTION` (0.5) of a board's open jobs, closes nothing. One pass closes at most `JOB_CLOSE_MAX_FRACTION` (0.4) of a board's open jobs, and at least 3. The admin `/ingestion` page shows batches, board state and a "Search index mismatch" warning ([`guide-admin.md`](guide-admin.md)). Diagrams: [`architecture.md`](architecture.md) section 5.

Other Celery beat tasks: job alerts (`JOB_ALERTS_INTERVAL_MINUTES`, 15), agent shortlist and nudge checks (60 minutes each), company logo backfill (daily), push delivery (every 60 s) and push receipt checks (every 5 minutes). See section 12 of the architecture document.

## Routine commands

| Task | Command |
|---|---|
| Migrate the schema (also runs at API start) | `make db-migrate` |
| Load the board registry | `make seed-boards` |
| Find new boards (by hand, never scheduled) | `docker compose exec api python -m app.scripts.discover_boards --dry-run` first, then without `--dry-run` |
| Rebuild the search index and swap the `jobs` alias | `make reindex-jobs` (`ARGS=--dry-run` previews) |
| Re-run skill extraction on stored jobs | `make reclassify-jobs` |
| Give someone a role | `make grant-role USER_ID=<uuid> ROLE=<role>` |
| Follow logs | `make logs-api`, `make logs-web`, `make logs-elasticsearch` |
| Smoke checks | `make smoke-test` |

## Health checks

- API: `GET http://localhost:8000/health`.
- Elasticsearch: `curl http://localhost:9201`.
- Supabase: `make supabase-status`.
- Ingestion and search index agreement: the admin ingestion page.

## Backups

The repository has no backup job. Everything local can be rebuilt from seeds and ingestion except user data. To keep a copy of the relational data by hand:

```bash
docker compose exec -T postgres pg_dump -U skillradar skillradar > skillradar-backup.sql
```

The dump contains resumes and other PII, so store it privately and never commit it. The Elasticsearch index is derived data: `make reindex-jobs` rebuilds it from PostgreSQL. Supabase Auth users live in the Supabase CLI stack, not in this dump.

## Troubleshooting

| Symptom | What to do |
|---|---|
| Search and fit are empty after a fresh start | Jobs come from ingestion only. Wait for the first run, or run it from the admin page. |
| Search results disagree with the job count | Run `make reindex-jobs`. |
| Every protected route returns 401 | `SUPABASE_JWKS_URL` (or `SUPABASE_JWT_SECRET`) is not set, or Supabase is stopped. |
| Resume list slow or not loading | Scores are computed within a 2 second list budget and cached by content, so the next request is faster. The profile shows Retry when a request fails. Check `make logs-api`. |
| API cannot reach Elasticsearch or the web cannot reach the API | See "Common failures" in [`testing.md`](testing.md). |
| "Web discovery" shows nothing | The user must opt in, and `own` shows only boards already discovered and approved. |

## Cost and hosting

Running locally costs nothing beyond your machine. Optional paid services stay off until you add a key to `.env`: Brave search (`WEB_SEARCH_PROVIDER=brave`, about 1,000 requests a month free, then paid) and the Gemini fallback (`AI_FALLBACK_PROVIDER`). Ollama and the bge-small model run locally. The hosted free tier of Supabase is the documented auth path ([`auth-and-roles.md`](auth-and-roles.md)).

A cheap single VPS running the same Compose file is the planned next hosting step. It needs work first: a deployed CORS origin, changed database credentials, Elasticsearch security, HTTPS, backups and the privacy and terms pages. These are tracked in [`roadmap.md`](roadmap.md) and [`security-and-privacy.md`](security-and-privacy.md).
