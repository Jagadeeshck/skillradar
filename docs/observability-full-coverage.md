# SkillRadar full observability coverage

Milestone 7 makes Elastic APM and ECS business logs the primary observability path for API, ingestion, search, recommendations, and resume analysis.

## APM trace map

Primary ingestion transaction:

```text
POST /ingestion/runs
  ingestion.run
    ingestion.provider.fetch
    ingestion.provider.parse
    ingestion.normalise
    ingestion.dedupe
    job.classify.batch
    db.upsert_jobs
      db.company.get_or_create
      db.job.upsert
      db.job_skill.upsert
    elasticsearch.index_jobs
      elasticsearch.index.create
      elasticsearch.index.job
      elasticsearch.index.batch
    db.ingestion_run.update
    ingestion.complete
```

Additional traced workflows:

- `elasticsearch.search.jobs` for job search.
- `recommendation.load_profile`, `recommendation.load_candidate_jobs`, `recommendation.score_jobs`, `recommendation.persist_results`, `recommendation.return_response`.
- `resume.extract.file`, `resume.extract.pdf`, `resume.extract.docx`, `resume.extract.txt`, `resume.parser.detect_skills`, `resume.parser.detect_seniority`, `resume.parser.detect_target_roles`, `resume.profile.persist`.

## Transaction and span naming

- API route transactions keep the HTTP route name from the Elastic APM Starlette middleware.
- Ingestion explicitly sets the transaction name to `ingestion.run` so feed runs are easy to filter.
- Spans use stable dot-separated names and low-cardinality labels.

## Safe labels and context

Allowed low-cardinality labels include:

- `skillradar.source`
- `skillradar.provider`
- `skillradar.mode`
- `skillradar.jobs_found`
- `skillradar.jobs_parsed`
- `skillradar.jobs_created`
- `skillradar.jobs_updated`
- `skillradar.jobs_failed`
- `skillradar.duration_ms`
- `skillradar.index_name`
- `elasticsearch.index`
- `skillradar.search_query_present`
- `skillradar.search_results_count`
- `skillradar.resume_file_type`
- `skillradar.resume_size_bucket`
- `skillradar.skills_count`
- `skillradar.seniority`
- `skillradar.target_role_count`

Raw resume text, raw job descriptions, secrets, tokens, request bodies, and full user-uploaded content must never be placed into labels, logs, APM context, or exception messages.

## ECS business event catalogue

All business events use `event.dataset=skillradar.business`.

| Category | Action |
| --- | --- |
| ingestion | `ingestion.provider_fetch.started` |
| ingestion | `ingestion.provider_fetch.completed` |
| ingestion | `ingestion.parse.completed` |
| ingestion | `ingestion.dedupe.completed` |
| ingestion | `ingestion.persist.completed` |
| ingestion | `ingestion.index.completed` |
| ingestion | `ingestion.source.blocked_for_compliance` |
| ingestion | `ingestion.source.failed` |
| ingestion | `ingestion.run.started` |
| ingestion | `ingestion.run.completed` |
| ingestion | `ingestion.run.failed` |
| search | `elasticsearch.index.success` |
| search | `elasticsearch.index.failure` |
| resume | `resume.uploaded` |
| resume | `resume.analysed` |
| recommendations | `recommendations.generated` |
| frontend | `frontend.event` with safe event names such as `source.created`, `job.search.filtered`, and `recommendation.clicked` |

## Kibana data views

Recommended data views:

- `traces-apm*` for Elastic APM service traces.
- `logs-*` or the configured application log data stream for ECS business events.
- `metrics-apm*` for service metrics.
- `jobs-v1` for indexed job documents.

## Dashboards to build

1. Ingestion health: runs, provider mode, jobs found/created/updated/failed, duration, and latest failure reason.
2. Provider compliance: blocked/mock-only/needs-review sources and attempted runs.
3. Search health: index success/failure rate, batch indexing counts, query-present percentage.
4. Recommendation quality: candidate jobs, recommendations returned, average match score.
5. Resume analysis health: file type, size bucket, skills detected, target role count.

## Screenshots for DataObs evidence

Capture screenshots of:

- A full `ingestion.run` trace waterfall with nested spans.
- ECS business event log stream filtered to `event.dataset: skillradar.business`.
- Ingestion provider dashboard by `skillradar.provider` and `skillradar.mode`.
- Search/indexing dashboard for `jobs-v1`.
- Compliance dashboard showing LinkedIn/Indeed mock-only modes.

## Privacy and telemetry guardrails

- No raw resume text in telemetry.
- No full job descriptions in labels.
- No secrets/tokens in labels, logs, custom context, or errors.
- Prefer hashed identifiers, e.g. `skillradar.resume_profile_id_hash`.
- Keep labels low cardinality and place only non-sensitive aggregate metadata in custom context.

## Troubleshooting APM transactions

### Service map is visible but Transactions tab is sparse

If the service map shows `skillradar-api` dependencies such as PostgreSQL or Elasticsearch but the APM Transactions tab does not clearly show API work, first generate deterministic traffic with the diagnostic transaction endpoint:

```bash
curl -X POST http://localhost:8000/observability/apm/test-transaction
```

The endpoint names the transaction `skillradar.apm.test_transaction` and emits stable spans for `db.test_query`, `redis.test_ping`, `elasticsearch.test_ping`, and `app.test_work`. It is safe for local/dev because it counts jobs, pings dependencies, writes only a non-sensitive short-lived Redis demo key, and does not capture request bodies or resume text.

### Query `traces-apm*` directly

Kibana UI filters can hide documents that are present in Elasticsearch. Query DataObs Elasticsearch directly when debugging:

```bash
DATAOBS_ELASTICSEARCH_URL=http://localhost:9200 \
ELASTIC_PASSWORD=<dataobs-elastic-password> \
./scripts/check-apm-data.sh
```

The script calls `/observability/apm/status`, triggers `/observability/apm/test-transaction` five times, calls `/jobs` and `/dashboard/stats`, and then checks `traces-apm*` for the SkillRadar service transaction and diagnostic spans.

### Check `processor.event=transaction`

APM trace data contains different processor event types. Use `processor.event: transaction` when looking for route-level entries such as `skillradar.apm.test_transaction`, `skillradar.jobs.list`, and `skillradar.dashboard.stats`. Use `processor.event: span` when looking for dependency spans such as `redis.test_ping`, `db.test_query`, and `elasticsearch.test_ping`.

### Check the environment filter

The API reports `ELASTIC_APM_ENVIRONMENT` in `/observability/apm/status`. Make sure Kibana's environment filter matches that value, for example `local`, or clear the environment filter while troubleshooting.

### Redis appears only when app code calls Redis

Elastic Agent Redis metrics can be healthy even when Redis is absent from the APM service map. Redis appears in APM traces only when SkillRadar application code actually performs Redis operations on a sampled transaction. Trigger `/observability/apm/test-transaction` to force a Redis ping plus safe demo set/get operations in the request path.
