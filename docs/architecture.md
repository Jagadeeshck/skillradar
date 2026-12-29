# Architecture Overview

SkillRadar is an initial monorepo with separate frontend, API, ingestion, and classifier workspaces. It defines two bounded search domains: job intelligence and recruiter people intelligence.

## Components

- **Web app**: Next.js, TypeScript, Tailwind CSS, shadcn/ui-style component structure, TanStack Table-ready jobs layout, and Recharts-ready dashboard sections.
- **API service**: FastAPI app exposing health, jobs, companies, resume analysis, recommendations, ingestion runs, and recruiter people-search contracts.
- **Database**: PostgreSQL with SQLAlchemy models and Alembic migration scaffolding.
- **Queue/cache**: Redis-ready configuration for Celery workers.
- **Job search**: Elasticsearch `jobs-v2` (BM25 fields plus a 384-dim vector) behind the `jobs` read alias, best-effort indexing for created or updated jobs, and `GET /jobs/search` and `GET /jobs/fit` that fuse BM25 and kNN with client-side RRF. `jobs-v1` is the legacy index. See [`semantic-search.md`](semantic-search.md).
- **People search**: Separate Elasticsearch `candidate-profiles-v1` projection behind the `candidate-profiles` alias, recruiter Boolean query builder, facets, geo/range filters, hybrid vector input, and `search_after` pagination.
- **Ingestion**: In-process FastAPI service package for terms-compliant Greenhouse and Lever public ATS feeds, plus optional respectful RemoteOK public API ingestion. Legacy parser scaffolding remains in `services/ingestion` for future extraction if ingestion later becomes its own service.
- **Market insights**: public, rate-limited `GET /insights/*` routes aggregate real jobs in PostgreSQL, cached in Redis by data version (see [`market-insights.md`](market-insights.md)). The web home page and the mobile Market tab read them.
- **Skill development**: learning resource catalog, skill demand from resume matches, and study plans with a rules planner and an optional AI arranger (see [`skill-development.md`](skill-development.md)).
- **Resume tools** (Phase 4): `/resume/ats-check`, `/resume/spellcheck`, `/resume/completeness`, `/resume-documents/*` (CV versions, suggestions, tailoring, DOCX and PDF downloads) and `/applications/{id}/documents/*` plus `/application-documents/*` (cover letters and recruiter emails). Tables `resume_documents`, `rewrite_suggestions` (migration 0008) and `application_documents` (0009). Generated text passes the no-invention guardrail. See [`resume-tools.md`](resume-tools.md).
- **Interview preparation** (Phase 4): `/interview-preps/*`, tables `interview_preps` and `interview_attempts` (migration 0009), question bank `app/data/interview_bank.json`. See [`interview-prep.md`](interview-prep.md).
- **Skill network graph** (Phase 4): `GET /graph/skill-network`, computed per request from the latest resume and candidate jobs, nothing stored. See [`skill-graph.md`](skill-graph.md).
- **SkillRadar Agent** (Phase 5): `/agent/*` (preferences, daily shortlist, approval queue, apply packs, dashboard, outcome statistics), `/push/devices` and `/notification-settings` (Expo push), and `/extension/*` (limited-token routes for the Chrome extension in `apps/extension`). Tables `agent_*`, `push_*`, `notification_settings`, `extension_*` (migrations 0010 to 0012). Celery beat runs the shortlist, nudges, push delivery and receipt checks. There is no ATS API submission: the user applies on the employer's page. See [`skillradar-agent.md`](skillradar-agent.md) and [`browser-extension.md`](browser-extension.md).
- **Scheduled ingestion**: a Celery beat entry runs the company board registry (Greenhouse, Lever, Ashby, SmartRecruiters, Workable) and Adzuna when configured, then bumps the insights data version.
- **Classifier**: Rule-based skill and role-family classifier plus placeholders for LLM classification and job matching.

## Job intelligence data flow

1. A user or operator starts `POST /ingestion/runs` with a supported source and source config.
2. The source connector fetches a public ATS/API JSON feed with timeouts and maps postings into normalized jobs.
3. The ingestion service normalizes salary, employment type, work mode and region, deduplicates by `(source, external_job_id)`, content hash and a cross-source `dedup_key`, upserts companies/jobs, and updates first/last seen timestamps.
4. The existing classifier extracts skill signals, evidence snippets, role family, and SkillRadar score, then persists `Skill` and `JobSkill` rows.
5. Elasticsearch indexing runs best-effort for created or updated jobs; failures do not fail ingestion.
6. The web dashboard shows ingestion runs, jobs, filters, company intelligence, resume upload, and recommendations.

## People intelligence target flow

1. A licensed, consented, or customer-provided profile lands in versioned object storage.
2. A canonical profile service records source, tenant, consent/retention state, and a monotonic profile version.
3. Normalization resolves company, title, skill, location, industry, education, and certification entities.
4. Asynchronous enrichment creates summaries, classifications, confidence/provenance fields, and versioned embeddings.
5. Idempotent bulk workers create a denormalized candidate search projection and propagate updates and deletions.
6. `POST /people-search/query` applies server-side authorization, hard recruiter filters, lexical/vector retrieval, facets, and deterministic pagination.
7. Search and relevance telemetry feed benchmark and judgement-set workflows without logging raw resumes or unnecessary PII.

## Current local Phase 0 flow

The repository currently implements the search-serving foundation rather than the complete target ingestion flow:

1. FastAPI startup creates `candidate-profiles-v1` and the `candidate-profiles` alias on a best-effort basis.
2. `GET /people-search/capabilities` exposes the supported search contract and current production-status boundary.
3. `POST /people-search/query` validates recruiter filters and constructs Elasticsearch lexical, geo, range, facet, and optional vector requests.
4. Hybrid searches use a separate filtered facet request so approximate kNN retrieval does not distort facet counts.
5. `scripts/start-people-search-poc.sh` loads synthetic candidate projections directly into the local physical index and verifies search through the API alias.

Run the local flow with:

```bash
make people-search-poc
```

See [`people-search-poc-start.md`](people-search-poc-start.md) for the executable POC guide and [`people-search-platform.md`](people-search-platform.md) for the target 200-million-profile architecture.

Production ingestion, authorization, deletion propagation, labelled relevance evaluation, embedding generation, high availability, and capacity validation remain explicit roadmap work.
