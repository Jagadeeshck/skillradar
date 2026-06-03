# Architecture Overview

SkillRadar is an initial monorepo with separate frontend, API, ingestion, and classifier workspaces.

## Components

- **Web app**: Next.js, TypeScript, Tailwind CSS, shadcn/ui-style component structure, TanStack Table-ready jobs layout, and Recharts-ready dashboard sections.
- **API service**: FastAPI app exposing health, jobs, companies, resume analysis, recommendations, and ingestion run endpoints.
- **Database**: PostgreSQL with SQLAlchemy models and Alembic migration scaffolding.
- **Queue/cache**: Redis-ready configuration for Celery workers.
- **Search**: Elasticsearch job index mapping and best-effort indexing for created or updated jobs.
- **Ingestion**: In-process FastAPI service package for terms-compliant Greenhouse and Lever public ATS feeds, plus optional respectful RemoteOK public API ingestion. Legacy parser scaffolding remains in `services/ingestion` for future extraction if ingestion later becomes its own service.
- **Classifier**: Rule-based skill and role-family classifier plus placeholders for LLM classification and job matching.

## Data flow

1. A user or operator starts `POST /ingestion/runs` with a supported source and source config.
2. The source connector fetches a public ATS/API JSON feed with timeouts and maps postings into normalized jobs.
3. The ingestion service deduplicates by `(source, external_job_id)` or content hash, upserts companies/jobs, and updates first/last seen timestamps.
4. The existing classifier extracts skill signals, evidence snippets, role family, and SkillRadar score, then persists `Skill` and `JobSkill` rows.
5. Elasticsearch indexing runs best-effort for created or updated jobs; failures do not fail ingestion.
6. The web dashboard shows ingestion runs, jobs, filters, company intelligence, resume upload, and recommendations.
