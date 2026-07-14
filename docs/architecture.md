# Architecture Overview

SkillRadar is an initial monorepo with separate frontend, API, ingestion, and classifier workspaces. It now defines two bounded search domains: job intelligence and recruiter people intelligence.

## Components

- **Web app**: Next.js, TypeScript, Tailwind CSS, shadcn/ui-style component structure, TanStack Table-ready jobs layout, and Recharts-ready dashboard sections.
- **API service**: FastAPI app exposing health, jobs, companies, resume analysis, recommendations, ingestion runs, and recruiter people-search contracts.
- **Database**: PostgreSQL with SQLAlchemy models and Alembic migration scaffolding.
- **Queue/cache**: Redis-ready configuration for Celery workers.
- **Job search**: Elasticsearch `jobs-v1` mapping and best-effort indexing for created or updated jobs.
- **People search**: Separate Elasticsearch `candidate-profiles-v1` projection behind the `candidate-profiles` alias, recruiter Boolean query builder, facets, geo/range filters, hybrid vector input, and `search_after` pagination.
- **Ingestion**: In-process FastAPI service package for terms-compliant Greenhouse and Lever public ATS feeds, plus optional respectful RemoteOK public API ingestion. Legacy parser scaffolding remains in `services/ingestion` for future extraction if ingestion later becomes its own service.
- **Classifier**: Rule-based skill and role-family classifier plus placeholders for LLM classification and job matching.

## Job intelligence data flow

1. A user or operator starts `POST /ingestion/runs` with a supported source and source config.
2. The source connector fetches a public ATS/API JSON feed with timeouts and maps postings into normalized jobs.
3. The ingestion service deduplicates by `(source, external_job_id)` or content hash, upserts companies/jobs, and updates first/last seen timestamps.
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

The current repository implements only the Phase 0 contracts and local candidate-index foundation. Production ingestion, authorization, deletion propagation, labelled relevance evaluation, and 200-million-document capacity validation remain explicit roadmap work. See `docs/people-search-platform.md`.
