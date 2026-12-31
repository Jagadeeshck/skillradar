# Career graph and resume assessment

Status: slice 1 (role-family assessment on the profile page: `GET /career/roles`, pin and hide, Career roles section on `/profile`) is built. Slices 2 (evolving graph) and 3 (job page application kit) are described here as design and will be marked as built when they land.

## 1. What we are building

A job seeker signs in and sees their own profile first. From the resume we infer which **role families** they can plausibly do, show the resume evidence behind each one, and say what is missing. The seeker picks a role family, and a graph grows from it: profile -> role family -> location -> companies with open roles and a fit score -> jobs -> a job page that gathers job details, company info, interview prep, resume tailoring and a cover letter draft. The graph is a navigation view over ranked lists. A list/table toggle is always available.

This differs from keyword boards because the starting point is the person's work (titles, skills, achievements in the resume), and adjacent roles (an Elasticsearch engineer can be a search, observability, SIEM, big-data or AI-search engineer) are shown with evidence, not guessed from a keyword.

## 2. Findings that shaped the design (read from the code)

- `Job.role_family` has 7 coarse values (live DB, read-only SELECT on open jobs: Platform Engineering 1772, AI/ML 766, Software 584, Data 411, Search 166, Backend 119, Frontend 25; 49 skills rows, 206 companies rows). There is no observability, SIEM or security family. `ROLE_RULES` in `app/services/classifier.py` cannot express them.
- `SKILL_CATALOG` (`classifier.py`) has only 32 skills. Kibana, Logstash, Splunk, SIEM, OpenTelemetry, Prometheus and others are not skills in our data. `job_skills` therefore cannot be the only skill signal.
- Extending `SKILL_CATALOG` or `ROLE_RULES` changes classification of stored jobs and needs a reclassify backfill against the real DB. The brief forbids running backfills, so **this work does not touch the classifier**. The role taxonomy carries its own terms and matches them in memory.
- `app/data/role_adjacency.json` has 6 groups used by `semantic_profile.adjacency` and `profile_overview._career_paths`. It stays as is (existing fit and profile depend on it). The new taxonomy is a separate file.
- Building blocks reused as they are: `semantic_profile.build_semantic_profile/fit_jobs/calibrate_fit`, `matching.explain_match/get_embedder`, `profile_overview` (`split_skills`, `_resources`, `_build_gaps` pattern, 60 s per-user cache with `invalidate`), `company_profiles.company_profile/recommended_companies/city_key/_job_conditions`, `insights.salary_stats`, `letters.letter_context/generate_letter` and `guardrail.check_generated`, `tailoring.tailor_for_job/base_document_for`, interview prep (`POST /interview-preps` with `job_id`), applications (`POST /applications`, status `saved` -> `applied`), job alerts (`role_family` criterion), AI providers (`AI_LLM_PROVIDER`, `AgentPreferences.use_ai`).
- Letters and tailoring in the existing API hang off a tracked application (`/applications/{id}/documents/{kind}/generate`). The job page therefore starts with "Track this job" (creates a `saved` application, which already exists as a concept) before drafting a letter.
- Web login sends seekers to `/dashboard` (`apps/web/components/auth/auth-form.tsx`, two `router.replace` calls and the default for `next`).

## 3. Decisions on the open points

### 3.1 Role families: curated, versioned taxonomy plus skill-overlap scoring (decided)

`services/api/app/data/career_roles.json`, with `"version": 1`. About 12 families, each:

```json
{ "id": "observability-engineer", "label": "Observability engineer", "summary": "...",
  "title_patterns": ["observability engineer", "monitoring engineer", "sre"],
  "core_terms": [{"name": "Elasticsearch", "aliases": ["elastic stack", "elk"]}, {"name": "OpenTelemetry"}, {"name": "APM"}],
  "supporting_terms": [{"name": "Kibana"}, {"name": "Prometheus"}, {"name": "Grafana"}],
  "adjacent_from": ["search-engineer", "platform-sre"],
  "job_title_patterns": ["observability", "monitoring engineer", "sre"],
  "job_legacy_families": ["Platform Engineering"] }
```

Starting set (owner to review labels and terms, see section 9): Search engineer, AI search and relevance engineer, Observability engineer, SIEM and security analytics engineer, Data and big-data engineer, Machine learning engineer, Backend engineer, Platform, SRE and DevOps engineer, Cloud engineer, Frontend engineer, Data analyst and analytics engineer, Solutions and support engineer. Terms avoid ambiguous words ("Go", "R", "Spark" alone) because they would false-match resume text.

Why curated and not derived from job data: the data is thin (about 4,000 real jobs, 39 companies in the owner's view) and the existing labels are the 7 coarse ones above. A derived clustering cannot be explained to a user and cannot be unit-tested against a known answer. A curated file can be reviewed by the owner, versioned, and tested. Job data still feeds the graph (open job counts, locations, companies, salary, skills asked for), not the definitions.

### 3.2 Scoring and tiers (explainable, never overclaiming)

Everything is rules. Inputs: resume titles (`ResumeProfile.titles`, cleaned by `semantic_profile.clean_title`), `extracted_skills`, and a word-boundary scan of `extracted_text` for the family's terms (same boundary rule as `profile_overview._mentions`). The text is scanned in memory and never stored or embedded.

```text
title_signal   1.0 if the most recent title matches a title_pattern, 0.6 if an older title does, else 0
core_coverage  weighted share of core_terms found (found once = 0.7, found 2+ times = 1.0)
supp_coverage  same for supporting_terms
score          round(100 * clamp(0.35*title_signal + 0.45*core_coverage + 0.20*supp_coverage + adjacency_bonus, 0, 1))   # 0..100 integer
adjacency_bonus  +0.05 only when an adjacent_from family is "strong"; it can never lift a family to "strong" on its own
```

Tiers (constants `STRONG_MIN=60`, `STRETCH_MIN=35`, `MIN_EVIDENCE=2`, calibrated against synthetic resumes in tests and then by the owner on real resumes):

- **Strong match**: score >= 60, and at least 2 distinct evidence items, and (a title match or at least 3 core terms found).
- **Stretch role**: score >= 35 and at least 2 distinct evidence items.
- Anything lower is not claimed. It appears only in a collapsed "Not enough evidence yet" list with the missing core terms, so the user can see why.
- The final scores are clamped to 0..100 and are integers. A helper `fit_scale.to_percent(value_0_to_1)` (new `app/services/fit_scale.py`) is the only place that converts a 0..1 value to a displayed percent, and the web has one matching `formatPercent` in `packages/shared/src/fit.ts` (which clamps to 0..100). No page multiplies by 100 itself.

Each item returned carries the explanation, not just a number:

- `evidence.titles` (resume titles that matched), `evidence.skills` (core and supporting terms found, as the taxonomy names), `evidence.achievements` (at most 2 short sentences or bullets from the resume that contain a core term, cut to 160 characters, passed through `ai.redact.redact_text`; they are shown only to their owner).
- `why`: template sentences such as "Your latest title, Senior Elasticsearch Engineer, matches this role. You list Elasticsearch, Kibana and APM, which this role asks for."
- `gaps`: missing core terms, each with `jobs_asking` (open live jobs of the family whose `job_skills` contain it; `null` when the term is not in our skill catalog, never a made-up number) and up to 3 free learning resources via `profile_overview._resources`.
- `confidence_note`: a fixed sentence per tier ("Strong match: your resume has direct evidence." / "Stretch role: partly evidenced, here is what is missing.").

Embeddings (bge-small via `matching.get_embedder()`, skill names and titles only, as today) may only reorder items that have the same tier and the same score. They never change tier or score. The response reports `mode: "rules"` or `"rules+embeddings"`. With no model installed the mode is `rules` and nothing errors.

LLM: used only to rephrase the `why` sentence, only when `AgentPreferences.use_ai` is true and a provider is configured, redacted input (family label and matched term names, no resume text), output validated and passed through `guardrail.check_generated`; any failure keeps the template sentence. Off by default. Cloud fallback is not used for this feature at all.

### 3.3 Adjacent roles from the Elasticsearch example

Expected for a synthetic Elasticsearch-engineer resume (tests assert this): Search engineer = strong; Observability engineer, SIEM and security analytics engineer, Data and big-data engineer, AI search and relevance engineer = strong or stretch depending on the terms the resume actually contains (Kibana, APM, OpenTelemetry, detection rules, Kafka, Spark, vector search, embeddings), each with its own evidence; Frontend engineer = not claimed. A resume that says only "Elasticsearch" with no title yields no strong match.

### 3.4 User corrections

New table `career_role_preferences` (`id`, `user_id` FK users.id indexed, `role_id` String(60), `state` String(10) `pinned|hidden`, `created_at`, `updated_at`; unique `(user_id, role_id)`), Alembic `0018_career_role_preferences`. `PUT /career/roles/{role_id}/preference` with `{"state": "pinned"|"hidden"|"none"}` (`none` deletes the row). Hidden families are removed from the list and from graph suggestions, and shown in a "Hidden" disclosure with an Undo. Pinned families always show. A pinned family below the evidence threshold shows the tier "Your pick" with its honest score and gaps; pinning never raises a score. The preferences are part of the per-user cache key and clear that cache on write.

### 3.5 Graph layout and how it evolves

Server: `GET /career/graph?role=<id>&location=<key>&company_id=<id>` is stateless and returns the focused view for that selection plus the ranked rows for the same level (for the table toggle). Stages:

| Selection | Nodes returned |
|---|---|
| none | profile node + up to 6 role families (strong first, then stretch, then pinned) |
| role | profile -> that role, plus up to 6 locations (preferred countries first, then by open jobs; "Remote" is its own node; location = city via `company_profiles.city_key`, falling back to the country) |
| role + location | ... plus up to 8 companies with open roles of that family in that location, with a fit score and open job count |
| role + location + company | ... plus up to 10 jobs with a fit score |

At most about 35 nodes. Earlier levels collapse to the chosen node (breadcrumb: Profile / Observability engineer / London / Acme), unchosen siblings are listed in the table, not drawn. Clicking a breadcrumb crumb or the role selector re-centres: later selections are dropped and the graph rebuilds from that point. Clicking a job leaf opens `/jobs/{id}`.

Client: `packages/shared/src/career-graph.ts` has a deterministic `columnLayout` (left to right: profile, role, location, company, job; nodes spaced evenly in their column, best score nearest the middle) plus selection helpers and tests. Rendering: new `apps/web/components/career/career-graph-canvas.tsx` on the existing `cytoscape` dependency with the same dark panel palette as `GRAPH_PANEL` (indigo #6366F1 to cyan #06B6D4 accents), labelled controls, `aria-label`, legend, and the same contrast test approach as `graph-view.test.ts`. The existing `/skill-graph` and its code are not modified. A "Graph / List" toggle shares the same data.

### 3.6 Company fit and honest thin data

Company fit for a (role, location) pair = mean of the three best job fits (integers 0..100) among that company's open live jobs in the family and location, where a job fit is `to_percent(context score)` from `context_ranker.ResumeScorer` (the same scorer as `/jobs/fit`, recommended companies, the job brief and the agent shortlist; see [`matching-quality.md`](matching-quality.md)). Matched and missing skills on a job leaf are must-have evidence from the resume's work history.
Thin data rules:

- Fewer than 3 open jobs for a company in that selection: tag "Few open roles". Zero jobs: no node. Nothing pads the list with fake companies.
- A role family with 0 open live jobs shows "No open roles for this at the moment" and a one-click "Alert me" that calls the existing `POST /job-alerts` with `role_family`/keyword criteria.
- Locations with fewer than 3 jobs are merged into "Other locations" instead of drawing many one-job nodes.
- The page shows the open-job count it is based on ("based on 41 open roles").

### 3.7 No resume: guided empty state

`GET /career/roles` never 404s. Without a resume it returns `needs_resume: true`, three steps (upload a resume, check the ATS score, set preferences, with hrefs `/resume`, `/resume`, `/agent`) and the full taxonomy with open-job counts so the user can "Explore a role" (this is a pin and sets no inferred claim). The graph works from pinned families with `fit: null` on companies and jobs and the text "Add a resume to see your fit". Sort order for these is open jobs, then name.

### 3.8 Job page (slice 3)

Extend the existing `apps/web/app/jobs/[id]/page.tsx` for signed-in seekers rather than adding a second page. New "For you" panel and an "Application kit" with four steps, each user-triggered:

1. **Fit**: fit percent, why this fits, missing skills (from `GET /career/jobs/{id}/brief`).
2. **Company**: name, open roles, benefits and review summary (thin data stated), link to `/companies/{id}` (company profile reused).
3. **Interview prep**: link to the existing prep for this job or "Create prep" (`POST /interview-preps`), plus the top 3 skills to revise.
4. **Resume and cover letter**: "Track this job" (`POST /applications`, status `saved`), "Tailor my CV" (`POST /resume-documents/{id}/tailor`, which only reorders skills), "Draft cover letter" (`POST /applications/{id}/documents/cover_letter/generate`). The draft is shown with its guardrail flags, is editable, and only the user's Download or Copy makes it usable. The user is never auto-applied: "Open employer page" opens the job's apply link, the extension autofills, the user clicks Submit, then "I applied" calls `PATCH /applications/{id}` with `applied`.

Cover letter content (`letters.py`): extend `_strengths` to add one sentence naming the most recent employer and title and one verbatim bullet from that role (prefer a bullet containing a skill the job asks for), cut at 200 characters. All text comes from the resume content; `generate_letter` already runs the guardrail and falls back to the template. The letter uses `{{NAME}}` as today.

### 3.9 Landing

Slice 1: seekers land on `/profile` after login (instead of `/dashboard`); a `next` parameter is still honoured. Slice 2: `/career` (profile header + role selector + graph) becomes the seeker landing and the first nav item; `/profile` keeps the detailed overview and its Career roles section. Recruiters and admins are unchanged.

### 3.10 API summary

| Endpoint | Role | Purpose |
|---|---|---|
| `GET /career/roles` | job_seeker | Role-family assessment (items, hidden, not-enough-evidence, needs_resume, taxonomy_version, mode) |
| `PUT /career/roles/{role_id}/preference` | job_seeker | pin, hide or clear a role family |
| `GET /career/graph?role=&location=&company_id=` | job_seeker | Focused graph view plus ranked rows |
| `GET /career/jobs/{job_id}/brief` | job_seeker | Fit, why, gaps, role families, company summary, ids of existing application, prep, tailored CV and letter |

Unknown `role`/`location`/`company_id` return 422 (Query validation) or 404 for a missing company/job. All responses contain only the caller's own data. Route code lives in `app/api/career.py` with schemas in `app/schemas/career.py`, registered in `app/main.py` the same way as `graph.py`.

### 3.11 Privacy and logging

Resume text is read in memory only. No resume text, evidence snippets, titles or names go to logs, APM attributes, embeddings or cache keys; logs carry `stable_hash(user.id)`, counts and tiers (same pattern as `profile_overview`). Evidence snippets pass `redact_text` and are returned only to the owner. The per-user cache (60 s, max 256 entries, cleared on resume analysis, agent preferences and role-preference writes) follows `profile_overview` and holds the same kind of data it already holds. No cloud call is added by this feature. Tests use synthetic resumes only.

### 3.12 Reuse for recruiters (not built)

`app/services/career_roles.py` exposes a pure `assess(facts: ResumeFacts, taxonomy, job_index) -> list[RoleAssessment]` that takes plain dataclasses, not ORM rows or a user, so a later "candidates who could do this role" feature can call it. No recruiter endpoint or UI now.

### 3.13 Mobile

Not touched. Shared types are regenerated so `pnpm -r typecheck` covers mobile. A read-only roles list on mobile is a proposed later extra.

## 4. Slices (each independently mergeable-quality, tests included, owner can review slice 1 first)

1. **Role-family assessment on the profile page** (taxonomy, scoring, evidence, gaps, salary, hide/pin, no-resume state, landing on /profile).
2. **Evolving graph** (`/career`, graph endpoint, column layout, table toggle, role selector re-centring, empty states, alert CTA).
3. **Job page application kit** (brief endpoint, job page panel, letter with real past experience, links to prep and resume tools).

## 5. Proposed modest extras (reasons)

| Extra | In scope | Reason |
|---|---|---|
| Gap analysis per role family with free learning links | yes (slice 1) | Answers "what must I add to do this role"; reuses `_resources` and the study plan link |
| Salary band per family from our own jobs | yes (slice 1) | Helps choose a family; uses the same sample threshold as `/profile/overview` and says "insufficient data" otherwise |
| Why this fits on every match | yes | Explainability, owner requirement |
| Hide/pin role families, persisted | yes | Lets users correct the inference ("no SIEM roles") |
| Role selector that re-centres the graph | yes (slice 2) | Owner brief |
| "Alert me" for a family with no open roles | yes (slice 2) | Uses existing alerts; replaces padding with something useful |
| Guided empty state with explorable families | yes | No-resume users are not stranded |
| LLM phrasing of the why sentence (local Ollama only, off by default) | droppable, end of slice 1 | Local-first AI, no behaviour depends on it |
| Mobile read-only roles list | no, later | Keeps this change small |
| Recruiter "who could do this role" | no, later | Service is shaped for it (3.12) |
| Extend `SKILL_CATALOG` with observability/SIEM skills | no, needs backfill | Would improve job-side matching; needs a reclassify run by the orchestrator |

## 6. Testing strategy

- Backend: pytest on a scratch Postgres (see Environment). New files `tests/test_career_roles.py`, `tests/test_career_graph.py`, `tests/test_career_job_brief.py`, helper `tests/career_helpers.py` (synthetic resumes and jobs), additions to `tests/test_letters.py`, `tests/test_route_protection.py`, `tests/test_isolation.py`, `tests/test_db_migrate.py` (already checks that models and migrations agree).
- Synthetic Elasticsearch-engineer resume: expects Search engineer strong, Observability, SIEM, big-data and AI-search present as strong or stretch with non-empty evidence, Frontend absent. Every evidence title and skill must occur in the resume text; no evidence for terms that are not in the resume.
- Counter cases: frontend-only resume gets no SIEM or observability claim; "Elasticsearch" alone gives no strong match; pinned family with no evidence shows "Your pick" and a low score; hidden family disappears.
- Fallbacks: no resume (guided state, never 404), no embedder (`mode == "rules"`), embedder with `HashingFakeEmbeddings` changes order only within equal tier and score, LLM provider unset or failing keeps template text, Elasticsearch unavailable (the feature uses only the database).
- Bounds: property-style test that all scores and fits are integers within 0..100, including a job with every skill matched.
- Letters: generated letters for the synthetic resume pass `check_generated`; every employer, title and number in the text occurs in the resume; with an LLM stub that invents an employer, the template is used.
- Privacy: `caplog` shows no resume text, snippet or title; response of user B never contains user A's evidence; 401, 403 (recruiter, admin) and cross-user cases for each new route.
- Frontend: vitest in `packages/shared` (`career-graph.test.ts`: layout determinism, no node overlap, colour contrast, breadcrumb re-centre; `fit.test.ts`: clamp and format; `client.test.ts` cases) and in `apps/web` (components tests where a runner exists, as `logo-badge.test.tsx`); typecheck, eslint, `next build`.
- Manual (not in repo): owner and friends run their real resumes on their own machine and report whether the tiers feel right; thresholds in `career_roles.py` are constants to retune. No real resume is stored in the repo.

## 7. Environment and constraints

- Never stop, restart or recreate `skillradar-*-1` or `supabase_*` containers or any volume. No Alembic run, reindex or backfill against the real DB or Elasticsearch. Read-only SELECT only.
- Backend tests: start a uniquely named scratch Postgres, e.g. `docker run -d --rm --name skr-career-pg-$RANDOM -e POSTGRES_USER=skillradar -e POSTGRES_PASSWORD=skillradar -e POSTGRES_DB=skillradar_test -p 55433:5432 postgres:16` (use the image tag in `docker-compose.yml`), then `cd services/api && TEST_DATABASE_URL=postgresql+psycopg://skillradar:skillradar@localhost:55433/skillradar_test DATABASE_URL=$TEST_DATABASE_URL ELASTIC_APM_ENABLED=false <venv>/bin/python -m pytest`. `/tmp/skr-p71-venv` does not exist now; create `/tmp/skr-career-venv` from `services/api/requirements.txt` (plus `requirements-ai.txt` only if embedding tests need it). Remove the scratch container at the end. Supabase-dependent code is tested with doubles; only one Supabase stack may run.
- Frontend: pnpm cannot write under ~/Desktop. Mirror to `/tmp/skr-career-web` (`rsync -a --exclude node_modules --exclude .next --exclude .git <worktree>/ /tmp/skr-career-web/`), `pnpm install --frozen-lockfile`, run `pnpm --filter @skillradar/shared test`, `pnpm --filter skillradar-web test`, `pnpm -r typecheck`, `make lint` equivalent `pnpm --filter skillradar-web lint`, `pnpm --filter skillradar-web build`, `pnpm --filter @skillradar/mobile test`. Copy edited source files back to the worktree; `git -C <worktree> checkout -- apps/web/next-env.d.ts` after any build.
- gen-api drift: after backend schema changes, `python services/api/scripts/export_openapi.py` then `pnpm --filter @skillradar/shared generate` in the mirror (copy `packages/shared/openapi.json` and `packages/shared/src/generated` back), then `git diff --exit-code packages/shared` must be clean after committing the regenerated files.
- Dependencies: no new backend or frontend dependency is planned (cytoscape already in use). If one is added anyway: latest stable, `make licenses`, UNLICENSED in package.json for workspace packages.
- Style: UK English, GBP/EUR, no scraping, no secrets in output, Elasticsearch 9.x unchanged.
- Fit/match percentages: always integers 0..100 through `fit_scale.to_percent` / `formatPercent`. Another change is fixing the existing Companies tab display (`9130% fit`); this work does not edit `company_profiles.recommended_companies` or `recommended-companies.tsx`. If that fix merges first, rebase and, if it introduced a shared helper, make `fit_scale`/`formatPercent` delegate to it.

## 8. Risks

- Thresholds are first guesses: tune on synthetic resumes, owner confirms on real ones.
- Job-to-family mapping uses job title patterns, `job_skills` and the legacy family only (no description scan) so a 4,000-job index builds in milliseconds; it is cached in process for 5 minutes. Title-only matching can miss jobs with unusual titles. Stated in the UI as "based on N open roles".
- Real-job location data is uneven (`country_code`, `city` may be null): such jobs fall into "Other locations".
- Migration 0018 is applied by the orchestrator after merge following a pg_dump backup. Code must not require the table to exist until then in tests (tests use `create_all`).

## 9. Owner decisions
1. **Landing**: job seekers land on `/profile` after sign-in (slice 1) and on `/career` from slice 2. Recruiters and admins keep `/dashboard`. A `next` parameter always wins.
2. **Taxonomy content**: `app/data/career_roles.json` is curated (12 families). The owner reviews labels and terms after slice 1.
3. **Tier thresholds**: `STRONG_MIN` 60, `STRETCH_MIN` 35, `MIN_EVIDENCE` 2 and `MIN_STRONG_CORE` 3 are constants in `app/services/career_roles.py`, tuned later on real resumes (manual step, nothing stored in the repo).
4. **Skill catalogue**: `SKILL_CATALOG` now includes Kibana, Logstash, Splunk, SIEM, OpenTelemetry, Prometheus, Grafana and Datadog (with interview-bank questions). Stored jobs only pick these up after a reclassify run (`make reclassify-jobs`), which the orchestrator runs after merge. Until then `jobs_asking` for those terms is 0 or low.
5. **Percentages**: integers 0..100 through `app/services/fit_scale.to_percent` (halves round up) and `fractionToPercent` / `clampPercent` in `packages/shared/src/percent.ts`.
6. **Migration `0018_career_role_preferences`** is applied by the orchestrator after a `pg_dump`. Tests use `create_all`.
7. **LLM phrasing**: optional, off by default. It runs only when the user turned on `AgentPreferences.use_ai` and an Ollama provider is configured. The model sees the family label and matched term names only. Output that fails `guardrail.check_generated`, is longer than 240 characters or errors keeps the template sentence. At most six roles per request are rephrased.
## 10. As built: the evolving graph (slice 2)
`/career` is the seeker landing page and the first item in the navigation. It shows a role selector, a breadcrumb (Profile / Role / Location / Company), a Graph or List toggle and a side panel with why a node fits and what is missing. `/profile` keeps the detailed overview. Recruiters and admins keep `/dashboard`. `/skill-graph` and the Companies tab are unchanged.
`GET /career/graph?role=&location=&company_id=` (job seekers only) is stateless and rebuilt from the selection on every call (`app/services/career_graph.py`). The response has `nodes` and `edges` for the focused view, `rows` (the ranked choices at the next level, at most 50), `roles` (the role selector options, never hidden roles), `breadcrumb`, `level` (`role`, `location`, `company` or `job`: what the rows are), `open_jobs_basis` and `empty`.
| Selection | Nodes drawn | Rows |
|---|---|---|
| none | profile and up to 6 role families (strong, stretch, then pinned) | role families, plus explorable families when there is no resume |
| role | profile, role and up to 6 locations | locations |
| role and location | the chain and up to 8 companies | companies |
| role, location and company | the chain and up to 10 jobs | jobs |
At most 27 nodes are drawn. Location keys are `remote` (work mode remote), `city:<city_key>`, `country:<CC>` when a job has no city, and `other`. A location with fewer than 3 open jobs merges into "Other locations", which is always last. A location with a job in one of your preferred countries (or work modes) is flagged and sorted first, then by open jobs. Company fit is the mean of the three best job fits, each `to_percent(context score)`, so every fit is an integer from 0 to 100 and is `null` without a resume (the web shows "No fit yet", never 0%). A company with fewer than 3 open jobs in the selection is flagged "Few open roles"; nothing pads the list. Job fits use the newest 300 jobs of the selection. Hidden roles are rejected (422) and left out of every list; pinned roles always show.
Errors: 422 for an unknown role, a hidden role, a location the role does not have, or a location or company id without its parent; 404 for a company with no open roles in the selection. A family with no open jobs returns `empty.code = no_open_roles` with an `alert` suggestion (`keyword` from the family's first job title pattern). The web "Alert me" button posts that to `POST /job-alerts`. With no resume and no pins `empty.code = no_roles` and the page links to `/resume`.
Layout (`packages/shared/src/career-graph.ts`): `columnLayout` puts profile, role, location, company and job in five columns, spaces the nodes of a column evenly and puts the best fit nearest the middle. It is deterministic for the same input in any order. `recentre` and `select` drop later selections. The canvas (`apps/web/components/career/career-graph-canvas.tsx`) uses the existing `cytoscape` dependency on the same dark panel as the skill graph. Job nodes link to `/jobs/{id}`.
Privacy: fits read the resume's work history in memory (dated roles, skills, titles); nothing is stored or logged. Logs carry the hashed user id, level and counts, not titles or text.

## 11. As built: the job page application kit (slice 3)
`GET /career/jobs/{job_id}/brief` (job seeker only, 404 for a missing job) feeds a "For you" panel and an Application kit on `/jobs/[id]` (`components/jobs/application-kit.tsx`). Anonymous visitors and other roles see nothing extra.

The brief returns:
- `fit`: whole percent 0..100, or null without a resume. It uses the same scorer as the graph (the context ranker, then `to_percent`), so the number on a graph job leaf equals the number on its page.
- `why` (matched skills), `missing` (skills the resume does not show) and `revise` (the first three missing skills, used as the interview revision list).
- `roles`: the role families the job belongs to, with your score and tier. Hidden roles are left out.
- `company`: name, link to `/companies/{id}`, open jobs, benefits found in its ads, and the review count. When reviews are thin the response says so in `note`.
- `artefacts`: ids of your own application, interview prep, base CV, tailored CV and cover letter. Every query filters by your user id.

The kit has five steps, each started by you: company, interview preparation (opens `/interview?job_id=`, which opens or creates the prep), track this job and tailor my CV (the tailor step only reorders skills), cover letter draft (the existing editor, with guardrail flags, Copy and Download), and apply. SkillRadar never applies for you. "Open employer page" opens the job's apply link, you submit there, and "I applied" then sets the application to `applied`.

Cover letters now name your most recent employer and title and quote one bullet from that role, cut at 200 characters. The bullet is chosen verbatim from your CV, preferring one that names a skill the job asks for. If the template with the bullet fails the guardrail, the bullet is dropped. The model prompt does not receive the employer or the bullet. The brief logs only a hashed user id, the job id, a flag and counts.
