# Local demo startup

Use the local demo workflow when you want the full SkillRadar stack running with sample jobs, dashboard data, recommendations, and the Elasticsearch job index populated.

## Start the full local demo

```bash
make demo
```

`make demo` runs `scripts/start-local-demo.sh`, which:

1. Creates `.env` from `.env.example` if `.env` does not exist.
2. Starts the Docker Compose services with `docker compose up -d --build`.
3. Waits for the API health endpoint at `http://localhost:8000/health`.
4. Waits for host Elasticsearch at `http://localhost:9201`.
5. Seeds sample jobs through `POST http://localhost:8000/seed`.
6. Verifies jobs, dashboard stats, and the `jobs-v1` Elasticsearch index.

When it passes, open:

- Web: <http://localhost:3000>
- API docs: <http://localhost:8000/docs>
- Elasticsearch: <http://localhost:9201>

## Seed sample jobs

Seed from inside the Docker Compose API container:

```bash
make seed
```

This runs:

```bash
docker compose exec api python -m app.scripts.seed
```

This is the safest default for Docker-based local testing because the API container can resolve the Compose PostgreSQL hostname `postgres`.

## Seed through the API

Seed through the running FastAPI service:

```bash
make seed-api
```

This runs:

```bash
curl -X POST http://localhost:8000/seed
```

The seed workflow is idempotent for the sample data: repeated runs update existing sample jobs matched by company and title instead of creating duplicates.

## Verify jobs

```bash
curl http://localhost:8000/jobs
```

You should see the sample jobs, each with `status` set to `open`.

## Verify recommendations

1. Open <http://localhost:3000/resume>.
2. Upload a resume file.
3. SkillRadar analyses the resume and requests job recommendations from the seeded open jobs.

If no open jobs are loaded, the resume page shows an empty state with a link to `/jobs` and instructions to run `make seed-api` or `make demo` before analysing again.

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

- If the dashboard has no jobs, run `make seed-api`.
- If `make demo` reports false failures for seeding, `/jobs`, or dashboard stats even though API responses show jobs, check that `python3` is installed for the script's JSON validation.
- To force the Python executable used by the demo JSON checks, run `PYTHON_BIN=python3 make demo`.
- If seed fails from the host, use `docker compose exec api python -m app.scripts.seed`.
- Host Elasticsearch is `http://localhost:9201`.
- Container Elasticsearch is `http://elasticsearch:9201`.
- `API_INTERNAL_URL` must be `http://api:8000` in Docker.
- `NEXT_PUBLIC_API_URL` must be `http://localhost:8000` for browser calls.
- Do not change the API container Elasticsearch URL to `localhost:9201`; keep Docker-internal Elasticsearch as `http://elasticsearch:9201`.
- If Elasticsearch is running but the API cannot index jobs, check that `docker-compose.yml` sets `http.port: 9201`, `ports` is `"9201:9201"`, `ELASTICSEARCH_URL` is `http://elasticsearch:9201`, and host `curl` commands use `http://localhost:9201`.
