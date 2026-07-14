# SkillRadar demo checklist

Use this checklist for safe local demonstrations of the job-intelligence MVP and recruiter people-search POC without adding authentication, restricted-source scraping, or production LLM calls.

## Choose the demo

- [ ] Use `make demo` for jobs, resumes, recommendations, and dashboard metrics.
- [ ] Use `make people-search-poc` for synthetic candidate search, facets, filters, geo search, and pagination.
- [ ] Review [`people-search-poc-start.md`](people-search-poc-start.md) before presenting the recruiter-search POC.

## Start the app

- [ ] Confirm `.env.example` keeps `ELASTIC_APM_ENABLED=false` unless intentionally testing APM.
- [ ] Start the default stack:

  ```bash
  make dev
  ```

- [ ] Open the web app at <http://localhost:3000>.
- [ ] Confirm API health at <http://localhost:8000/health>.
- [ ] Optionally run the standard smoke test:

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

## Recruiter people-search POC

- [ ] Run:

  ```bash
  make people-search-poc
  ```

- [ ] Confirm the launcher reports `SkillRadar people-search POC PASS`.
- [ ] Confirm `candidate-profiles-v1` exists.
- [ ] Confirm `candidate-profiles` resolves to the physical index.
- [ ] Open <http://localhost:8000/people-search/capabilities>.
- [ ] Confirm the capabilities response lists faceted, geo, and hybrid-vector modes and `search_after` pagination.
- [ ] Open FastAPI docs at <http://localhost:8000/docs> and locate `POST /people-search/query`.
- [ ] Run an Elasticsearch skill plus UK location query.
- [ ] Demonstrate include and exclude filters.
- [ ] Demonstrate AND logic across multiple skills.
- [ ] Demonstrate a 50-mile geo-radius query around London.
- [ ] Show returned facet buckets for skills, titles, companies, or locations.
- [ ] Use `page_size: 1`, copy `next_search_after`, and request the next page.
- [ ] Explain that the synthetic POC does not prove 200-million-profile capacity or semantic relevance.
- [ ] Do not use random vectors as evidence of meaningful semantic search quality.

## People-search screenshots and evidence

- [ ] Capture the capabilities response.
- [ ] Capture a recruiter query request and response.
- [ ] Capture include/exclude filters and facet buckets.
- [ ] Capture the candidate index and alias from Elasticsearch.
- [ ] Capture `took_ms`, timeout state, total relation, result count, and cursor fields.
- [ ] Use synthetic names and avoid real candidate PII.
- [ ] Clearly label local latency as a functional POC result, not a production benchmark.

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
- [ ] Confirm people-search telemetry does not contain raw candidate documents, emails, phone numbers, unrestricted query text, or other unnecessary PII.

## Capture Elastic APM screenshots

If APM is enabled for the demo environment:

- [ ] Service map for `skillradar-api`.
- [ ] Transactions list by route.
- [ ] Latency/p95 view for `/jobs`, `/resume/analyse`, `/recommendations/jobs`, and `/people-search/query`.
- [ ] Resume analysis trace waterfall.
- [ ] Recommendation scoring trace waterfall.
- [ ] People-search request timing with bounded, non-PII labels.
- [ ] Error overview showing invalid `422` requests as client validation responses, not API crashes.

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
- [ ] For people search, describe planned metrics such as query class, P50/P95/P99, timeout rate, facet latency, pagination depth, and anonymized relevance feedback without claiming they are fully implemented.

## Final safety checks

- [ ] `ELASTIC_APM_ENABLED=false` default still works.
- [ ] Standard smoke test passes locally.
- [ ] People-search POC launcher passes locally.
- [ ] No raw resume text appears in API logs, business events, APM labels, or indexed job documents.
- [ ] No real candidate PII or restricted-source profile data is used.
- [ ] Demo data is synthetic.
- [ ] Presentation distinguishes implemented Phase 0 capability from target production architecture and future scale validation.
