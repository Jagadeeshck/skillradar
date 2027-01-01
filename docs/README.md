# SkillRadar documentation

SkillRadar is proprietary software owned by KJC InfoTech Limited. It runs free on your own machine with Docker Compose, and a cheap VPS is a later step. This folder describes what is built. Anything not built is labelled **planned**. For the overview and the main diagrams, start with the root [`README.md`](../README.md).

Elasticsearch is the only vector database. PostgreSQL holds relational data only and has no pgvector.

## Start here

| I want to | Read |
|---|---|
| Understand the product and the job data flow | [`../README.md`](../README.md), then [`architecture.md`](architecture.md) |
| Run it on my machine | [`build-guide.md`](build-guide.md) |
| Use it as a job seeker, recruiter or admin | [`guide-job-seeker.md`](guide-job-seeker.md), [`guide-recruiter.md`](guide-recruiter.md), [`guide-admin.md`](guide-admin.md) |
| Stop, check and recover the stack | [`operations.md`](operations.md) |
| Know what happens to resumes and personal data | [`security-and-privacy.md`](security-and-privacy.md) |
| See what comes next | [`roadmap.md`](roadmap.md) |
| Look up a term | [`glossary.md`](glossary.md) |
| Change the code or the docs | [`contributing-and-conventions.md`](contributing-and-conventions.md) and [`testing.md`](testing.md) |

## Overview and design

| Page | What it covers |
|---|---|
| [`architecture.md`](architecture.md) | Logical and deployment views, backend layers, ER diagrams, ingestion, search, web discovery, and the planned on-demand discovery. All Mermaid diagrams live here. |
| [`data-model.md`](data-model.md) | PostgreSQL tables and the Elasticsearch indexes, with migrations `0001` to `0022`. |
| [`api-overview.md`](api-overview.md) | Routers, endpoints and who may call them. |
| [`auth-and-roles.md`](auth-and-roles.md), [`web-auth.md`](web-auth.md) | Supabase sign-in, token checks, roles, demo logins. |
| [`product-vision.md`](product-vision.md) | Principles and first users. |
| [`ui-design-system.md`](ui-design-system.md) | Design tokens and UI decisions. |

## Jobs, sources and search

| Page | What it covers |
|---|---|
| [`job-source-strategy.md`](job-source-strategy.md) | Allowed sources, web discovery providers, the researched free feeds (not built) and recent changes. |
| [`job-feed-ingestion.md`](job-feed-ingestion.md) | How ingestion fetches and stores jobs. |
| [`semantic-search.md`](semantic-search.md) | Hybrid BM25 and kNN search on Elasticsearch. |
| [`matching-quality.md`](matching-quality.md) | How fit is measured and what it gets wrong. |
| [`market-insights.md`](market-insights.md), [`company-profiles.md`](company-profiles.md) | Public market view, company pages and reviews. |

## Job seeker features

| Page | What it covers |
|---|---|
| [`job-seeker-flow.md`](job-seeker-flow.md) | Match explanations, tracker, alerts, notifications. |
| [`resume-tools.md`](resume-tools.md) | Resume library, scores, ATS check, rewrites, CV and letters. |
| [`ai-providers.md`](ai-providers.md) | Local-first parsing, optional Ollama and cloud fallback. |
| [`interview-prep.md`](interview-prep.md), [`skill-development.md`](skill-development.md) | Interview practice and study plans. |
| [`skill-graph.md`](skill-graph.md), [`career-graph.md`](career-graph.md) | Skill network and career role assessment. |
| [`skillradar-agent.md`](skillradar-agent.md), [`browser-extension.md`](browser-extension.md) | Daily shortlist, approval queue and the Chrome extension. |

## Recruiter features (synthetic data only)

| Page | What it covers |
|---|---|
| [`recruiter-search.md`](recruiter-search.md) | Candidate search in the web and mobile apps. |
| [`people-search-platform.md`](people-search-platform.md), [`people-search-poc-start.md`](people-search-poc-start.md) | Platform design and the proof of concept start guide. |

## Running, testing and observability

| Page | What it covers |
|---|---|
| [`build-guide.md`](build-guide.md), [`operations.md`](operations.md) | Build and run, then daily operation. |
| [`testing.md`](testing.md) | Test commands, the Phase 7.1 verification report, and known gaps. |
| [`local-demo.md`](local-demo.md), [`demo-checklist.md`](demo-checklist.md) | Local demos. |
| [`elastic-observability-pack.md`](elastic-observability-pack.md), [`observability-full-coverage.md`](observability-full-coverage.md) | Optional Elastic APM and logging set-up. |

## Planning

| Page | What it covers |
|---|---|
| [`roadmap.md`](roadmap.md) | Phases, planned work and the researched free feeds. |
| [`phase-7-plan.md`](phase-7-plan.md), [`phase-7-1-owner-steps.md`](phase-7-1-owner-steps.md) | The draft Phase 7 plan and the steps the owner runs. |

## Diagram images
Every diagram is written as Mermaid in [`architecture.md`](architecture.md) and renders on GitHub. All 44 Mermaid blocks in the root README and `docs/` were checked with mermaid-cli (`@mermaid-js/mermaid-cli`, installed in a scratch directory outside the repository) and all render without errors. SVG exports of the main job diagrams are in `docs/diagrams/`:

| Image | Diagram |
|---|---|
| [`job-data-flow.svg`](diagrams/job-data-flow.svg) | Sources to search (architecture section 5.1) |
| [`ingestion-run.svg`](diagrams/ingestion-run.svg) | Ingestion run with reconcile (section 5.2) |
| [`job-state.svg`](diagrams/job-state.svg) | Job state (section 5.4) |
| [`web-discovery-search.svg`](diagrams/web-discovery-search.svg) | Search with web discovery on (section 14.3) |
| [`board-state.svg`](diagrams/board-state.svg) | Board state (section 14.5) |
| [`planned-on-demand-discovery-NOT-IMPLEMENTED.svg`](diagrams/planned-on-demand-discovery-NOT-IMPLEMENTED.svg) | Planned, not implemented (section 15) |

![Job data flow](diagrams/job-data-flow.svg)

## Checking the documentation

Run `bash scripts/check-doc-links.sh` from the repository root. It checks relative links, images and anchors, and CI runs it on pull requests and on pushes to `main`.
