# API overview

The SkillRadar API is a FastAPI application (`services/api/app/main.py`, title "SkillRadar API"). It has no version prefix. Routers live in `services/api/app/api/`. When the stack runs, the live, complete description is the interactive documentation at http://localhost:8000/docs and the OpenAPI schema that `make gen-api` exports into `packages/shared`. This page is a map of the routers, not a replacement for that schema.

Request and response bodies are defined by the Pydantic models in `services/api/app/schemas`. They are not repeated here.

## Access levels

Every route sits in one of these classes. The class is taken from the router or route dependencies in the code.

| Label | Meaning | Enforced by |
| --- | --- | --- |
| Public | No sign-in required | no auth dependency |
| Public, rate limited | No sign-in, but limited per client IP per minute (`PUBLIC_RATE_LIMIT_PER_MINUTE`, default 120). The IP is hashed and never logged | `public_rate_limit` |
| Signed in | Any valid Supabase JWT with a registered user | `require_user` |
| Token only | A valid JWT, with no database user needed yet | `get_claims` |
| job_seeker, recruiter, admin | The user's `role` must match, otherwise 403 `insufficient_role` | `require_role(...)` |
| Extension token | A `skx_` token issued by pairing. Works on `/extension/*` only | `require_extension_token` |

A missing or invalid token gives 401. Roles are explained in [`auth-and-roles.md`](auth-and-roles.md). Browser calls are allowed from `http://localhost:3000` only (CORS in `main.py`).

## Routers

`main.py` mounts these routers. Order matters in one place: the companies router is mounted first so that `/companies/graph` and `/companies/recommended` win over `/companies/{company_id}`.

| Router module | Prefix | Area |
| --- | --- | --- |
| `companies.py` | none | Company list, graph, profile, logo |
| `company_reviews.py` | none | First-party company reviews and moderation |
| `job_feedback.py` | `/jobs` | Fit feedback |
| `job_search.py` | `/jobs` | Hybrid search and fit list |
| `job_freshness.py` | none | Freshness and ingestion health |
| `web_discovery.py` | none, and `/admin/discovered-boards` | Web discovery and board approval |
| `profile.py` | `/profile` | Profile overview |
| `routes.py` | none | Health, jobs, sources, ingestion runs, resume analysis |
| `people_search.py` | `/people-search` | Recruiter candidate search |
| `users.py` | none | Current user |
| `admin.py` | `/admin` | Role changes, matching feedback export |
| `company_boards.py` | `/admin/company-boards` | Board registry admin |
| `insights.py` | `/insights` | Public market insights |
| `learning.py` | none, and `/admin/learning-resources` | Learning resources, skill demand |
| `study_plans.py` | `/study-plans` | Study plans |
| `job_seeker.py` | none, `/applications`, `/job-alerts`, `/notifications` | Match, applications, alerts, notifications |
| `resume_tools.py` | `/resume` | ATS check, spell check, completeness |
| `resume_documents.py` | `/resume-documents` | Stored CVs and rewrite suggestions |
| `resumes.py` | `/resumes` | Resume upload and management |
| `application_documents.py` | none | Cover letters and recruiter emails |
| `interview.py` | `/interview-preps` | Interview preparation |
| `graph.py` | `/graph` | Skill network |
| `career.py` | `/career` | Career roles and graph |
| `agent.py` | `/agent` | SkillRadar Agent |
| `push.py` | none | Push devices and notification settings |
| `extension.py` | `/agent/extension` and `/extension` | Browser extension pairing and packs |

## Endpoints

"seeker" means the `job_seeker` role. Paths are relative to the API root.

### Health, users and telemetry

| Method and path | Access | Purpose |
| --- | --- | --- |
| `GET /health` | Public | Liveness check used by `make up` and the smoke tests |
| `GET /me` | Token only | Read the current user |
| `POST /me` | Token only | Register the user with a role (`recruiter` is refused unless `ALLOW_RECRUITER_SELF_SIGNUP=true`) |
| `POST /telemetry/events` | Signed in | Record a front-end event |
| `GET /observability/apm/status` | admin | APM status |
| `POST /observability/apm/test-transaction` | admin | Send a test APM transaction |

### Jobs

| Method and path | Access | Purpose |
| --- | --- | --- |
| `GET /jobs` | Public (`include_closed=true` needs admin) | List jobs with filters such as `keyword`, `company`, `city`, `skill`, `min_skillradar_score` |
| `GET /jobs/count` | Public | Total and open job counts |
| `GET /jobs/{job_id}` | Public | One job |
| `POST /jobs` | admin | Create a job |
| `POST /jobs/{job_id}/classify` | admin | Re-run skill classification for a job |
| `POST /seed` | admin | Seed sample jobs |
| `GET /jobs/search` | Public, rate limited | Hybrid search. Parameters include `q`, `country`, `work_mode`, `min_salary`, `require_salary`, `include_demo`. By default only live-source jobs are returned |
| `GET /jobs/fit` | seeker | Jobs ranked against the seeker's resume |
| `GET /jobs/freshness` | Public, rate limited | How fresh the job data is |
| `GET /jobs/fit-feedback` | seeker | List the seeker's good or not-a-fit verdicts |
| `PUT /jobs/{job_id}/fit-feedback` | seeker | Set a verdict |
| `DELETE /jobs/{job_id}/fit-feedback` | seeker | Remove a verdict |
| `GET /jobs/{job_id}/match` | seeker | Match explanation for one job |
| `GET /dashboard/stats` | Public | Counts for the dashboard |

### Web discovery and board approval

| Method and path | Access | Purpose |
| --- | --- | --- |
| `GET /jobs/web-discovery/settings` | seeker | Read the opt-in (off when no row exists) |
| `PUT /jobs/web-discovery/settings` | seeker | Switch web discovery on or off |
| `POST /jobs/web-discovery/search` | seeker, rate limited | Run a discovery search for the opted-in user, within the configured budgets |
| `GET /admin/discovered-boards` | admin | List discovered boards waiting for review |
| `POST /admin/discovered-boards/{board_id}/approve` | admin | Approve a board for ingestion |
| `POST /admin/discovered-boards/{board_id}/reject` | admin | Reject a board |

The provider behind the search is chosen by `WEB_SEARCH_PROVIDER`. See [`job-source-strategy.md`](job-source-strategy.md).

### Ingestion, sources and board registry (admin)

| Method and path | Purpose |
| --- | --- |
| `GET /sources`, `POST /sources`, `GET /sources/{source_id}` | Job source registry |
| `POST /sources/{source_id}/run` | Run one source |
| `POST /ingestion/runs` | Start an ingestion run |
| `GET /ingestion/runs`, `GET /ingestion/runs/{run_id}` | List runs, read one run |
| `POST /ingestion/runs/global-banks-poc` | Run the global banks proof of concept |
| `POST /ingestion/runs/mock-linkedin`, `POST /ingestion/runs/mock-indeed` | Run the mock sources (synthetic data, not scraping) |
| `GET /admin/ingestion/health` | Ingestion health, used by the admin page |
| `GET /admin/company-boards`, `POST /admin/company-boards` | List or add a board |
| `PATCH /admin/company-boards/{board_id}`, `DELETE /admin/company-boards/{board_id}` | Edit or remove a board |
| `POST /admin/company-boards/{board_id}/verify` | Check a board against its public API |

### Companies and reviews

| Method and path | Access | Purpose |
| --- | --- | --- |
| `GET /companies` | Public, rate limited | Company list |
| `GET /companies/graph` | Public, rate limited | Company graph |
| `GET /companies/recommended` | seeker | Recommended companies for the seeker |
| `GET /companies/{company_id}` | Public | Basic company record |
| `GET /companies/{company_id}/profile` | Public, rate limited | Company profile |
| `GET /companies/{company_id}/logo` | Public, rate limited | Cached logo PNG |
| `GET /companies/{company_id}/reviews` | Public, rate limited | Reviews and aggregates (hidden until `REVIEW_MIN_COUNT` is met) |
| `POST /companies/{company_id}/reviews` | seeker or admin | Write a review |
| `GET /companies/{company_id}/reviews/mine` | seeker or admin | The caller's own reviews |
| `DELETE /companies/{company_id}/reviews/mine` | seeker or admin | Delete the caller's reviews |
| `POST /company-reviews/{review_id}/report` | Signed in | Report a review |
| `GET /admin/company-reviews` | admin | Moderation queue |
| `POST /admin/company-reviews/{review_id}/hide`, `.../unhide` | admin | Hide or restore a review |

### Resumes and resume tools (seeker unless stated)

| Method and path | Purpose |
| --- | --- |
| `GET /resumes`, `POST /resumes` | List resumes, upload one |
| `GET /resumes/{resume_id}`, `PATCH /resumes/{resume_id}`, `DELETE /resumes/{resume_id}` | Read, relabel or set primary, delete |
| `PUT /resumes/{resume_id}/file` | Replace the file |
| `POST /resumes/{resume_id}/reparse` | Parse again |
| `GET /resumes/{resume_id}/scores` | Resume scores |
| `POST /resume/analyse` (Signed in) | Analyse an uploaded resume |
| `POST /recommendations/jobs` (Signed in) | Job recommendations for a resume |
| `POST /resume/ats-check`, `POST /resume/spellcheck`, `GET /resume/completeness` | ATS check, spell check, completeness |
| `POST /resume-documents/from-profile` | Create a stored CV from a resume profile |
| `GET /resume-documents`, `GET`, `PATCH`, `DELETE /resume-documents/{document_id}` | List, read, edit, delete stored CVs |
| `POST /resume-documents/{document_id}/suggestions`, `GET` (same path) | Create or list rewrite suggestions |
| `POST /resume-documents/suggestions/{suggestion_id}/accept`, `.../reject` | Decide a suggestion |
| `POST /resume-documents/{document_id}/tailor` | Tailor a CV to a job |
| `GET /resume-documents/{document_id}/download` | Download a CV |

Behaviour of these tools is in [`resume-tools.md`](resume-tools.md).

### Applications, alerts, notifications and push (seeker)

| Method and path | Purpose |
| --- | --- |
| `POST /applications`, `GET /applications` | Track a job, list tracked jobs (status `saved` is a saved job) |
| `GET`, `PATCH`, `DELETE /applications/{application_id}` | Read, update, remove |
| `POST /applications/{application_id}/documents/{kind}/generate` | Generate a cover letter or recruiter email |
| `GET /applications/{application_id}/documents` | List them |
| `PATCH`, `DELETE /application-documents/{document_id}` | Edit or delete |
| `GET /application-documents/{document_id}/download` | Download |
| `POST /job-alerts`, `GET /job-alerts` | Create or list alerts |
| `POST /job-alerts/run` | Run alerts now |
| `PATCH`, `DELETE /job-alerts/{alert_id}` | Update or delete an alert |
| `GET /notifications`, `GET /notifications/unread-count` | List, count unread |
| `POST /notifications/read-all`, `POST /notifications/{notification_id}/read` | Mark read |
| `POST /push/devices`, `GET /push/devices`, `DELETE /push/devices/{device_id}` | Manage Expo push devices |
| `GET /notification-settings`, `PUT /notification-settings` | Read or set quiet hours and switches |

### Interview, skills, learning and careers (seeker unless stated)

| Method and path | Purpose |
| --- | --- |
| `POST /interview-preps`, `GET /interview-preps` | Create or list preparations |
| `GET`, `DELETE /interview-preps/{prep_id}` | Read or delete |
| `PATCH /interview-preps/{prep_id}/checklist` | Update the checklist |
| `POST /interview-preps/{prep_id}/practice`, `GET .../attempts` | Practise an answer, list attempts |
| `POST /study-plans`, `GET /study-plans` | Create or list study plans |
| `GET`, `DELETE /study-plans/{plan_id}` | Read or delete |
| `GET /learning-resources` (Signed in) | Learning resources |
| `GET /skills/demand` | Skill demand |
| `GET /graph/skill-network` | Skill network |
| `GET /career/roles`, `PUT /career/roles/{role_id}/preference` | Career roles, pin or hide a role |
| `GET /career/graph`, `GET /career/jobs/{job_id}/brief` | Career graph, job brief |
| `GET /profile/overview` | Profile tab overview |
| `GET /admin/learning-resources`, `POST` (same path), `POST .../seed`, `PATCH`, `DELETE .../{resource_id}` (admin) | Manage the learning catalogue |

### SkillRadar Agent and browser extension

| Method and path | Access | Purpose |
| --- | --- | --- |
| `GET`, `PUT`, `PATCH /agent/preferences` | seeker | Agent settings |
| `POST /agent/shortlist/run` | seeker | Run the shortlist now |
| `GET /agent/queue`, `GET /agent/dashboard`, `GET /agent/activity`, `GET /agent/stats/outcomes` | seeker | Queue, dashboard, audit trail, outcome statistics |
| `GET /agent/items/{item_id}` | seeker | One shortlist item with its pack |
| `PATCH /agent/items/{item_id}/pack` | seeker | Edit the apply pack |
| `POST /agent/items/{item_id}/regenerate`, `.../approve`, `.../dismiss`, `.../mark-applied` | seeker | Act on an item |
| `POST /agent/extension/pairing-codes` | seeker | Create a one-time pairing code |
| `GET /agent/extension/tokens`, `DELETE /agent/extension/tokens/{token_id}` | seeker | List or revoke extension tokens |
| `POST /extension/pair` | Public, with a per-IP limit on wrong codes | Exchange a pairing code for an extension token |
| `GET /extension/me`, `POST /extension/revoke` | Extension token | Check or revoke the presented token |
| `GET /extension/packs`, `GET /extension/packs/{item_id}`, `GET .../cv`, `POST .../applied` | Extension token | List approved packs, read one, download its CV, report "applied" |

The extension token cannot approve, dismiss or edit anything. See [`browser-extension.md`](browser-extension.md) and [`skillradar-agent.md`](skillradar-agent.md).

### Market insights

All `GET`, Public, rate limited, under `/insights`: `/overview`, `/trends/skills`, `/trends/roles`, `/hot-jobs`, `/salaries`, `/top-companies`, `/remote-jobs`, `/contract-jobs`.

### Recruiter people search (recruiter)

| Method and path | Purpose |
| --- | --- |
| `POST /people-search/query` | Search candidates |
| `GET /people-search/capabilities` | What the search supports |
| `GET`, `POST /people-search/saved` | List or create saved searches |
| `GET`, `PUT`, `DELETE /people-search/saved/{saved_id}` | Read, replace, delete one |

### Admin

| Method and path | Purpose |
| --- | --- |
| `POST /admin/users/{user_id}/role` | Set a user's role |
| `GET /admin/matching/feedback-export` | Export matching feedback |

## Where this is checked

The route list above was read from the decorators and router definitions in `services/api/app/api/*.py`. Access levels come from `APIRouter(dependencies=...)`, route `dependencies=...` and handler parameters. If you add a route, update this page and run `make gen-api`.
