# SkillRadar

SkillRadar is an AI-powered career and talent intelligence platform for technology professionals and recruiting teams. It helps users upload a resume, extract skills and experience, scan terms-compliant job sources, classify jobs by skill relevance, discover high-fit roles, and build toward recruiter-grade candidate search.

The MVP is intentionally broad: it is not limited to Elasticsearch. SkillRadar is designed to support Java, Go, Kubernetes, DevOps, SRE, MLOps, data engineering, cloud, security, observability, Elasticsearch, OpenSearch, Kafka, Snowflake, Databricks, and future domains.

## Why SkillRadar exists

Job search is noisy. Search portals often optimize for keywords rather than actual fit, and candidates spend time reading roles that do not match their skills, seniority, or goals. Recruiters also need a structured, explainable way to find people using skills, companies, titles, location, experience, education, and semantic similarity. SkillRadar creates a shared career-intelligence layer for both problems.

## MVP features

- Resume analysis placeholder for extracting skills, seniority, and target roles.
- Public ATS job-feed ingestion for Greenhouse and Lever, optional respectful RemoteOK public API ingestion, run status tracking, classification, and best-effort Elasticsearch indexing.
- Rule-based classifier for skill signals and role families.
- FastAPI backend with jobs, companies, resume analysis, recommendations, SQLAlchemy models, Pydantic schemas, and Alembic migrations.
- Next.js dashboard with shadcn/ui-style components, Tailwind CSS, a jobs table layout ready for TanStack Table, and dashboard cards ready for Recharts visualizations.
- PostgreSQL, Redis, and Elasticsearch local development services through Docker Compose.
- Recruiter people-search API foundation with a dedicated candidate index, include/exclude Boolean filters, facets, geo/range filtering, hybrid vector input, and `search_after` pagination.

## Architecture

```text
apps/web                 Next.js, TypeScript, Tailwind frontend
services/api             FastAPI API, SQLAlchemy models, Pydantic schemas, Alembic
services/ingestion       Legacy parser scaffolding for future extraction
services/classifier      Rule-based classifier and future LLM/matching interfaces
packages/shared          Shared contracts and constants placeholder
infra/docker             Local Dockerfiles
docs                     Product, architecture, observability, and scale notes
```

The API stores structured job, company, skill, resume, recommendation, and ingestion run records in PostgreSQL. Ingestion runs can fetch public ATS feeds, normalize jobs, apply the existing classifier, and best-effort index into Elasticsearch. Redis is available for future Celery queues.

People search is a separate bounded search domain. The local API exposes `POST /people-search/query` and creates a versioned `candidate-profiles-v1` index behind the `candidate-profiles` alias. See [`docs/people-search-platform.md`](docs/people-search-platform.md) for the proposed 200-million-profile architecture, benchmark programme, privacy controls, and phased delivery plan.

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

SkillRadar job-source and candidate-source integrations must respect source terms of service, robots policies, contracts, consent requirements, and applicable law. The MVP does not directly scrape restricted job boards or profile platforms such as Indeed, Glassdoor, Dice, or LinkedIn. Those sources require API access, partnerships, user-provided exports, licensed data, or another explicit terms-compliant integration path. See `docs/job-feed-ingestion.md` for supported public job feeds.

## Data privacy note

Resumes and candidate profiles are sensitive personal data. This local MVP stores resume-related data only for development. Production use must add encryption, retention controls, tenant and document authorization, audit logs, deletion workflows, provenance, consent or lawful-basis tracking, and strict controls preventing unnecessary PII from entering search fields, logs, or embeddings.

## Roadmap

- Add asynchronous ingestion queues, source-specific rate limits, and production-grade migrations.
- Expand terms-compliant sources through licensed APIs such as TheirStack/Coresignal and other paid feeds.
- Build skill market radar dashboards, rate trends, and application tracking.
- Deepen Elasticsearch job faceting and ranking.
- Build canonical candidate ingestion, taxonomy normalization, bulk indexing, and deletion propagation.
- Add recruiter search-builder UI, candidate facets, autocomplete dictionaries, and saved searches.
- Benchmark candidate search at 1M, 5M, 25M, 100M, and 200M document stages before selecting production capacity.
- Add resume document extraction and structured profile enrichment.
- Add explainable recommendation scoring and missing-skill action plans.
- Add analytics dashboards for skill demand, hiring velocity, and company trends.
- Add authentication, tenant isolation, and secure user data handling before production profile ingestion.
