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
