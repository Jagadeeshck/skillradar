# Glossary

Terms as SkillRadar uses them, in alphabetical order. British English throughout.

| Term | Meaning |
|---|---|
| Adzuna | A third-party job search API. The code exists but runs only when `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` are set. Disabled by default. |
| Admin | Role that runs ingestion, approves discovered boards and grants roles. Never self-assigned. See [`auth-and-roles.md`](auth-and-roles.md). |
| Agent (SkillRadar Agent) | Prepares a daily shortlist and application packs for a job seeker. Every application waits in an approval queue and nothing is sent for you. See [`skillradar-agent.md`](skillradar-agent.md). |
| Alembic | The database migration tool. The schema head is `0022_resume_management`. |
| Alias (`jobs`) | An Elasticsearch name that points at the current jobs index (`jobs-v2`). `make reindex-jobs` builds a new index and swaps the alias. |
| APM / RUM | Elastic application performance monitoring (API) and real user monitoring (browser). Optional, sent to the separate `dataobs-poc` stack. |
| ATS (applicant tracking system) | Employer software that hosts job boards. SkillRadar reads the public job APIs of Greenhouse, Lever, Ashby, SmartRecruiters and Workable. Also the name of the "ATS score". |
| ATS score | SkillRadar's own rule-based estimate of how readable a resume is to applicant tracking systems. It is not a score from a real vendor. See [`resume-tools.md`](resume-tools.md). |
| bge-small | The local embedding model `BAAI/bge-small-en-v1.5`. It produces 384-dimension vectors for the `embedding` field. |
| BM25 | The keyword ranking Elasticsearch uses. One of the two legs of hybrid search. |
| Board | A company's public job board on one ATS, stored in `company_boards`. It has an origin (`registry` or `discovered`) and a review status. |
| Board discovery | `python -m app.scripts.discover_boards`, run by hand. It finds candidate boards, validates each with one public API probe and saves them as pending. |
| Brave | An optional paid search provider for web discovery. Results are shown once and never stored. |
| Catch-up | One ingestion pass queued when the worker starts if the last finished pass is too old. |
| Celery beat | The scheduler inside the `worker` container. It runs ingestion, alerts, agent checks and push delivery. |
| Closed job | A job that disappeared from its board for enough consecutive complete fetches. It is excluded from search and fit, but stays visible to people who saved or applied to it. |
| Discovered board | A board found by board discovery. It stays disabled until an admin approves it. |
| Elasticsearch | The search engine and the **only** vector database. PostgreSQL has no pgvector. |
| Fit | A resume-aware ranking of jobs (`GET /jobs/fit`) with explanations. |
| Friends beta | The planned invite-only test with 5 to 10 people. See [`roadmap.md`](roadmap.md). |
| Hybrid search | BM25 and kNN run as two Elasticsearch queries and fused in the API with reciprocal rank fusion (`hybrid_search.py`). |
| Ingestion | Fetching, parsing, de-duplicating, classifying and indexing jobs from enabled boards, then reconciling which jobs have closed. |
| `jobs-v2` | The current Elasticsearch jobs index, with the `embedding` dense vector field. |
| JWKS | A published set of public keys. The API uses it to verify Supabase tokens. |
| kNN | Nearest-neighbour search over vectors. One of the two legs of hybrid search. |
| KJC InfoTech Limited | The company that owns SkillRadar. |
| Migration | A versioned database schema change applied with Alembic. |
| Missed run | A complete fetch of a board that did not contain a job. A job closes after `JOB_CLOSE_AFTER_MISSES` of them. |
| Ollama | A local model runner on the host. Optional. Used for resume parsing and rephrasing. |
| Own discovery | The default web discovery provider (`own`). A user's search reads only our database of validated boards, and no query leaves SkillRadar. |
| PII | Personally identifiable information. Resumes are PII. See [`security-and-privacy.md`](security-and-privacy.md). |
| Primary resume | The one resume of up to five that every other feature reads. |
| Probe | One public API request used to validate a candidate board (HTTP 200 and at least one job). |
| Reconcile | The step after a board fetch that counts missed runs and closes jobs that have gone, with a grace period and a cap per pass. |
| Recruiter | Role that uses people search and saved searches. Recruiter data is synthetic for now. |
| Registry | The list of 39 company boards in `services/api/app/data/company_boards.json`. |
| Reranker | An optional local cross-encoder that reorders the top of the fit list. Off by default (`RERANKER_ENABLED=false`). |
| RRF | Reciprocal rank fusion. Combines two ranked lists by rank, not by raw score. |
| Supabase | The sign-in service (local Supabase CLI now). It issues tokens. Roles live in the API `users` table. |
| `supabase_vector_*` | A container started by the Supabase CLI for its own stack. It is not SkillRadar's vector database. |
| Web discovery | The optional "From the wider web" panel. Per-user opt-in, off by default. Providers: `own`, `brave`, `searxng` (dev only), `mock` and `none`. |
| Worker | The Celery container that runs scheduled and background tasks. |
