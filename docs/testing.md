# SkillRadar testing guide

This guide covers backend tests, frontend verification, Docker smoke checks, the recruiter people-search POC, and Elastic observability validation.

## Local test sequence

From the repository root:

```bash
# Prerequisites: Python 3.15 (as CI and the API image), Node 24 or later (CI uses 26), pnpm 12.31.0, Docker for Postgres 19.
# Elasticsearch 9.6 and Redis 8 are only needed for the Docker stack.
docker run -d --name skr-test-pg -p 5432:5432 -e POSTGRES_USER=skillradar -e POSTGRES_PASSWORD=skillradar -e POSTGRES_DB=skillradar_test postgres:19-alpine

# Backend unit/API tests. Requires a reachable Postgres database.
cd services/api
python -m pip install -r requirements.txt
TEST_DATABASE_URL=postgresql+psycopg://skillradar:skillradar@localhost:5432/skillradar_test DATABASE_URL=postgresql+psycopg://skillradar:skillradar@localhost:5432/skillradar_test ELASTIC_APM_ENABLED=false python -m pytest

# Workspace checks (web, mobile, shared).
cd ../..
pnpm install --frozen-lockfile
pnpm -r typecheck
pnpm --filter @skillradar/shared test
pnpm --filter @skillradar/mobile test
pnpm --filter @skillradar/extension test
pnpm --filter @skillradar/extension build
pnpm --filter skillradar-web lint
pnpm --filter skillradar-web build
./scripts/check-docker-networking-config.sh
```
Backend tests cover auth and roles (`tests/test_auth.py`, `test_roles.py`, `test_isolation.py`: minted HS256 tokens, registration, isolation, recruiter-only routes), resume extraction and AI providers (`tests/test_resume_extraction.py`, `tests/test_ai_providers.py`, all through mock HTTP transports, no network). Mobile tests cover pure logic (secure-storage chunking, roles, config). Use synthetic data only.
Phase 2 backend tests: `test_admin_roles.py`, `test_route_protection.py` (admin and role gates), `test_matching.py` and `test_match_api.py` (formula, embeddings with `HashingFakeEmbeddings`, action plan), `test_applications.py`, `test_job_alerts.py` (criteria, dedupe, the Celery task function and beat schedule entry), `test_notifications.py`, and `test_saved_searches.py` (limit 25, name uniqueness, isolation). Shared helpers: `tests/seeker_helpers.py`, the `admin_client` fixture, and `raw_client` with `make_user(role)` and `auth_headers(user)` for real-JWT role and isolation checks. Every new route has 401, 403, 404 cross-user and happy-path tests. The Elasticsearch search service is mocked.
Phase 3 backend tests: `test_normalize.py`, `test_regions.py`, `test_dedup.py` (normalization, regions, cross-source dedup), `test_providers_ats.py` and `test_adzuna.py` (parsers over recorded fixtures in `tests/fixtures/` with `httpx.get` mocked, helpers in `tests/ats_helpers.py`), `test_company_boards.py` (admin gates, board id validation, seed file), `test_scheduler.py`, `test_insights.py`, `test_insights_api.py`, `test_rate_limit.py` (helpers in `tests/insights_helpers.py`, fake Redis), `test_learning_catalog.py` (seed file validation, admin and read routes), `test_skill_demand.py` and `test_study_plan.py` (rules planner, AI path with a fake `LLMProvider`). `conftest.py` makes Redis unavailable for every test, so no test touches Redis or the network. Shared vitest covers the insights, demand and study plan client calls. Mobile jest adds `insights.test.ts` and `skills.test.ts`, and `roles.test.ts` covers the Market and Skills tabs.
Scratch database for a parallel checkout: run a separate Postgres on another host port, for example `docker run -d --name skr-phase3-pg -p 55433:5432 -e POSTGRES_USER=skillradar -e POSTGRES_PASSWORD=skillradar -e POSTGRES_DB=skillradar_test postgres:19-alpine`, and point `TEST_DATABASE_URL` and `DATABASE_URL` at port 55433. For the migration check create a second database (`create database skillradar_mig`). Network checks are separate from the suite: `python -m app.scripts.verify_company_boards`, `python -m app.scripts.verify_resource_urls` and `python -m app.scripts.live_smoke` (refuses a database named `skillradar`). The weekly `link-check.yml` workflow runs the first two.
Not verified in Phase 3: Adzuna live calls (no keys), real Redis (cache, rate limiter, scheduler lock), Celery beat in Docker, Elasticsearch mapping changes against a live 9.x cluster, Ollama or cloud plan generation, performance of the aggregate queries on large tables, browser rendering of the new web pages, and Expo device runs.
Phase 4 backend tests: `test_resume_structure.py`, `test_spellcheck.py`, `test_resume_inspect.py`, `test_ats.py` and `test_resume_tools_api.py` (ATS check, spelling, completeness; synthetic PDF and DOCX builders in `tests/resume_files.py`), `test_guardrail.py` (including mutation cases that must be blocked), `test_rewrite.py`, `test_resume_render.py` (generated DOCX and PDF are re-read by the ATS inspector), `test_resume_documents_api.py`, `test_letters.py`, `test_application_documents_api.py`, `test_interview_bank.py` (offline seed validation), `test_interview_scoring.py`, `test_interview.py`, `test_interview_api.py`, `test_skill_graph.py`, `test_skill_ambiguity.py` and `test_reclassify.py` (classifier ambiguity fixes), and `test_access_log_ip.py` (client IP truncation). Every new route has 401, 403, 404 cross-user and happy-path tests, and `test_route_protection.py` and `test_isolation.py` cover the new routers. Cloud fallback redaction is tested with a fake provider. Shared vitest adds the resume tools, documents, interview and graph client calls and `graph.ts` layout tests. Mobile jest adds resume tools, documents, interview and graph logic. Web has no unit runner.
Scratch database for matching quality: `docker run -d --name skr-mq-pg -p 55491:5432 ...` (same image and users as above; port 55491 because 55471 was taken), `create database skillradar_mig`, and point `TEST_DATABASE_URL` and `DATABASE_URL` at port 55491. Tests added: `test_matching_eval.py`, `test_experience_profile.py`, `test_job_understanding.py`, `test_context_ranker.py`, `test_reranker.py`, `test_job_feedback.py` (routes, isolation, export suppression, export script) and `test_feedback_ranking.py` (how votes change one user's ranking). Web component tests: `components/jobs/fit-feedback.test.tsx`, `components/career/career-list.test.tsx`. Evaluations: `python -m app.scripts.eval_matching --ranker legacy|context [--rerank]` and `python -m app.scripts.eval_search` (numbers in [`matching-quality.md`](matching-quality.md)). Remove the container when you finish.

Scratch database for Phase 4: `docker run -d --name skr-phase4-pg -p 55434:5432 -e POSTGRES_USER=skillradar -e POSTGRES_PASSWORD=skillradar -e POSTGRES_DB=skillradar_test postgres:19-alpine`, then `create database skillradar_mig` for the migration check, and point `TEST_DATABASE_URL` and `DATABASE_URL` at port 55434. Remove the container when you finish.
Not verified in Phase 4 (no automated or local check): browser rendering of the resume tools, interview and skill graph pages, graph click behaviour and performance in a real browser, Expo device or simulator runs (SVG graph, share sheet, clipboard, `mailto:`, file download), Ollama or cloud generation of rewrites, letters and practice scores, GitHub Actions on this branch, real Redis, the Docker Compose stack, and the Liberation Sans archive hash against a publisher-posted value. The reclassification effect on real job data was measured only on synthetic fixtures; run `make reclassify-jobs ARGS=--dry-run` on your own stack.
Phase 5 backend tests: `test_agent_preferences.py`, `test_agent_shortlist.py` (filters, score, diversity caps, no padding), `test_agent_pack.py`, `test_agent_queue.py` (approval state machine, edits, guardrail flags), `test_agent_dashboard.py` (counts, outcome statistics), `test_agent_nudges.py`, `test_screening.py` and `test_screening_bank.py` (closed question bank, needs-input rule, never-answer questions), `test_ats_detect.py`, `test_push.py` (outbox, retry schedule, receipts, quiet hours, with a fake Expo client), `test_push_api.py`, `test_extension_api.py` (pairing, token scope, rate limit), the sentence-initial and known-name cases in `test_guardrail.py`, and the new rows in `test_route_protection.py` and `test_isolation.py`. Every new route has 401, 403, cross-user 404 and happy-path tests. Shared vitest adds `agent.test.ts`, `push.test.ts` and `extension.test.ts`. Extension vitest (`apps/extension/test`, jsdom) covers the field mappers over synthetic fixtures with renamed ids, no ids and shadow DOM variants, the never-submit and never-fill rules, the manifest permissions and the background worker. Mobile jest adds `agent.test.ts`, `push.test.ts` (Expo modules mocked; no EAS project id returns `not_configured` without loading `expo-notifications`) and the agent tab in `roles.test.ts`. Web has no unit runner.
Scratch database for Phase 5: `docker run -d --name skr-phase5-pg -p 55435:5432 -e POSTGRES_USER=skillradar -e POSTGRES_PASSWORD=skillradar -e POSTGRES_DB=skillradar_test postgres:19-alpine`, `create database skillradar_mig` for the migration check, and point `TEST_DATABASE_URL` and `DATABASE_URL` at port 55435. Remove the container when you finish.
Not verified in Phase 5 (no automated or local check): real Expo push delivery to a phone, `expo-notifications` permission prompts and token requests on a device (no EAS project id is configured), the extension on live employer pages (fixtures approximate public pages and are not copies; selectors can drift), loading the unpacked extension in Chrome, browser rendering of the agent pages, Expo device runs of the agent screens, a cloud model for pack regeneration, real Redis and Celery beat in Docker, GitHub Actions on this branch, and any partner programme that might allow candidate-side ATS submission.
Phase 6 company tests: `test_company_dedupe.py` (name normalization, LIKE wildcards stay literal, origin upgrade), `test_companies_api.py` (list equals the distinct live companies with real counts, demo and mock hidden, filters, pagination, salary threshold, graph, profile), `test_company_backfill.py` (dry-run writes nothing, `--apply` merges and recomputes), `test_benefits.py`, `test_hr_sources.py` (tiny CSV fixture and `httpx.MockTransport`, no live network), `test_company_reviews.py` (anonymity in responses and logs, 5 per day, one per year, 5-review threshold, auto-hide at 3 reports, admin hide and unhide, PII rejection, role gates) and `test_company_recommended.py`. Route-protection and isolation rows for the new routes are in `test_route_protection.py` and `test_isolation.py`.
Scratch database for Phase 6: `docker run -d --name skr-p6-pg -p 55436:5432 -e POSTGRES_USER=skillradar -e POSTGRES_PASSWORD=skillradar -e POSTGRES_DB=skillradar_test postgres:19-alpine`, create `skillradar_mig` for the migration check (`python -m alembic upgrade head`, `downgrade 0012_extension_auth`, `upgrade head`), then `python -m app.scripts.backfill_companies` for the dry-run. Remove the container when done.
Phase 6 profile tests: `test_profile_overview.py` (full resume user, onboarding user without a resume, hybrid and keyword modes, applications by status, two seekers with distinct resumes so nothing of user B appears for user A, no resume text or file name in the response, no PII in logs, 60-second cache and `?refresh=true`, 401 and 403 for recruiter and admin) plus rows in `test_route_protection.py` and `test_isolation.py`. The shared client has a `getProfileOverview` case and the mobile helpers are in `src/lib/__tests__/profile.test.ts`.
Not verified in Phase 6 so far: the UK gender pay gap CSV column names and licence text and the Companies House terms (gov.uk pages could not be fetched from this environment), real job data (the user's stack was stopped), and any browser rendering.
Schema baseline tests (`test_db_migrate.py`): each test creates a uniquely named scratch database on the `TEST_DATABASE_URL` server (`create database` over an AUTOCOMMIT connection, dropped in teardown). Scenarios: fresh database reaches head; a `Base.metadata.create_all` database is adopted, stamped and a second run is a no-op (a later `alembic upgrade head` also works); a create_all database missing `notifications.dedupe_key`, `link` and their index is repaired; a missing table is repaired; a changed column type or an extra NOT NULL column is refused and leaves the database unchanged; a database at an older revision is upgraded; `compare_metadata` after `upgrade head` is empty (models and migrations agree); up/down/up. The API runs `upgrade_or_adopt` at startup unless `DB_AUTO_MIGRATE=false`; `tests/conftest.py` sets it to `false` (the test fixtures build the schema with `create_all`). Run it by hand with `python -m app.scripts.db_migrate [--check]` (`make db-migrate` in Docker), against a scratch database when testing.
Migration check (also run in CI): from `services/api`, `python -m alembic upgrade head`, `python -m alembic downgrade 0003_users_and_roles`, `python -m alembic upgrade head`, against a scratch database. Worker import check: `python -c 'import app.workers.tasks'`. Frontend: shared vitest covers the client, `people-search.ts` filter builder; mobile jest covers `src/lib/__tests__` (roles, config, secure storage, applications, alerts, people-search). The web app has a Vitest suite (`pnpm --filter skillradar-web test`, run in CI) and is also verified by typecheck, lint and `next build`.
Not verified locally: the Docker Compose stack including the `worker` with Celery beat, Supabase CLI, Ollama, Expo device or simulator runs, browser UI behavior, embeddings mode with a real sentence-transformers model, and Elasticsearch-backed people search.
The full backend suite passes on a clean Postgres. Counts grow with every phase: 225 tests at the start of Phase 3, 414 after the Phase 3 backend work, and 1302 in the Phase 7.1 final integration run (see the report below).
After API changes run `make gen-api`; CI fails when `packages/shared` drifts.
Not covered by automated checks: running `make supabase-up`, `docker compose up`, Ollama, and an Expo run on a device or simulator.
The API tests use the configured `TEST_DATABASE_URL`/`DATABASE_URL` and recreate the schema between tests. TODO: replace this MVP-compatible approach with per-test transaction rollbacks once route handlers stop committing directly.

People-search unit coverage includes query construction, include/exclude and AND/OR logic, ranges, geo filtering, semantic-only and hybrid request shapes, separate hybrid facet execution, response parsing, and `search_after` cursors.

## Smoke test usage

The standard smoke test assumes the API and Elasticsearch are already running locally:

```bash
make dev
# In another terminal after services are healthy:
make smoke-test
```

Optional endpoints can be overridden:

```bash
API_URL=http://localhost:8000 HOST_ELASTICSEARCH_URL=http://localhost:9201 ./scripts/smoke-test.sh
```

The standard smoke test checks API health, `x-request-id` propagation, sample job seeding, `/jobs`, `/dashboard/stats`, Elasticsearch reachability, the jobs index (`jobs-v2`, or `jobs-v1` before the first reindex), accepted frontend telemetry, and rejected invalid telemetry. It prints `PASS`/`FAIL` per check and exits non-zero on any failure.

## People-search POC validation

Run the complete local recruiter-search check:

```bash
make people-search-poc
```

The launcher:

- starts the Docker Compose stack;
- verifies API and Elasticsearch readiness;
- verifies `GET /people-search/capabilities`;
- verifies the physical `candidate-profiles-v1` index and `candidate-profiles` alias;
- bulk-indexes four synthetic candidate records;
- executes `POST /people-search/query`;
- validates expected candidates and skill facets.

The detailed manual procedure is in [`people-search-poc-start.md`](people-search-poc-start.md).

### Verify candidate index and alias

```bash
curl -s 'http://localhost:9201/_cat/indices/candidate-profiles-v1?v'
curl -s 'http://localhost:9201/_alias/candidate-profiles?pretty'
```

### Verify capabilities

```bash
curl -s 'http://localhost:8000/people-search/capabilities' | python3 -m json.tool
```

Expected values include:

- `index: candidate-profiles`;
- `pagination: search_after`;
- keyword, faceted, geo, and hybrid-vector search modes;
- include/exclude, AND/OR, exact, phrase, prefix, and fuzzy support.

### Verify candidate search and facets

```bash
curl -s -X POST 'http://localhost:8000/people-search/query' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "elasticsearch",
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
    "include_facets": true,
    "facet_size": 10
  }' | python3 -m json.tool
```

Expected result after `make people-search-poc`:

- `timed_out` is `false`;
- at least two synthetic candidates match;
- `candidate-poc-001` and `candidate-poc-002` are present;
- the skills facet contains an `elasticsearch` bucket.

### Verify geo filtering

```bash
curl -s -X POST 'http://localhost:8000/people-search/query' \
  -H 'Content-Type: application/json' \
  -d '{
    "geo_radius": {
      "latitude": 51.5072,
      "longitude": -0.1276,
      "radius_miles": 50
    },
    "include_facets": true
  }' | python3 -m json.tool
```

The London synthetic candidate should be returned. The Edinburgh, Manchester, and Berlin candidates should be outside this radius.

### Verify pagination

Use `page_size: 1`, capture `next_search_after`, and send the same query again with the returned three-value cursor. Do not invent cursor values for an assertion; use the exact values returned by the first request.

### Hybrid-vector testing boundary

The recruiter people-search API accepts a 1,024-dimension semantic vector (this is the candidate index, separate from the 384-dimension `embedding` field of the `jobs-v2` job index), and unit tests validate the Elasticsearch request shape. The synthetic POC data does not contain fake embeddings. A meaningful hybrid integration test requires a real versioned embedding model, deterministic profile text, indexed non-zero vectors, query vectors from the same model, and labelled relevance judgements.

## Common failures

- **API health fails:** the API container may still be starting, Postgres may be unhealthy, or port `8000` may be in use.
- **Seed jobs fails:** check API logs with `make logs-api`; database migrations/table creation may have failed.
- **`jobs-v2` index missing:** the API creates the index on startup and when indexing jobs. Restart the API or run `make seed`, then retry. Search reads the `jobs` alias (or `jobs-v1` before the first `make reindex-jobs`).
- **`candidate-profiles-v1` or alias missing:** restart the API to rerun the startup bootstrap, then inspect API and Elasticsearch logs.
- **People-search exact filters return no matches:** confirm denormalized root fields such as `skill_names`, `current_company_names`, `current_title_names`, `country`, and `city` are populated.
- **People-search facets are empty:** confirm the root-level `.keyword` facet fields are present; nested histories alone do not drive common facets.
- **People-search returns `503`:** inspect `docker compose logs api` and verify the API container can reach `http://elasticsearch:9201`.
- **Elasticsearch unreachable:** wait for the Elasticsearch container to finish booting, or inspect it with `docker compose logs elasticsearch`. If testing from inside Docker, use `http://elasticsearch:9201`; from the host, use `http://localhost:9201`.
- **Elasticsearch is running but the API cannot index:** check that `docker-compose.yml` sets `http.port: 9201`, `ports` is `"9201:9201"`, `ELASTICSEARCH_URL` is `http://elasticsearch:9201`, and host `curl` commands use `http://localhost:9201`.
- **Frontend build fails:** run `pnpm install` at the repository root and retry `pnpm -r typecheck` before `pnpm --filter skillradar-web build`.
- **Web container API fetches fail with `ECONNREFUSED 127.0.0.1:8000` or `ECONNREFUSED ::1:8000`:** Set `API_INTERNAL_URL=http://api:8000` for Docker server-side Next.js fetches while keeping `NEXT_PUBLIC_API_URL=http://localhost:8000` for browser/client calls.

## Test APM disabled

APM should be safe to leave disabled for local development:

```bash
ELASTIC_APM_ENABLED=false make dev
curl -i http://localhost:8000/health
```

Expected result: the API starts, `/health` returns `200`, and logs continue to be emitted as ECS JSON without requiring APM Server.

## Test Elastic Agent overlay

Start the stack with the optional Elastic Agent overlay:

```bash
make dev-observability
make logs-agent
```

Expected result: the `elastic-agent` container starts alongside the normal services. Local Fleet enrollment is optional; without Fleet settings it is suitable for validating container startup and mounted host/Docker paths.

## Test Fleet enrollment

Set Fleet variables from Kibana Fleet before starting the overlay:

```bash
FLEET_ENROLL=1 \
FLEET_URL=https://your-kibana-or-fleet-server:8220 \
FLEET_ENROLLMENT_TOKEN=your-token \
make dev-observability
```

Then confirm in Kibana Fleet that the agent is enrolled in the intended SkillRadar/DataObs policy and that System, Docker, PostgreSQL, Redis, Elasticsearch, APM, and custom log integrations are healthy.

## Check ECS JSON logs

API access logs and business events are written as JSON. Follow the API logs and look for ECS fields:

```bash
make logs-api
```

Useful fields include `event.dataset`, `event.action`, `http.request.method`, `url.path`, `http.response.status_code`, `labels.request_id`, `service.name`, `trace.id`, and `transaction.id`.

People-search observability must not log raw resume content, candidate emails, phone numbers, unrestricted query text, or full profile documents. Prefer bounded query classifications, feature flags, timing, result counts, timeout state, and anonymized relevance feedback.

## Check business events

Trigger local business events:

```bash
make seed
curl -X POST http://localhost:8000/telemetry/events \
  -H 'Content-Type: application/json' \
  -d '{"event_name":"page.view","timestamp":"2026-06-02T00:00:00Z","session_id":"docs-session-0001","page":"/docs","attributes":{"check":"business-events"}}'
make logs-api
```

Expected events use `event.dataset=skillradar.business` and include safe actions such as `job.created`, `job.classified`, `resume.uploaded`, `resume.analysed`, `recommendations.generated`, `elasticsearch.index.success`, and `frontend.event`. Raw resume text, file contents, tokens, passwords, and secrets should not appear.

## Hybrid search tests and evaluation
The backend tests for hybrid search use a fake Elasticsearch client that records requests (`tests/search_helpers.py`) and a deterministic embedder, so they need neither Elasticsearch nor a model: `tests/test_hybrid_search.py`, `test_semantic_profile.py`, `test_job_search_api.py`, `test_reindex_jobs.py`, `test_search_eval.py`. Print the relevance table with `cd services/api && python -m app.scripts.eval_search` (concept embedder) or `... eval_search --model` (needs `requirements-ai.txt`). After a reindex, check `curl -s http://localhost:9201/_alias/jobs`. See [`semantic-search.md`](semantic-search.md).

Resume-to-job ranking quality is measured offline on synthetic resumes and jobs: `cd services/api && python -m app.scripts.eval_matching --ranker legacy` or `--ranker context` (tests: `test_matching_eval.py` with the context-versus-legacy thresholds, `test_experience_profile.py`, `test_job_understanding.py`, `test_context_ranker.py`, `test_fit_report.py`; fixtures in `tests/fixtures/matching/`). The optional local reranker (`RERANKER_ENABLED`, off by default) is covered by `test_reranker.py` with a fake cross-encoder (blend, caps, timeout, missing sentence-transformers, disabled setting, no PII in the query); `python -m app.scripts.eval_matching --ranker context --rerank [--model]` evaluates it. The owner-run `python -m app.scripts.fit_report` checks the ranking against your own labels. See [`matching-quality.md`](matching-quality.md).
## Check the job search index

After seeding jobs, verify Elasticsearch directly:

```bash
curl -s http://localhost:9201/jobs-v2   # or jobs-v1 before the first reindex
curl -s 'http://localhost:9201/jobs-v2/_search?pretty' \
  -H 'Content-Type: application/json' \
  -d '{"query":{"match_all":{}},"size":3}'
```

Expected result: the index exists and documents contain job fields such as `title`, `description`, `company`, `role_family`, `skills`, and `skillradar_score` without resume profile data.

## Demo users and spin-up
Backend tests for the bootstrap live in `services/api/tests/test_demo_bootstrap.py`. They use an in-process stdlib GoTrue double (`tests/demo_double.py`) and cover: the safety refusals (production, hosted Supabase URL, empty or short password), created and existing users, a changed password (reported, not reset), email confirmation required, signups disabled, an idempotent second run, repair of a missing row or wrong role, a resume and preferences that are created once and never overwritten, no password or token in stdout, stderr or logs (sentinel password), `/me` roles for the three users, no escalation from a job seeker to admin or people-search routes, and the logic of `scripts/smoke_demo_users.py`.

Scratch-stack procedure used to check `make up` without touching a running stack: a different `COMPOSE_PROJECT_NAME` (for example `skr61`), a compose override file that remaps every host port, sets `networks: !override [default]`, disables `web` and `worker` with `profiles`, and points `SUPABASE_URL` at the host-side double (`host.docker.internal:<port>`, with `SUPABASE_JWT_SECRET` set to the test secret and `SUPABASE_JWKS_URL` empty); then `COMPOSE_FILE=docker-compose.yml:<override> COMPOSE_PROJECT_NAME=skr61 API_URL=... HOST_ELASTICSEARCH_URL=... SUPABASE_URL=... SKIP_SUPABASE_START=1 ./scripts/up.sh`. Remove it with `docker compose -p skr61 down -v`. Never run `make up` or `make reset-demo` against a project that holds data you want to keep.

Syntax checks that CI runs for the scripts: `bash -n scripts/up.sh scripts/reset-demo.sh scripts/load-people-search-poc.sh scripts/start-people-search-poc.sh` and `python3 -m py_compile scripts/smoke_demo_users.py`.

Not verified: a from-scratch run of `make up` with the real Supabase CLI stack and `make reset-demo` execution. Phase 7.1 results are in the report at the end of this file.

## CI behavior

GitHub Actions run backend tests (Postgres 19, with a beat schedule import check, an offline seed file check including the interview bank and tech terms, and migrations up/down/up), then in one job the pnpm install, OpenAPI drift check, brand check, typecheck, shared, mobile, extension and web tests, web lint and web build, and the extension build. A small job also checks the Docker networking config, the script syntax and the documentation links (`scripts/check-doc-links.sh`). `link-check.yml` runs weekly and on demand only (never on pull requests) because it uses the network. The Docker smoke and POC launchers are documented but are not run in CI until a job provisions the full Docker Compose stack with API, PostgreSQL, Redis, and Elasticsearch services.

Phase 6 skill graph: `packages/shared/src/graph-view.test.ts` (focus view size and choice, expand, show more, label policy under 20 labels, sector layout determinism and sectors, WCAG contrast of the palette) and the updated `apps/mobile/src/lib/__tests__/graph.test.ts` (30 node cap, labels). Rendering was checked with Playwright against a fixture API (120 jobs, 40 skills); there is no committed browser test.

## Phase 6.1 hardening tests
`tests/test_company_reviews.py` (soft delete: repost the same year is 409, text scrubbed, aggregates, `/mine` and moderation exclude tombstones, the daily cap counts deleted rows, user B cannot delete or see user A's review; reports from accounts younger than the minimum age never auto-hide; three distinct qualified reporters give `pending` and never `hidden`; an admin unhide stops later auto-hide), `tests/test_extension_api.py` (revoke ends the token on every extension route, is scoped to the presented token, a JWT gets 401, the JWT `DELETE /agent/extension/tokens/{id}` still works, no token in logs), `tests/test_profile_overview.py` (target-role fallback for `skills_to_build` with free resources and live-source only, `basis`, salary `ok` / `insufficient_data` / `no_target_role` and the country fallback, cache bound and expiry pruning, invalidation by a preferences PATCH and a resume upload through the API without touching another user's entry), `apps/extension/test/background.test.ts` (Disconnect with a server revoke, with a server failure, and without a stored token) and `packages/shared/src/extension.test.ts`. `tests/test_db_migrate.py` keeps the model-versus-migration drift check clean for `0015_review_tombstone`.
## Not verified in Phase 6
These were not checked and need a person or a real environment:
- Real map tiles are not used (the company map is bundled SVG), so tile behaviour does not apply.
- Expo device or simulator runs. The mobile screens are type-checked and their helpers have jest tests only.
- Ollama and the real embedding model (`BAAI/bge-small-en-v1.5`), unless `python -m app.scripts.eval_search --model` was run. Tests use a deterministic hashing embedder.
- Real Elasticsearch cluster behaviour: the licence tier of RRF retrievers (the code fuses two Basic-tier requests client-side) and the `jobs` alias swap on a live 9.6 cluster. Tests use a fake client.
- GitHub Actions runs. The suite was run locally only.
- Performance and relevance on the real job data. The user's stack was stopped during this work.
- The profile page was rendered from fixtures only, not against the live API.

## Not verified in Phase 6.1
- A full from-scratch run of `make up` with the real Supabase CLI stack (the Supabase part used a test double with signed JWTs), and `make reset-demo` execution.
- Real Supabase CLI signup for the demo accounts, and the startup migration path inside the Docker API container against the user's real database.
- Expo device or simulator runs. The mobile Profile screen is type-checked and its helpers have jest tests only.
- Re-running search, fit, profile and salary against the real 3,921-job database after merge. Tests use synthetic rows.
- The gov.uk gender pay gap CSV header (importer column names are unverified) and the Companies House terms and rate limits (documented as unverified in `company-profiles.md`).
- The extension popup was not run in a real browser; the background logic is covered by vitest with a fake `chrome` and fake `fetch`.
- GitHub Actions runs. Everything ran locally.

## Phase 6.1 behaviour notes
- Migration 0015 downgrade deletes review tombstones, so a user who deleted a review can post again for the same year after a downgrade.
- Review delete is a soft delete: ratings, relationship and text are nulled; only `user_id`, `company_id`, `period_year` and `created_at` remain as a marker for the yearly and daily-cap rules (migration 0016).
- An admin unhide sets `moderation_cleared_at`, which permanently exempts that review from auto-hide.
- The profile overview cache is a per-process LRU. With more than one API worker, other workers can serve a stale profile until the TTL expires.
- Extension disconnect calls `POST /extension/revoke` with a 4 s timeout; if it fails the token stays valid until revoked from the web token list.
- The up.sh banner and `docs/local-demo.md` state that recommendations stay empty until ingestion completes.
- Migrations 0014 to 0016 were run on a restored COPY of the pre-reset backup (3,921 jobs, stamped 0013, `create_all` schema) in a scratch Postgres: `db_migrate --check` reported `would_migrate`, the run reached `0016_review_tombstone_marker`, a second `--check` reported `already_current`, and down to `0003_users_and_roles` then up to head worked with 3,921 jobs intact. This found that 0014 failed on that schema (it dropped a constraint that does not exist), so 0014 and 0015 now use IF EXISTS / IF NOT EXISTS. Tests: `test_0014_backfills_nulls_before_not_null` and `test_create_all_database_stamped_at_0013_upgrades`.
## Company logo and map tests
- Backend: `tests/test_logo_fetch.py` mocks the HTTP layer (`httpx.MockTransport`) with a fake DNS resolver and synthetic pages and images. It covers SSRF (private, loopback, link-local and IPv6 addresses, redirects to them, odd schemes and ports), robots.txt, size limits, retries with backoff, per-host spacing, SVG and fake-image rejection, best-icon choice, the failure backoff, and the `/companies/{id}/logo` endpoint. No test touches the network.
- Web: `pnpm --filter skillradar-web test` (vitest + Testing Library) covers the initials fallback (no logo, image error), table badges, map clustering and separation by zoom, callout pills, the header-card numbers and the attribution text. Run it, `typecheck`, `lint` and `build` in the `/tmp` mirror because pnpm cannot write under `~/Desktop`; revert `apps/web/next-env.d.ts` afterwards.
- Migration `0017_company_logos`: run `alembic upgrade head`, `downgrade -1`, `upgrade head` on a scratch database only.

## Phase 7.1 verification report
Date: 2026-12-29. Environment: a scratch stack of uniquely named `skr-p71-*` containers on alternate ports (Postgres 55437, Elasticsearch 19201, API 18000, web 13000, Redis 16379), an HS256 JWT test double with a stub of the Supabase `/auth/v1/user` route (no `supabase start`), synthetic data, and the user's own containers, volumes and databases untouched. Live probes used the User-Agent `SkillRadar-probe/1.0`. Evidence files are in `/tmp/skr-p71-evidence` (not committed; they contain no secrets or PII).
| Item | Status | Evidence |
| --- | --- | --- |
| 1. From-scratch `make up` (owner wipes volumes), three demo logins, idempotent second run, Berlin Kubernetes query, `/jobs/fit` | BLOCKED-PENDING-OWNER | The wipe and `make up` are owner-run (`docs/phase-7-1-owner-steps.md` A to D). `scripts/verify-phase-7-1-fresh-run.sh` is ready: `bash -n` clean, a clear FAIL (exit 1) against an unreachable Supabase, and steps 2 to 6 pass against a fake HTTP stack. |
| 2. Browser walkthrough of every web page as each role | PASS (with one finding) | 22 routes x 4 roles (anonymous, seeker, recruiter, admin) = 96 page loads, all HTTP 200, unknown route 404. Anonymous protected routes redirect to `/login?next=`. Role gates render the documented in-page messages. 0 uncaught page errors. Only expected API 404s (no resume data). The run used a Playwright CORS shim, see finding F1. |
| 3. Expo app on a simulator and on a real phone | PARTIAL | jest 78/78 in 16 suites, `tsc` clean. iOS simulator BLOCKED (no `simctl`/Xcode), no Android SDK. A bug was fixed (see Fixes). Web target is not supported (F4). Real phone: owner step E in `docs/phase-7-1-owner-steps.md`. |
| 4. Ollama run, fallback off and no model | PARTIAL | Ollama is not installed here. Provider tests (ai_providers, study_plan, rewrite, letters, interview): 65 passed. Scratch API with `AI_LLM_PROVIDER=ollama` at a closed port: fallback `none`, and `gemini` without a key, both gave 201 with `mode=rules` for study plans (`use_ai` true and false), no crash. A run against a real Ollama model is owner step G. |
| 5. Extension autofill on 2 to 3 real ATS apply pages | PARTIAL (live static HTML only), real Chrome run BLOCKED-PENDING-OWNER | Static HTML fetched with `curl` (no scripts run, nothing submitted) and the shipped mappers run over it in jsdom (synthetic pack). Greenhouse `job-boards.greenhouse.io/monzo/jobs/<id>` (HTTP 200, 1 form, 26 controls): 5 fields filled (first name, last name, email, phone, city), CV left for manual attach, 11 keys not found (cover letter, links, right to work, sponsorship, notice, start, salary, employer, why this role). Lever `jobs.lever.co/zopa/<id>/apply` (HTTP 200, 1 form, 114 controls): 8 filled (full name, email, phone, current employer, city, LinkedIn, GitHub, website), CV manual, 7 not found. Ashby `jobs.ashbyhq.com/multiverse/<id>/application` (HTTP 200, 0 forms, 0 controls in static HTML): JavaScript-rendered, 0 fields mapped, PARTIAL by construction. Not found keys are mostly employer-specific custom questions, which the extension is meant to leave to the user. Real Chrome load, pairing and click are owner step H. Files: `/tmp/skr-p71-evidence/ats/` (`probe-result.json`, the three HTML files). |
| 6. Search before and after on real data | PASS (offline metrics), qualitative live | Concept embedder: keyword nDCG@10 0.581 and recall 0.424, hybrid 0.906 and 0.758. Real `bge-small-en-v1.5`: keyword 0.581 and 0.424, hybrid 0.762 and 0.614 (hybrid is slightly worse on "site reliability engineer" and "build data pipelines"). Live scratch index of 3285 jobs (greenhouse 3098, lever 177; ingestion capped at 600 s, 24 of 39 boards done, Adzuna skipped): top-5 overlap between keyword and hybrid 0/5 to 4/5, Berlin Kubernetes query 1/5 overlap, neither clearly better. There are no relevance labels for live data, so the live part is a judgement, not a score. |
| 7. GitHub Actions | PASS locally, BLOCKED for a real run | Every `ci.yml` command replayed locally: actionlint clean, backend 1234 passed in 574 s (before the Phase 7.1 fixes), migrations up/down/up, OpenAPI drift none, web lint and build, extension build, vitest and jest. Needs a push: action versions, Python 3.15 and Node 26 availability, the `postgres:19` service image, the link-check schedule. `link-check.yml` commands were not run. |
| 8. UK gender pay gap CSV and Companies House | PASS (pay gap, after a fix), BLOCKED (Companies House live) | The live 2025 CSV header contains every column the importer reads. Dates use `YYYY/MM/DD HH:MM:SS`, which the importer could not parse (reporting year would have been null). Fixed, with the real 27-column header as fixture. Dry run on the real file: 11,212 rows, 11,207 employers, 2 of 2 seeded scratch companies matched. OGL v3.0 text confirmed on the source page. Companies House base URL and basic auth match the docs, but live calls need an API key we do not have. |
| 9. Guardrail and "Go" skill gaps | PASS | Guardrail: ordinary-word employer names (bright, target, square, apple) after `at`, `joined` or `left` are now flagged in any case. 3 new tests failed on the old code (3 failed, 60 passed) and pass now. Go: 11 realistic multi-section synthetic resumes (go to market, go-to, let's go, Go lists, Golang, `Go (Golang)`, all-caps headings) pass with no classifier change. `test_skill_ambiguity` 46 passed. |
| 10. Cold start and latency | PASS (with a finding) | Cold start to `/health` 200: 13.95 s first boot (migrations and index creation), 6.92, 6.99 and 6.91 s on restarts. Warm latency over 50 calls: keyword p50 228 ms and p95 275 ms, hybrid p50 427 ms and p95 528 ms. See F2. |
### Findings (not fixed)
- F1, medium: the API CORS `allow_origins` is hard-coded to `http://localhost:3000` in `services/api/app/main.py`. Any other web origin (the VPS in 7.5) breaks every signed-in browser call (`/me`, `/telemetry/events`). Needs a `CORS_ALLOW_ORIGINS` setting before deployment.
- F2, low: `/health` returns 200 before the embedding model loads. The first hybrid search after each start took 10.06 to 10.14 s. Warm the model at startup or gate readiness on it (7.2).
- F3, low: pay gap matching is by normalized name only. The CSV also has `CompanyNumber`, which Companies House shares; using it would remove name collisions. Not done.
- F4, low: the Expo web target is not supported. The project has no `react-native-web`, and with it added the app still fails on `expo-secure-store` (no web implementation).
- F5, low: a sentence-initial ordinary-word employer with no cue word or company suffix ("Bright hired me") is not flagged by the guardrail unless it is a multi-word known name. Documented limit.
- F6, info: Ashby apply pages are JavaScript-rendered, so the extension cannot be checked against them without a real browser (owner step H).
### Fixes made in Phase 7.1
- `services/api/app/services/hr_sources.py` and `tests/fixtures`, `tests/test_hr_sources.py`: parse `YYYY/MM/DD HH:MM:SS` dates; real 27-column header fixture.
- `services/api/app/services/guardrail.py`, `tests/test_guardrail.py`: flag ordinary-word employer names after cue words in any case (3 new tests); Go resume cases added to `tests/test_skill_ambiguity.py`.
- `apps/mobile/src/lib/config.ts`, `push.ts` and a jest test: read each `EXPO_PUBLIC_*` variable by literal name. Expo inlines only literal reads, so before this fix the API URL, Supabase URL and anon key, recruiter flag and EAS project id were ignored in bundles (the web bundle threw "supabaseKey is required").
- `scripts/verify-phase-7-1-fresh-run.sh` (new, added to the `bash -n` list in `ci.yml`) and `docs/phase-7-1-owner-steps.md` (new).
### Final integration run (with the company logos feature)
- `services/api` full pytest on scratch Postgres 55437: 1302 passed, 19 warnings, 825 s (venv with the API requirements; system `python3` has no pytest).
- Migration `0017_company_logos` on scratch Postgres: `upgrade head` (4 logo columns on `companies`), `downgrade -1` (0 logo columns, at `0016_review_tombstone_marker`), `upgrade head` again (4 columns, at `0017_company_logos`).
- `pnpm -r typecheck`: shared, extension, mobile, web all clean. `@skillradar/shared` tests 74 passed (7 files), web 15 passed (2 files), mobile 78 passed (16 suites), extension 95 passed (4 files). Run in a `/tmp` mirror because pnpm cannot write under `~/Desktop`.
- Web `lint` clean and `next build` succeeded.
- OpenAPI drift: `export_openapi.py` then `pnpm --filter @skillradar/shared generate` produced no change in `packages/shared`.
- `bash -n scripts/*.sh`: clean.
### Not verified and why
- GitHub Actions on a push (needs a push; owner decides when).
- `act` is not installed, so workflows were replayed command by command.
- Ollama and any real local model (not installed, no 5 GB pull).
- Playwright was not installed in the repo; the walkthrough used a throwaway runner outside the repo.
- iOS simulator and Android emulator (no Xcode `simctl`, no Android SDK), and a real phone with Expo Go.
- A real Chrome loading the unpacked extension, and any click on a live apply page.
- A from-scratch `make up` with the real Supabase CLI stack and `make reset-demo`.
- Companies House live calls (no API key).
- Live search quality against labelled data (none exists).
### Open decisions for the owner
- Run the wipe and `make up` (steps A to D), Expo Go (E), extension (H) and, if you want, Ollama (G). Send back the output.
- Approve adding a `CORS_ALLOW_ORIGINS` setting (F1) in 7.2 or 7.5.
- Decide whether to push the branch so CI can run for real (item 7).
- Decide whether `CompanyNumber` matching for pay gap (F3) is worth doing before Companies House is enabled.
- Decide how to handle the hybrid regression on two queries with the real embedding model (item 6): accept, or tune.
Career roles tests (slice 1 of `docs/career-graph.md`): `tests/test_career_roles.py` (taxonomy validation, the synthetic Elasticsearch engineer resume in `tests/career_helpers.py` gets Search engineer as a strong match and observability, SIEM, big-data and AI-search roles with evidence, every evidence title and skill occurs in the resume text, a frontend-only resume and a bare "Elasticsearch" mention make no claim, scores are integers 0..100, adjacency never lifts a family to strong, `jobs_asking` is null for terms outside the skill catalogue, salary needs `MIN_SALARY_SAMPLE`, no resume gives the guided `needs_resume` state and never a 404, pin and hide persist with undo, embeddings only reorder equal tier and score and a failing embedder keeps `rules` mode, optional LLM phrasing with a fake provider, no resume text or titles in logs), rows in `test_route_protection.py` and `test_isolation.py`, and `tests/test_db_migrate.py` for migration `0018`. Web: `apps/web/app/profile/career-roles.test.tsx`; shared: the `getCareerRoles` and `setCareerRolePreference` case in `client.test.ts`.
Career graph tests (slice 2): `tests/test_career_graph.py` (each stage, node caps, preferred country first, small locations merged into Other locations, "Few open roles" flag with no padding, zero-job family with an Alert me suggestion, hidden roles excluded and rejected, pinned no-resume path with null fits, integer fits within 0..100, 422 and 404 cases, no resume text in logs), rows in `test_route_protection.py` and `test_isolation.py`. Shared: `career-graph.test.ts` (layout determinism, no overlap, colour contrast of at least 4.5:1, re-centring drops later selections) and the `getCareerGraph` case in `client.test.ts`. Web: `apps/web/components/career/career-list.test.tsx`.

## Profile, resumes and agent prefill tests
Backend (scratch `postgres:19-alpine` container `skr-pa-pg` on host port 55471, venv from `services/api/requirements.txt`, never the real ports; use a separate database per run because parallel worktrees can share `skillradar_test`): `tests/test_resumes_api.py` (list, upload cap 409, primary, rename, replace, re-parse, delete removes derived data, isolation), `tests/test_resume_scoring.py` (scores 0..100, bands, renormalising, no-text and no-file fallbacks, rules only), `tests/test_agent_prefill.py` (prefill from the active resume, evidence, missing skills, suggestion and approval, rebuild on resume change, guardrail empties invented facts, no model needed), additions to `tests/test_screening.py`, `tests/test_agent_pack.py`, `tests/test_profile_overview.py`, `tests/test_extension_api.py` and `tests/test_db_migrate.py` (migration `0022_resume_management`, checked from 0021 on a scratch `skillradar_mig` database only). Web (vitest): `resumes-panel`, `score-cards`, `overview-sections` and `review-view` tests. Mobile (jest): `profile.test.ts` (score clamping, resume title) and `agent.test.ts` (awaiting approval, evidence and missing lines). Extension (vitest): `awaiting_approval` in `fill.ts`. Frontend commands run in a `/tmp` mirror because pnpm cannot write under `~/Desktop`.
Not verified: real browser rendering of the profile page and review screen, runs on a phone, the extension on live employer pages, local Ollama phrasing (resume features use rules only), and the migration against the owner's real database (the orchestrator applies it after a dump).
