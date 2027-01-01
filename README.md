# SkillRadar

SkillRadar is an AI-assisted career and talent intelligence platform for technology professionals and recruiting teams. A job seeker uploads a resume, SkillRadar extracts skills and experience, scans terms-compliant job sources, and ranks jobs by explainable fit. Recruiters get a structured people-search foundation. SkillRadar is not limited to one technology: the skill taxonomy covers Java, Go, Kubernetes, DevOps, SRE, MLOps, data engineering, cloud, security, observability, Elasticsearch, Kafka and more.

> Status: local development and friends-beta preparation. It is not deployed to production. Recruiter search runs on synthetic candidate data only.

## Features

- **Resume analysis and management:** skills, seniority, target roles, titles, experience and education. Rules first, optional local LLM (Ollama), optional cloud fallback with redaction. Several resumes per user, with scores cached by content hash. See [`docs/ai-providers.md`](docs/ai-providers.md) and [`docs/resume-tools.md`](docs/resume-tools.md).
- **Job ingestion:** public ATS boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable) from a 39-company registry plus admin-approved discovered boards. Scheduled runs, catch-up on worker start, deduplication, skill classification, and closing of jobs that disappear. See [`docs/job-feed-ingestion.md`](docs/job-feed-ingestion.md) and [`docs/job-source-strategy.md`](docs/job-source-strategy.md).
- **Web discovery (opt-in per user):** finds more company boards. The default provider `own` reads only our own database. See [Job data flow](#job-data-flow-sources-discovery-and-ingestion).
- **Hybrid job search and fit:** natural-language search that fuses BM25 and vector kNN from Elasticsearch, plus a resume-aware `/jobs/fit` with explanations. See [`docs/semantic-search.md`](docs/semantic-search.md).
- **Job seeker flow:** match scores with a missing-skill action plan, application tracker, job alerts (Celery beat), in-app notifications, generated profile, skill network graph and career graph. See [`docs/job-seeker-flow.md`](docs/job-seeker-flow.md), [`docs/skill-graph.md`](docs/skill-graph.md) and [`docs/career-graph.md`](docs/career-graph.md).
- **Resume tools and interview prep:** ATS readiness check, UK and US spelling, guarded rewrites, tailored CVs (DOCX and PDF), cover letters, interview questions and STAR prompts. Nothing invents facts. See [`docs/resume-tools.md`](docs/resume-tools.md) and [`docs/interview-prep.md`](docs/interview-prep.md).
- **Companies and market insights:** company pages built from ingested jobs, first-party anonymous reviews, public market insights and skill development plans. See [`docs/company-profiles.md`](docs/company-profiles.md), [`docs/market-insights.md`](docs/market-insights.md) and [`docs/skill-development.md`](docs/skill-development.md).
- **SkillRadar Agent and Chrome extension:** daily shortlist, application packs and an approval queue. The extension fills forms and you submit them yourself. Nothing is applied for you. See [`docs/skillradar-agent.md`](docs/skillradar-agent.md) and [`docs/browser-extension.md`](docs/browser-extension.md).
- **Recruiter people search (POC):** a separate candidate index with include/exclude filters, facets, geo filtering and `search_after` pagination, on synthetic data. See [`docs/recruiter-search.md`](docs/recruiter-search.md) and [`docs/people-search-poc-start.md`](docs/people-search-poc-start.md).
- **Auth and roles:** Supabase Auth with `job_seeker`, `recruiter` and `admin` roles. See [`docs/auth-and-roles.md`](docs/auth-and-roles.md).
- **Clients:** Next.js web app, Expo (React Native) mobile app, Chrome extension.

## Tech stack

Versions come from `package.json`, `requirements.txt`, `docker-compose.yml`, the Dockerfiles and the `Makefile`.

| Layer | Technology | Version |
|---|---|---|
| Web | Next.js, React, TypeScript, Tailwind CSS | `^16.5.3`, 19.3.0, `^6.0.3`, `^4.3.5` |
| Web UI libraries | TanStack Table, Recharts, MapLibre GL, Supabase JS | `^9.3.8`, `^3.11.3`, 6.23.1, 2.121.0 |
| Mobile | Expo, React Native, React | `~58.1.5`, 0.88.2, 19.3.0 |
| Shared client | `openapi-typescript` generated API client in `packages/shared` | `^7.13.0` |
| Workspace | pnpm workspaces, Node.js | 12.31.0, 24 or later (web image `node:26-alpine`) |
| API | Python (image `python:3.15-slim`), FastAPI, Uvicorn, Pydantic | 3.15, 0.168.5, 0.58.0, 2.14.4 |
| Data access | SQLAlchemy, Alembic, psycopg | 2.1.10, 1.20.1, 3.3.11 |
| Background work | Celery with beat, Redis client | 5.7.0, 8.2.1 |
| Relational database | PostgreSQL (`postgres:19-alpine`). Relational data only, **no pgvector** | 19 |
| Cache and broker | Redis (`redis:8-alpine`) | 8 |
| Search and **only vector database** | Elasticsearch (`elasticsearch:9.6.0`, Python client 9.6.2). Index `jobs-v2`, alias `jobs`, dense vector field `embedding` | 9.6.0 |
| Embeddings | `BAAI/bge-small-en-v1.5` via `sentence-transformers` (optional extra, runs locally) | 6.3.0 |
| Auth | Supabase Auth (local Supabase CLI, JWT verified with PyJWT) | CLI 3.8.0 (`npx supabase@3.8.0`), PyJWT 2.15.1 |
| Local LLM (optional) | Ollama on the host, default model `qwen2.5:7b-instruct` | n/a |
| Cloud fallback (optional) | Gemini, off unless configured, redacted text only | default model `gemini-2.0-flash` |
| Documents | pypdf, python-docx, fpdf2, pyspellchecker, Pillow | 7.4.2, 1.2.0, 2.9.0, 0.9.1, 13.0.0 |
| Observability | Elastic APM agent (`elastic-apm`), sent to the separate `dataobs-poc` stack | 6.26.3 |
| Containers | Docker Compose: `api`, `worker`, `web`, `postgres`, `redis`, `elasticsearch`, optional `searxng` (dev profile) | n/a |

Everything runs free locally. SkillRadar has no funding, so free options come first.

## Architecture

### High-level logical view

Who uses SkillRadar, which domain areas the API hosts, and where data lives.

```mermaid
flowchart LR
    subgraph Users
        JS[Job seeker]
        RC[Recruiter]
        AD[Admin]
    end
    subgraph Clients
        WEB[Next.js web app]
        MOB[Expo mobile app]
        EXT[Chrome extension]
    end
    subgraph API[FastAPI API]
        AUTH[Auth and roles]
        RES[Resume analysis and tools]
        JOBS[Job search, fit and matching]
        SEEK[Tracker, alerts and agent]
        COMP[Companies, insights and reviews]
        PPL[People search POC]
        ADM[Admin: sources, boards, ingestion health]
    end
    subgraph Background[Celery worker with beat]
        ING[Scheduled ingestion and reconcile]
        ALERT[Job alerts, shortlist, nudges, push]
    end
    subgraph Stores
        PG[(PostgreSQL: relational data)]
        ES[(Elasticsearch: text and vector search)]
        RD[(Redis: broker, cache, budgets)]
    end
    subgraph AI[AI layer]
        RULES[Rules and classifier]
        EMB[Local bge-small embeddings]
        OLL[Ollama, optional]
        GEM[Gemini fallback, optional]
    end
    SUP[Supabase Auth]
    SRC[Public ATS boards]
    JS --> WEB
    JS --> MOB
    JS --> EXT
    RC --> WEB
    AD --> WEB
    WEB --> API
    MOB --> API
    EXT --> API
    WEB -. sign-in .-> SUP
    MOB -. sign-in .-> SUP
    AUTH -. verifies JWT .-> SUP
    API --> PG
    API --> ES
    API --> RD
    RES --> RULES
    RES --> OLL
    RES -. redacted, low confidence only .-> GEM
    JOBS --> EMB
    Background --> PG
    Background --> ES
    Background --> RD
    ING --> SRC
```

### High-level technical and deployment view

Local Docker Compose stack. Supabase and Ollama run on the host and are reached through `host.docker.internal`.

```mermaid
flowchart TB
    Browser[Browser or Expo app] -->|3000| WEB
    Browser -->|8000| API
    subgraph Compose[Docker Compose project]
        WEB[web: Next.js, port 3000]
        API[api: FastAPI, port 8000]
        WRK[worker: Celery worker and beat]
        PG[(postgres 19, host port 5432 by default)]
        RD[(redis 8, port 6379)]
        ES[(elasticsearch 9.6, port 9201)]
        SX[searxng: dev profile only, 127.0.0.1:8888]
        HF[(volume hf_models)]
        PGV[(volume postgres_data)]
        ESV[(volume elasticsearch_data)]
    end
    subgraph Host[Developer machine]
        SUP[Supabase CLI stack, port 54321]
        OLL[Ollama, port 11434]
    end
    APM[External dataobs-poc network: Elastic APM]
    WEB -->|API_INTERNAL_URL| API
    API --> PG
    API --> RD
    API --> ES
    WRK --> PG
    WRK --> RD
    WRK --> ES
    API -->|host.docker.internal| SUP
    API -->|host.docker.internal| OLL
    WEB -->|host.docker.internal| SUP
    API --- APM
    WEB --- APM
    API --- HF
    WRK --- HF
    PG --- PGV
    ES --- ESV
    API -. only with searxng-dev profile .-> SX
```

### Job data flow: sources, discovery and ingestion

This is the compact version. The full set (search sequence, board and job state diagrams, ingestion run sequence) belongs in [`docs/architecture.md`](docs/architecture.md).

```mermaid
flowchart TB
    subgraph Discovery[Board discovery, run by hand: python -m app.scripts.discover_boards]
        SEED[Seeds: registry, companies table, optional Wikidata, career pages with robots.txt, optional Common Crawl, optional name guesses]
        PROBE[One public API probe per candidate]
        CAND[company_boards row: origin discovered, review pending, disabled]
        APPR{Admin approves?}
    end
    REG[Registry: 39 verified company boards]
    subgraph UserSearch[Optional web discovery for one user: opt-in, default off]
        OWN[Provider own: reads validated boards from our database]
        BRAVE[Provider brave, optional: transient display only, never stored]
        DEV[Provider searxng, dev only, refused in production]
    end
    subgraph Ingest[Ingestion: Celery worker, scheduled plus catch-up on start]
        FETCH[Fetch board via ATS provider]
        PARSE[Parse and normalise]
        DEDUPE[Deduplicate]
        CLASS[Classify skills and role family]
        COMPANY[Companies and logos]
        REC[Reconcile: missed runs, close after grace period, mass-close guard]
    end
    PG[(PostgreSQL)]
    ES[(Elasticsearch jobs-v2 with embeddings, alias jobs)]
    UI[Job search, fit, alerts and admin ingestion health]
    SEED --> PROBE --> CAND --> APPR
    APPR -- yes, enabled --> FETCH
    APPR -- no --> REJ[Rejected, never ingested]
    REG --> FETCH
    FETCH --> PARSE --> DEDUPE --> CLASS --> COMPANY --> PG
    PG --> ES
    DEDUPE --> REC
    REC --> PG
    REC -. closed jobs removed .-> ES
    ES --> UI
    PG --> UI
    CAND -. read by .-> OWN
    OWN --> UI
    BRAVE --> UI
    DEV --> UI
```

What becomes a record and what does not:

- Jobs from approved boards are stored in PostgreSQL and indexed in Elasticsearch through the normal pipeline.
- Discovered boards are stored only after our own probe validates them, and stay disabled until an admin approves them.
- Brave results are never stored, because Brave's terms forbid it (`web_search_provider_allows_storage` defaults to `false`). They are shown to the user for that request only.
- A web discovery search never fetches a result page. With the `own` provider it sends nothing to a third party.
- Not scraped: LinkedIn, Indeed and Glassdoor. Adzuna is disabled until keys are added and its terms are read.

Provider selection uses `WEB_DISCOVERY_PROVIDER` (alias `WEB_SEARCH_PROVIDER`), default `own`. Details, and the researched free job feeds that are not built, are in [`docs/job-source-strategy.md`](docs/job-source-strategy.md).

## Repository layout

```text
apps/web                 Next.js, TypeScript, Tailwind web app
apps/mobile              Expo (React Native) app
apps/extension           Chrome extension (form filling, the user submits)
services/api             FastAPI API, SQLAlchemy models, Alembic migrations, Celery tasks
services/ingestion       Legacy parser scaffolding (the running API uses services/api/app/services/ingestion)
services/classifier      Legacy classifier scaffolding (the running API uses services/api/app/services/classifier.py)
packages/shared          Generated TypeScript API client and types (web and mobile)
supabase                 Local Supabase CLI config
infra/docker             Dockerfiles (api, web) and dev-only SearXNG settings
scripts                  Spin-up, reset, smoke tests, licence generation, doc link check
docs                     Product, architecture and feature documentation
```

## Quick start

1. Copy the environment defaults: `cp .env.example .env`
2. Start everything with demo logins: `make up`
3. Open the apps:
   - Web: <http://localhost:3000>
   - API health: <http://localhost:8000/health>
   - API docs: <http://localhost:8000/docs>

`make up` builds and starts the stack, migrates the database, starts local Supabase when it is not already running, creates three **local-only demo logins**, seeds reference data and sample jobs, loads four synthetic recruiter-search candidates, starts one real job-feed ingestion run in the background and runs smoke checks. It is safe to run again.

| Role | Email |
|---|---|
| Admin | `demo.admin@example.com` |
| Job seeker | `demo.seeker@example.com` |
| Recruiter | `demo.recruiter@example.com` |

The password is `DEMO_USER_PASSWORD` (default in `.env.example`). These logins are for local demos only: the bootstrap refuses to run unless `APP_ENV=local` and the Supabase URL is a local host, and it never changes an existing account's password. The first real ingestion run takes several minutes, and jobs appear while it runs. Details: [`docs/local-demo.md`](docs/local-demo.md) and [`docs/auth-and-roles.md`](docs/auth-and-roles.md#demo-accounts).

Useful commands (run `make help` for the full list):

```bash
make dev               # Start the Compose stack
make down              # Stop Docker Compose
make reset-demo        # Delete containers and volumes (asks you to type the project name)
make bootstrap-demo    # Create or repair the local demo logins
make demo              # Start and verify the job-intelligence demo
make people-search-poc # Start and verify the recruiter people-search POC
make seed-boards       # Load the company board registry
make reindex-jobs      # Rebuild jobs-v2 with embeddings and swap the jobs alias
make db-migrate        # Apply Alembic migrations
make supabase-up       # Start local Supabase (auth)
make ollama-pull       # Pull the local LLM
make gen-api           # Regenerate the shared API client
make test              # Run backend tests
make licenses-check    # Fail if THIRD_PARTY_LICENSES.md is out of date
```

## Documentation

- System and running it: [`docs/architecture.md`](docs/architecture.md), [`docs/local-demo.md`](docs/local-demo.md), [`docs/testing.md`](docs/testing.md).
- Search and matching: [`docs/semantic-search.md`](docs/semantic-search.md), [`docs/matching-quality.md`](docs/matching-quality.md).
- Job sources: [`docs/job-feed-ingestion.md`](docs/job-feed-ingestion.md), [`docs/job-source-strategy.md`](docs/job-source-strategy.md).
- Job seeker features: [`docs/job-seeker-flow.md`](docs/job-seeker-flow.md), [`docs/resume-tools.md`](docs/resume-tools.md), [`docs/interview-prep.md`](docs/interview-prep.md), [`docs/skill-graph.md`](docs/skill-graph.md), [`docs/career-graph.md`](docs/career-graph.md), [`docs/skill-development.md`](docs/skill-development.md), [`docs/skillradar-agent.md`](docs/skillradar-agent.md), [`docs/browser-extension.md`](docs/browser-extension.md).
- Companies and insights: [`docs/company-profiles.md`](docs/company-profiles.md), [`docs/market-insights.md`](docs/market-insights.md).
- Recruiters: [`docs/recruiter-search.md`](docs/recruiter-search.md), [`docs/people-search-poc-start.md`](docs/people-search-poc-start.md), [`docs/people-search-platform.md`](docs/people-search-platform.md).
- Platform: [`docs/auth-and-roles.md`](docs/auth-and-roles.md), [`docs/web-auth.md`](docs/web-auth.md), [`docs/ai-providers.md`](docs/ai-providers.md), [`docs/ui-design-system.md`](docs/ui-design-system.md).
- Product and plans: [`docs/product-vision.md`](docs/product-vision.md), [`docs/phase-7-plan.md`](docs/phase-7-plan.md), [`docs/phase-7-1-owner-steps.md`](docs/phase-7-1-owner-steps.md), [`docs/demo-checklist.md`](docs/demo-checklist.md).
- Observability: [`docs/elastic-observability-pack.md`](docs/elastic-observability-pack.md), [`docs/observability-full-coverage.md`](docs/observability-full-coverage.md).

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

## License
SkillRadar is proprietary software owned by KJC InfoTech Limited. It is **not open source**.
No license to use, copy, modify or distribute it is granted without prior written permission.
See [`LICENSE`](LICENSE). Third-party components keep their own licenses; see [`NOTICE`](NOTICE)
and [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).
