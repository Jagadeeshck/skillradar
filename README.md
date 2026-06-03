# SkillRadar

SkillRadar is an AI-powered career intelligence platform for technology professionals. It helps users upload a resume, extract skills and experience, scan terms-compliant job sources, classify jobs by skill relevance, and discover high-fit roles across modern engineering stacks.

The MVP is intentionally broad: it is not limited to Elasticsearch. SkillRadar is designed to support Java, Go, Kubernetes, DevOps, SRE, MLOps, data engineering, cloud, security, observability, Elasticsearch, OpenSearch, Kafka, Snowflake, Databricks, and future domains.

## Why SkillRadar exists

Job search is noisy. Search portals often optimize for keywords rather than actual fit, and candidates spend time reading roles that do not match their skills, seniority, or goals. SkillRadar creates a structured career intelligence layer that can explain why a role is relevant, what skills are missing, and what actions improve fit.

## MVP features

- Resume analysis placeholder for extracting skills, seniority, and target roles.
- Public ATS job-feed ingestion for Greenhouse and Lever, optional respectful RemoteOK public API ingestion, run status tracking, classification, and best-effort Elasticsearch indexing.
- Rule-based classifier for skill signals and role families.
- FastAPI backend with jobs, companies, resume analysis, recommendations, SQLAlchemy models, Pydantic schemas, and Alembic migrations.
- Next.js dashboard with shadcn/ui-style components, Tailwind CSS, a jobs table layout ready for TanStack Table, and dashboard cards ready for Recharts visualizations.
- PostgreSQL, Redis, and Elasticsearch local development services through Docker Compose.

## Architecture

```text
apps/web                 Next.js, TypeScript, Tailwind frontend
services/api             FastAPI API, SQLAlchemy models, Pydantic schemas, Alembic
services/ingestion       Legacy parser scaffolding for future extraction
services/classifier      Rule-based classifier and future LLM/matching interfaces
packages/shared          Shared contracts and constants placeholder
infra/docker             Local Dockerfiles
docs                     Product and architecture notes
```

The API stores structured job, company, skill, resume, recommendation, and ingestion run records in PostgreSQL. Ingestion runs can fetch public ATS feeds, normalize jobs, apply the existing classifier, and best-effort index into Elasticsearch. Redis is available for future Celery queues.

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

   - Web: http://localhost:3000
   - API health: http://localhost:8000/health
   - API docs: http://localhost:8000/docs

Useful commands:

```bash
make api      # Run FastAPI locally
make web      # Run Next.js locally
make down     # Stop Docker Compose
make test     # Run backend tests
```

## Compliance note

SkillRadar job-source integrations must respect source terms of service, robots policies, and applicable law. The MVP does not directly scrape restricted job boards such as Indeed, Glassdoor, Dice, or LinkedIn. Those sources require API access, partnerships, user-provided exports, or another explicit terms-compliant integration path. See `docs/job-feed-ingestion.md` for supported public ATS/API feeds and example calls.

## Data privacy note

Resumes are sensitive personal data. This local MVP stores resume-related data only for development. Production use should add encryption, retention controls, access controls, audit logs, deletion workflows, and clear user consent before storing or processing resumes.

## Roadmap

- Add asynchronous ingestion queues, source-specific rate limits, and production-grade migrations.
- Expand terms-compliant sources through licensed APIs such as TheirStack/Coresignal and other paid feeds.
- Build skill market radar dashboards, rate trends, and application tracking.
- Deepen Elasticsearch faceted search and ranking.
- Add resume document extraction and structured profile enrichment.
- Add explainable recommendation scoring and missing-skill action plans.
- Add analytics dashboards for skill demand, hiring velocity, and company trends.
- Add authentication and secure user data handling after the MVP foundation is stable.
