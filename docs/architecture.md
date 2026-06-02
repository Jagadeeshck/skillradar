# Architecture Overview

SkillRadar is an initial monorepo with separate frontend, API, ingestion, and classifier workspaces.

## Components

- **Web app**: Next.js, TypeScript, Tailwind CSS, shadcn/ui-style component structure, TanStack Table-ready jobs layout, and Recharts-ready dashboard sections.
- **API service**: FastAPI app exposing health, jobs, companies, resume analysis, and recommendation endpoints.
- **Database**: PostgreSQL with SQLAlchemy models and Alembic migration scaffolding.
- **Queue/cache**: Redis-ready configuration for Celery workers.
- **Search**: Elasticsearch client placeholder and job index mapping design.
- **Ingestion**: Manual URL ingestion entry point plus parser interfaces for Greenhouse, Lever, Ashby, SmartRecruiters, Workday, and generic HTML.
- **Classifier**: Rule-based skill and role-family classifier plus placeholders for LLM classification and job matching.

## Data flow

1. A user or operator submits a terms-compliant job URL.
2. Ingestion chooses the correct parser interface and returns normalized job records.
3. The classifier extracts skill signals, evidence snippets, role family, and SkillRadar score.
4. The API persists companies, jobs, skills, and ingestion run metadata.
5. The web dashboard shows jobs, filters, company intelligence, resume upload, and future recommendations.
