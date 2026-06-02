# SkillRadar testing guide

This guide covers the Milestone 5 local checks for backend tests, frontend verification, the Docker smoke test, and Elastic observability validation.

## Local test sequence

From the repository root:

```bash
# Backend unit/API tests. Requires a reachable Postgres database.
cd services/api
python -m pip install -r requirements.txt
TEST_DATABASE_URL=postgresql+psycopg://skillradar:skillradar@localhost:5432/skillradar_test python -m pytest

# Frontend checks.
cd ../../apps/web
npm install
npm run typecheck
npm run lint
npm run build
```

The API tests use the configured `TEST_DATABASE_URL`/`DATABASE_URL` and recreate the schema between tests. TODO: replace this MVP-compatible approach with per-test transaction rollbacks once route handlers stop committing directly.

## Smoke test usage

The smoke test assumes the API and Elasticsearch are already running locally:

```bash
make dev
# In another terminal after services are healthy:
make smoke-test
```

Optional endpoints can be overridden:

```bash
API_URL=http://localhost:8000 ELASTICSEARCH_URL=http://localhost:9201 ./scripts/smoke-test.sh
```

The smoke test checks API health, `x-request-id` propagation, sample job seeding, `/jobs`, `/dashboard/stats`, Elasticsearch reachability, the `jobs-v1` index, accepted frontend telemetry, and rejected invalid telemetry. It prints `PASS`/`FAIL` per check and exits non-zero on any failure.

## Common failures

- **API health fails:** the API container may still be starting, Postgres may be unhealthy, or port `8000` may be in use.
- **Seed jobs fails:** check API logs with `make logs-api`; database migrations/table creation may have failed.
- **`jobs-v1` index missing:** the API creates the index on startup and when indexing jobs. Restart the API or run `make seed`, then retry.
- **Elasticsearch unreachable:** wait for the Elasticsearch container to finish booting, or inspect it with `docker compose logs elasticsearch`. If testing from inside Docker, use `http://elasticsearch:9201`; if testing from the host machine, use `http://localhost:9201`.
- **Elasticsearch is running but the API cannot index jobs:** check that `docker-compose.yml` sets `http.port: 9201`, `ports` is `"9201:9201"`, `ELASTICSEARCH_URL` is `http://elasticsearch:9201`, and host `curl` commands use `http://localhost:9201`.
- **Frontend build fails:** run `npm install` in `apps/web` and then retry `npm run typecheck` before `npm run build`.
- **Web container API fetches fail with `ECONNREFUSED 127.0.0.1:8000` or `ECONNREFUSED ::1:8000`:** the web container is trying to call `localhost`, which points to the web container itself instead of the FastAPI service. Set `API_INTERNAL_URL=http://api:8000` for Docker server-side Next.js fetches while keeping `NEXT_PUBLIC_API_URL=http://localhost:8000` for browser/client-side calls.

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

## Check the `jobs-v1` index

After seeding jobs, verify Elasticsearch directly:

```bash
curl -s http://localhost:9201/jobs-v1
curl -s 'http://localhost:9201/jobs-v1/_search?pretty' \
  -H 'Content-Type: application/json' \
  -d '{"query":{"match_all":{}},"size":3}'
```

Expected result: `jobs-v1` exists and documents contain job fields such as `title`, `description`, `company`, `role_family`, `skills`, and `skillradar_score` without resume profile data.

## CI behavior

GitHub Actions run backend tests, frontend typecheck, and frontend build. The smoke test is documented and its script is checked for executability, but it is not run in CI until the job provisions the full Docker Compose stack with API, PostgreSQL, Redis, and Elasticsearch services.
