# SkillRadar

SkillRadar is an AI-powered career and talent intelligence platform for technology professionals and recruiting teams. It helps users upload a resume, extract skills and experience, scan terms-compliant job sources, classify jobs by skill relevance, discover high-fit roles, and build toward recruiter-grade candidate search.

The MVP is intentionally broad: it is not limited to Elasticsearch. SkillRadar is designed to support Java, Go, Kubernetes, DevOps, SRE, MLOps, data engineering, cloud, security, observability, Elasticsearch, OpenSearch, Kafka, Snowflake, Databricks, and future domains.

## Why SkillRadar exists

Job search is noisy. Search portals often optimize for keywords rather than actual fit, and candidates spend time reading roles that do not match their skills, seniority, or goals. Recruiters also need a structured, explainable way to find people using skills, companies, titles, location, experience, education, and semantic similarity. SkillRadar creates a shared career-intelligence layer for both problems.

## MVP features

- Resume analysis for skills, seniority, target roles, titles, years of experience and education: rules first, optional local LLM (Ollama), optional cloud fallback. See [`docs/ai-providers.md`](docs/ai-providers.md).
- Sign-in with Supabase Auth and job seeker / recruiter / admin roles. See [`docs/auth-and-roles.md`](docs/auth-and-roles.md).
- Expo (React Native) mobile app in `apps/mobile`.
- Public ATS job-feed ingestion for Greenhouse and Lever, optional respectful RemoteOK public API ingestion, run status tracking, classification, and best-effort Elasticsearch indexing.
- Rule-based classifier for skill signals and role families.
- FastAPI backend with jobs, companies, resume analysis, recommendations, SQLAlchemy models, Pydantic schemas, and Alembic migrations.
- Next.js dashboard with shadcn/ui-style components, Tailwind CSS, a jobs table layout ready for TanStack Table, and dashboard cards ready for Recharts visualizations.
- PostgreSQL, Redis, and Elasticsearch local development services through Docker Compose.
- Job seeker flow (Phase 2): explainable match scores with a missing-skill action plan, an application tracker with status history, job alerts evaluated by a Celery beat worker, and in-app notifications on web and mobile. See [`docs/job-seeker-flow.md`](docs/job-seeker-flow.md).
- Recruiter search UI (Phase 2): web search builder with include/exclude facets, pagination and saved searches, plus a read-only mobile search tab. See [`docs/recruiter-search.md`](docs/recruiter-search.md).
- Admin role (Phase 2): ingestion, seeding, source and APM routes require `admin`; roles are granted with `make grant-role`.
- Resume tools (Phase 4): ATS readiness check with our own heuristic score, UK and US spelling and grammar checks, guarded rewrite suggestions, tailored CV versions with DOCX and PDF download, and cover letters and recruiter emails per application that never invent facts. See [`docs/resume-tools.md`](docs/resume-tools.md).
- Interview preparation (Phase 4): questions per job or role, STAR prompts mapped to your CV, a company summary from our own data and a practice rubric. See [`docs/interview-prep.md`](docs/interview-prep.md).
- Hybrid job search (Phase 6): natural-language search that parses filters and fuses BM25 with vector search, plus a resume-aware `/jobs/fit`. Keyword-only when the optional embedding model is not installed. After upgrading run `make reindex-jobs`. See [`docs/semantic-search.md`](docs/semantic-search.md).
- Generated profile (Phase 6): the Profile page and mobile tab are built from your resume analysis, recommended jobs, skill gaps with free resources, career paths, salary against market and a next-steps checklist (`GET /profile/overview`). See [`docs/job-seeker-flow.md`](docs/job-seeker-flow.md).
- Design system (visual redesign, slice 1): tokens, light/dark theme, charts and primitives. See [`docs/ui-design-system.md`](docs/ui-design-system.md).
- Skill network graph (Phase 4): you, your skills and the best-matching jobs as a graph on web and mobile, with missing skills ranked by the jobs they unlock. See [`docs/skill-graph.md`](docs/skill-graph.md).
- Recruiter people-search API foundation with a dedicated candidate index, include/exclude Boolean filters, facets, geo/range filtering, hybrid vector input, and `search_after` pagination.
- A repeatable local people-search POC using synthetic candidate records and recruiter-style verification queries.

## Architecture

```text
apps/web                 Next.js, TypeScript, Tailwind frontend
apps/mobile              Expo (React Native) app
services/api             FastAPI API, SQLAlchemy models, Pydantic schemas, Alembic
services/ingestion       Legacy parser scaffolding for future extraction
services/classifier      Rule-based classifier and future LLM/matching interfaces
packages/shared          Generated TypeScript API client and types (web and mobile)
supabase                 Local Supabase CLI config
infra/docker             Local Dockerfiles
docs                     Product, architecture, observability, POC, and scale notes
```

The API stores structured job, company, skill, resume, recommendation, and ingestion run records in PostgreSQL. Ingestion runs can fetch public ATS feeds, normalize jobs, apply the existing classifier, and best-effort index into Elasticsearch. Redis is the Celery broker: the `worker` service (`celery ... worker --beat`) evaluates job alerts every `JOB_ALERTS_INTERVAL_MINUTES`.

People search is a separate bounded search domain. The local API exposes `POST /people-search/query` and creates a versioned `candidate-profiles-v1` index behind the `candidate-profiles` alias. See:

- [`docs/people-search-platform.md`](docs/people-search-platform.md) for the proposed 200-million-profile architecture, benchmark programme, privacy controls, and phased delivery plan;
- [`docs/people-search-poc-start.md`](docs/people-search-poc-start.md) for the current local Phase 0 POC startup and validation guide.

## Local development

1. Copy environment defaults:

   ```bash
   cp .env.example .env
   ```

2. Start the local stack:

   ```bash
   make dev
   ```

3. Open the apps:

   - Web: <http://localhost:3000>
   - API health: <http://localhost:8000/health>
   - API docs: <http://localhost:8000/docs>

## One-command spin-up with demo logins
```bash
make up
```
`make up` builds and starts the stack, migrates the database, starts local Supabase when it is not already running, creates three **local-only demo logins**, seeds reference data and sample jobs, loads four synthetic recruiter-search candidates, starts one real job-feed ingestion run in the background and runs smoke checks. It is safe to run again, and it works after every volume and image has been removed.

| Role | Email | Password |
|---|---|---|
| Admin | `demo.admin@example.com` | `DemoPass123!` (`DEMO_USER_PASSWORD` in `.env`) |
| Job seeker | `demo.seeker@example.com` | same |
| Recruiter | `demo.recruiter@example.com` | same |

These credentials are for local demos only. The bootstrap refuses to run unless `APP_ENV=local` and the Supabase URL is a local host, and it never changes an existing account's password. The demo seeker gets a synthetic resume and agent preferences so the profile, fit and graph pages have data. The first real ingestion run takes several minutes; jobs appear while it runs (`docker compose exec api tail -f /tmp/ingestion-first-run.log`).

`make reset-demo` deletes the project's containers and volumes after you type the project name (`RESET_SUPABASE=yes` also removes Supabase data). `make bootstrap-demo` re-runs only the demo user step. Details: [`docs/local-demo.md`](docs/local-demo.md) and [`docs/auth-and-roles.md`](docs/auth-and-roles.md#demo-accounts).
## Choose a local demo workflow

### Job intelligence demo

Start the stack, seed sample jobs, and verify the existing job-search and dashboard workflow:

```bash
make demo
```

See [`docs/local-demo.md`](docs/local-demo.md) for resume analysis, job recommendations, dashboard checks, and observability options.

### Recruiter people-search POC

Start the stack, create the candidate index and alias, load four synthetic candidate profiles, and verify recruiter search and facets:

```bash
make people-search-poc
```

See [`docs/people-search-poc-start.md`](docs/people-search-poc-start.md) for exact filter, geo-radius, pagination, troubleshooting, and POC acceptance checks.

The local POC validates the Phase 0 API and mapping foundation only. It does not claim production readiness, 200-million-profile capacity, licensed profile ingestion, tenant isolation, or proven semantic relevance.

Useful commands:

```bash
make api               # Run FastAPI locally
make web               # Run Next.js locally
make mobile            # Start the Expo dev server
make supabase-up       # Start local Supabase (auth)
make ollama-pull       # Pull the local LLM
make gen-api           # Regenerate the shared API client
make up                # Full spin-up with demo admin, job seeker and recruiter logins
make reset-demo        # Delete containers and volumes (asks you to type the project name)
make bootstrap-demo    # Create or repair the local demo logins
make demo              # Start and verify the job-intelligence demo
make people-search-poc # Start and verify the recruiter people-search POC
make down              # Stop Docker Compose
make test              # Run backend tests
make licenses          # Regenerate THIRD_PARTY_LICENSES.md (needs pnpm install first)
make licenses-check    # Fail if THIRD_PARTY_LICENSES.md is out of date
pnpm brand:sync         # Regenerate PNG and ICO brand files from brand/*.svg
```

## Phase 2 settings
New variables in `.env.example`: `ALLOW_RECRUITER_SELF_SIGNUP` (default `false`), `NEXT_PUBLIC_ALLOW_RECRUITER_SIGNUP` and `EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP` (must match it), `MATCH_USE_EMBEDDINGS` (default `false`) and `JOB_ALERTS_INTERVAL_MINUTES` (default `15`). Grant a role to a registered user with `make grant-role USER_ID=<uuid> ROLE=<job_seeker|recruiter|admin>`.
## Phase 3 settings
Phase 3 adds real UK and Europe job sources, public market insights and skill development. New variables in `.env.example` (all documented there): `INGESTION_USER_AGENT`, `INGESTION_REQUEST_DELAY_SECONDS`, `INGESTION_REGIONS` (default `uk,eu`), `JOB_STALE_AFTER_DAYS` (14), `INGESTION_SCHEDULE_ENABLED` and `INGESTION_INTERVAL_MINUTES` (360, minimum 15), `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `ADZUNA_COUNTRIES`, `ADZUNA_MAX_PAGES`, `ADZUNA_CATEGORY`, `MIN_SALARY_SAMPLE` (5), `PUBLIC_RATE_LIMIT_PER_MINUTE` (120) and `TRUST_PROXY_HEADERS` (false). Adzuna stays off until you add keys, and you must read its terms first (see `docs/job-source-strategy.md`). Load the company board registry with `make seed-boards` and the learning catalog with `make seed-resources`. The home page `/` is now a public market insights page. Jobs from mock providers show a "Mock data" badge and are never counted in insights.
## Phase 4 settings
Phase 4 adds no new environment variables. The new database tables come from migrations `0008_resume_tools` and `0009_app_documents_interview`; run `python -m alembic upgrade head` from `services/api` to apply them. Resume text is never logged or sent to a cloud model without redaction, and SkillRadar sends no email.
## Phase 5 settings
Phase 5 adds the SkillRadar Agent: a daily shortlist, application packs, an approval queue, push notifications and a Chrome extension that fills forms you then submit yourself. Nothing is applied for you. New variables in `.env.example`, none required: `AGENT_SHORTLIST_INTERVAL_MINUTES` (60), `AGENT_MAX_MANUAL_RUNS_PER_DAY` (3), `AGENT_NUDGE_INTERVAL_MINUTES` (60), `PUSH_ENABLED` (true), `EXPO_PUSH_URL`, `EXPO_ACCESS_TOKEN` and `EXPO_PUBLIC_EAS_PROJECT_ID`. Run `python -m alembic upgrade head` from `services/api` to apply migrations `0010` to `0012`. See [`docs/skillradar-agent.md`](docs/skillradar-agent.md) and [`docs/browser-extension.md`](docs/browser-extension.md).
## Phase 6 settings
Phase 6 reworks the Companies tab so it is built from the jobs in the database instead of a fixed list. Migration `0013_companies_reviews` adds company identity columns and the first-party review tables; it is applied automatically when the API starts (or run `make db-migrate`; set `DB_AUTO_MIGRATE=false` to turn the startup step off), then run `make backfill-companies` (dry-run) and `make backfill-companies ARGS=--apply` once to normalize existing rows and merge duplicates. New variables in `.env.example`, none required: `REVIEW_MIN_COUNT` (5), `REVIEW_MAX_PER_DAY` (5), `REVIEW_MAX_REPORTS_PER_DAY` (20) `REVIEW_REPORTER_MIN_AGE_DAYS` (7) and `COMPANIES_HOUSE_API_KEY` (empty disables the lookup). Deleting a review is a soft delete (migration `0015_review_tombstone`) so the one-per-year rule and the daily cap survive; only reports from accounts at least that many days old can move a review to `pending` for admin moderation. The extension's Disconnect now revokes its token on the server (`POST /extension/revoke`), and the profile always returns a salary state and falls back to target-role skills for "skills to build". The Companies page has a dark logo map (MapLibre on OpenFreeMap tiles, with an SVG fallback), a skill network and a table, all with company logo badges (cached from each company's own website, `make backfill-logos`, migration `0017_company_logos`; see `docs/company-profiles.md`), plus a profile page per company. Employee reviews are first-party and anonymous; nothing is scraped from Glassdoor, Indeed or LinkedIn.

## Documentation map
- [`docs/semantic-search.md`](docs/semantic-search.md): hybrid search design, ES licence finding, reindex runbook, privacy, evaluation.
- [`docs/job-seeker-flow.md`](docs/job-seeker-flow.md): match, applications, alerts, search and fit, and the generated profile.
- [`docs/company-profiles.md`](docs/company-profiles.md): company list and profile derivation, benefits, HR open data, anonymous reviews, moderation, backfill.
- [`docs/resume-tools.md`](docs/resume-tools.md): ATS check weights, spelling engine, rewrite flow, guardrail, downloads, privacy.
- [`docs/interview-prep.md`](docs/interview-prep.md): question sources, STAR mapping, practice rubric, AI fallback.
- [`docs/skill-graph.md`](docs/skill-graph.md): graph nodes, statuses, caps, filters, libraries.
- [`docs/career-graph.md`](docs/career-graph.md): role-family assessment from your resume, tiers, evidence, gaps, and the planned career graph and job page kit.

- [`docs/architecture.md`](docs/architecture.md): current system boundaries and data flows.
- [`docs/local-demo.md`](docs/local-demo.md): local job demo and high-level POC choices.
- [`docs/people-search-poc-start.md`](docs/people-search-poc-start.md): hands-on recruiter-search POC guide.
- [`docs/people-search-platform.md`](docs/people-search-platform.md): target production architecture and scale roadmap.
- [`docs/auth-and-roles.md`](docs/auth-and-roles.md): Supabase auth, roles, isolation, route protection, known gaps.
- [`docs/ai-providers.md`](docs/ai-providers.md): local models, fallback, redaction, degradation.
- [`docs/market-insights.md`](docs/market-insights.md): public insights definitions, salary rules, cache TTLs, rate limits, regions.
- [`docs/skill-development.md`](docs/skill-development.md): skill demand, learning catalog, study plan modes and AI fallback.
- [`docs/skillradar-agent.md`](docs/skillradar-agent.md): agent flow, ranking, packs, approval, submission routes and sources, nudges, push, privacy.
- [`docs/browser-extension.md`](docs/browser-extension.md): extension permissions, pairing, loading it unpacked.
- [`docs/job-seeker-flow.md`](docs/job-seeker-flow.md): match scoring, tracker, alerts, notifications.
- [`docs/recruiter-search.md`](docs/recruiter-search.md): recruiter search UI, filters, saved searches.
- [`docs/web-auth.md`](docs/web-auth.md): web sign-in behaviour.
- [`docs/testing.md`](docs/testing.md): backend, frontend, smoke, Elasticsearch, and people-search checks.
- [`docs/demo-checklist.md`](docs/demo-checklist.md): safe demo capture checklist.

## Version exceptions

Everything targets the latest stable release, with these recorded exceptions:

| Item | Used | Latest | Reason |
|---|---|---|---|
| ESLint | 9 | 10 | `eslint-config-next` peer range |
| React | 19.3.0 | 19.3.1 | Pinned by the Expo SDK 58 / React Native line |
| React Native | 0.88.2 | 0.89.1 | Expo SDK 58 pins it |
| Python (CI, image) | 3.15 | 3.15 | Not exercised locally; local tests ran on 3.12 |
| `sentence-transformers` | 6.3.0 | 6.3.0 | Optional extra, unverified on Python 3.15 |
| TypeScript (web) | 6.0.3 | 7.1.2 | `eslint-config-next` 16.5.3 / `typescript-eslint` peer `>=4.8.4 <6.1.0` |
| TypeScript (shared) | 5.9.3 | 7.1.2 | `openapi-typescript` 7.13.0 peer `typescript: ^5.x` |
| TypeScript (mobile) | 5.9.3 | 7.1.2 | Expo SDK 58 template pin; a 7.1.2 install was attempted but did not complete in the dev sandbox, so it is unverified |
| Supabase CLI | 3.8.0 (pinned in `Makefile`) | 3.8.0 | Matches the committed `supabase/config.jsonc` |

## Compliance note

SkillRadar job-source and candidate-source integrations must respect source terms of service, robots policies, contracts, consent requirements, and applicable law. The MVP does not directly scrape restricted job boards or profile platforms such as Indeed, Glassdoor, Dice, or LinkedIn. Those sources require API access, partnerships, user-provided exports, licensed data, or another explicit terms-compliant integration path. Phase 3 sources are public ATS endpoints (Greenhouse, Lever, Ashby, SmartRecruiters, Workable) and the Adzuna API under its own terms; LinkedIn and Indeed remain mock providers only, clearly labelled "Mock data". See `docs/job-feed-ingestion.md` and `docs/job-source-strategy.md`.

The people-search POC uses only synthetic candidate records. Do not replace them with real resumes or profile data unless the data is authorised for that environment and the required security and retention controls are present.

## Data privacy note

Resumes and candidate profiles are sensitive personal data. This local MVP stores resume-related data only for development. Production use must add encryption, retention controls, tenant and document authorization, audit logs, deletion workflows, provenance, consent or lawful-basis tracking, and strict controls preventing unnecessary PII from entering search fields, logs, or embeddings.

AI parsing is local-first: resumes go to a local Ollama model (`AI_LLM_PROVIDER=ollama`). The optional Gemini fallback (`AI_FALLBACK_PROVIDER=gemini`) runs only when local confidence is below `AI_CONFIDENCE_THRESHOLD` and receives text with emails, phones, URLs and address lines removed. Logs record only provider names and error classes. Embeddings (optional extra) use skills, titles and seniority only, never raw resume text. Auth tokens and resume text never appear in logs, and development and tests use synthetic resumes only. Each resume is visible only to its owner. Application tracker notes, job alerts, notifications and saved searches are user data, visible only to their owner (another user's id returns 404), and are never written to logs, which hold hashed ids, counts and error class names only. Recruiter search uses synthetic candidate data only. Known gaps (no tenant model, no audit log, no recruiter vetting; rate limiting exists only on the public insights routes) are listed in `docs/auth-and-roles.md`.

## Roadmap

- Add asynchronous ingestion queues, source-specific rate limits, and production-grade migrations.
- Expand terms-compliant sources through licensed APIs such as TheirStack/Coresignal and other paid feeds.
- Build skill market radar dashboards and rate trends.
- Deepen Elasticsearch job faceting and ranking.
- Build canonical candidate ingestion, taxonomy normalization, bulk indexing, and deletion propagation.
- Add autocomplete dictionaries for the recruiter search builder.
- Benchmark candidate search at 1M, 5M, 25M, 100M, and 200M document stages before selecting production capacity.
- Add resume document extraction and structured profile enrichment.
- Add analytics dashboards for skill demand, hiring velocity, and company trends.
- Add tenant isolation, recruiter vetting, and secure user data handling before production profile ingestion (basic authentication and the admin role are done).
## License
SkillRadar is proprietary software owned by KJC InfoTech Limited. It is **not open source**.
No license to use, copy, modify or distribute it is granted without prior written permission.
See [`LICENSE`](LICENSE). Third-party components keep their own licenses; see [`NOTICE`](NOTICE)
and [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).
