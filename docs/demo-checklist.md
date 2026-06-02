# SkillRadar demo checklist

Use this checklist for a safe local demo of the MVP without adding authentication, scraping, or LLM calls.

## Start the app

- [ ] Confirm `.env.example` keeps `ELASTIC_APM_ENABLED=false` unless intentionally testing APM.
- [ ] Start the default stack:

  ```bash
  make dev
  ```

- [ ] Open the web app at <http://localhost:3000>.
- [ ] Confirm API health at <http://localhost:8000/health>.
- [ ] Optionally run the smoke test:

  ```bash
  make smoke-test
  ```

## Seed jobs

- [ ] Seed demo jobs from the API:

  ```bash
  make seed
  ```

- [ ] Open <http://localhost:3000/jobs>.
- [ ] Confirm jobs show companies, role families, detected skills, and SkillRadar scores.
- [ ] Confirm `/dashboard/stats` has `total_jobs > 0`.

## Upload sample resume

- [ ] Use a safe synthetic TXT, PDF, or DOCX resume.
- [ ] Do not use real personal data in demo recordings.
- [ ] Upload the resume from <http://localhost:3000/resume>.
- [ ] Confirm seniority, target roles, and extracted skills are shown.
- [ ] Check logs and confirm raw resume text is not emitted as observability data.

## Generate recommendations

- [ ] Generate job recommendations after the resume profile exists.
- [ ] Confirm recommendations are ranked by match score.
- [ ] Capture the recommendation list and any missing-skill guidance.

## Open dashboards

- [ ] Open <http://localhost:3000/dashboard> for SkillRadar product metrics.
- [ ] Capture total jobs, core tech roles, remote jobs, top hiring companies, and jobs by role family.
- [ ] Capture jobs and companies pages if useful for the story.

## Capture API logs

- [ ] Follow API logs:

  ```bash
  make logs-api
  ```

- [ ] Capture ECS JSON fields for request logs: `event.dataset=skillradar.api`, `url.path`, `http.response.status_code`, and `labels.request_id`.
- [ ] Capture business events: `job.created`, `job.classified`, `resume.analysed`, `recommendations.generated`, `frontend.event`, and `elasticsearch.index.success`.

## Capture Elastic APM screenshots

If APM is enabled for the demo environment:

- [ ] Service map for `skillradar-api`.
- [ ] Transactions list by route.
- [ ] Latency/p95 view for `/jobs`, `/resume/analyse`, and `/recommendations/jobs`.
- [ ] Resume analysis trace waterfall.
- [ ] Recommendation scoring trace waterfall.
- [ ] Error overview showing the invalid telemetry `422` as an expected client validation response, not an API crash.

## Capture Elastic Agent/System/Docker screenshots

When using `make dev-observability` or a Fleet-enrolled agent:

- [ ] Elastic Agent health/enrollment status.
- [ ] System CPU, memory, disk, and network dashboard.
- [ ] Docker container metrics for API, web, Postgres, Redis, and Elasticsearch.
- [ ] Container logs view filtered to the API container.

## Capture business KPI dashboard screenshots

- [ ] Jobs classified over time.
- [ ] Resumes analysed over time.
- [ ] Recommendations generated over time.
- [ ] Frontend page views or job views from `/telemetry/events`.
- [ ] Elasticsearch indexing success/failure counts.
- [ ] Top skills and role families from indexed jobs.

## Final safety checks

- [ ] `ELASTIC_APM_ENABLED=false` default still works.
- [ ] Smoke test passes locally.
- [ ] No raw resume text appears in API logs, business events, APM labels, or indexed job documents.
- [ ] Demo data is synthetic.
