# Job seeker flow
Phase 2 adds match explanations, an application tracker, job alerts and in-app notifications for the `job_seeker` role. All routes below require role `job_seeker` (403 `insufficient_role` otherwise, 401 without a token). Data is per user: another user's row returns 404, never 403.
## Match scoring
`GET /jobs/{id}/match` scores the caller's most recent resume against a job. The same formula drives `POST /recommendations/jobs`.
```text
score = 0.55 * skills + 0.20 * role + 0.15 * seniority + 0.10 * location     (clamped to 0..1)
```
- **skills**: weighted share of the job's skills the resume covers. Skill weight is 3 for a core skill, 2 for a required skill, 1 otherwise. Matching is a case-insensitive exact name match. A matched skill earns full credit, a related skill 0.5, a missing skill 0. A job with no skills scores 0.5 and is flagged `low_confidence`.
- **role**: job role family against the resume's target roles. 0.4 when either is unknown, 0.75 or higher on a match, 0.25 when it differs.
- **seniority** and **location** (remote policy): fixed lookup scores in `app/services/matching.py` (`WEIGHTS`, `_seniority_match_score`, `_location_match_score`).
The response lists each skill as `matched`, `related` or `missing`, the four components with their weights, and the action plan.
### Rules and embeddings modes
- `rules` (default): exact skill names only.
- `embeddings` (`MATCH_USE_EMBEDDINGS=true` and the `requirements-ai.txt` extra installed): a missing skill whose embedding cosine similarity to a resume skill is at least 0.80 becomes `related` with `related_to` set. If the model cannot load, matching silently stays in `rules` mode and the response reports the mode used. Embeddings use skill names only, never resume text.
## Action plan
A deterministic template, no LLM. Each missing skill gives one entry with priority (`high` for core, `medium` for required, `low` otherwise), a reason, three steps and an effort estimate, sorted by priority then name. Role and seniority gaps add plain-text hints.
## Application tracker
Statuses: `saved`, `applied`, `interviewing`, `offer`, `rejected`. A `saved` row is a saved job. One row per user and job: `POST /applications` returns 201 when it creates the row and 200 with the existing row when the job is already tracked. Each status change appends an `application_events` row (`from_status`, `to_status`, time); creation records `from_status=null`. `PATCH` updates status and notes. `notes` are user data and are never logged.
## Job alerts
An alert is a name plus criteria, all optional and combined with AND:
| Criterion | Rule |
|---|---|
| `keyword` | Matches job title or description (case-insensitive) |
| `skills` (max 10) | The job must have ALL listed skills |
| `role_family`, `remote_policy`, `country`, `city` | Case-insensitive equality |
| `min_skillradar_score` (0-100) | Job `skillradar_score` at least this |
| `min_match_score` (0-1) | Match score against the user's latest resume at least this. No resume means no notifications |
Only open jobs created after the alert's `last_checked_at` count (new alerts start at their creation time). A run creates at most 50 notifications per alert; overflow is dropped and `last_checked_at` still advances.
### Schedule
The Celery task `skillradar.run_job_alerts` (`app/workers/tasks.py`) runs every `JOB_ALERTS_INTERVAL_MINUTES` (default 15) through Celery beat. The Compose `worker` service runs `celery -A app.workers.celery_app worker --beat`. `POST /job-alerts/run` evaluates only the caller's alerts immediately.
## Notifications
Rows in `notifications` (`kind=job_alert_match`, title, body, `job_id`, `alert_id`, `read_at`). A unique key on user, alert and job prevents duplicates. Deleting an alert keeps its notifications (`alert_id` becomes null). The web header and mobile alerts tab show the unread count.
## Agent
The SkillRadar Agent adds a daily shortlist, approval queue and apply packs on top of this flow. Approving an item saves the job here as `saved`; only you move it to `applied`. Notifications can carry a `link` (for example `/agent` or `/interview?job_id=<id>`), which the web list shows as **Open**. See [`skillradar-agent.md`](skillradar-agent.md).
## Search and fit
`GET /jobs/search?q=` understands natural language ("remote Kubernetes roles in Berlin paying over 70k") and ranks with BM25 plus vectors; `GET /jobs/fit` returns jobs that fit your latest resume with a score, reasons, missing skills and adjacent-role labels. Fit has no floor: jobs under 50% are not shown, 90% and above needs a family match, a level within one step and most must-haves evidenced in your roles, and 100% needs every must-have. On the Jobs page, "Jobs that fit your resume" lists those jobs with a whole-number fit %, a Strong / Good / Stretch badge, "Why this fits" and "Why not", and a "Few strong matches" note when fewer than five jobs reach 70% (the list is never padded). Each card, and each job row in the career graph, has Good fit and Not a fit (with a reason) buttons that can be undone; a Not a fit job disappears from your fit lists, and repeated reasons lower similar jobs for you only. See [`matching-quality.md`](matching-quality.md). A job posted for several locations shows once with a `+N locations` list, each location linking to its own job. Demo and mock jobs are left out unless `include_demo=true`; search also reports `relaxed` filters and `Salary not stated`. Both fall back to keyword search when the embedding model is not installed. See [`semantic-search.md`](semantic-search.md).
## Generated profile
`GET /profile/overview` (job seekers only) composes the Profile page from your own rows on every request, with a 60-second per-user cache (`?refresh=true` skips it). The cache holds at most 256 entries (least recently used out, expired entries dropped on store) and a user's entries are cleared when a resume is analysed or agent preferences change. The LLM provider is not used. Sections: account, resume facts (seniority, years, titles, education, strong skills named at least twice in the resume and partial skills named once, domains, certifications from a small closed list in `app/data/certifications.json`, gaps and the SkillRadar ATS score), a deterministic career snapshot with three strengths, up to 8 recommended jobs from `fit_jobs` with fit, why and missing skills, skills to build (gaps in the fit pool first, then, when fewer than 3, skills asked for by at least 2 live open jobs in your target role families that your resume lacks; each item has a `basis` of `fit_pool` or `target_roles`) with up to 3 free resources each and a link to your latest study plan, career paths (adjacent role groups from `role_adjacency.json` with their share of live open jobs), salary against the market median (always an object: `status` `ok` with `sample_size` and a `scope` of `country`, `all_countries` or `all`; or `insufficient_data` / `no_target_role` with a `reason`; the target family comes from resume target roles, agent role families, the role groups of your titles, then the most common family among your top fit jobs; it tries your country first, then all countries, permanent then any employment type, and needs `MIN_SALARY_SAMPLE` listings), a seven-item checklist with next best actions, an agent summary, application counts by status for the last 30 days, and links. Without a resume the response is `onboarding: true`, `resume: null`, the checklist and next actions; it is never a 404. The response never contains resume text, the file name or another user's data (`tests/test_profile_overview.py`, `tests/test_isolation.py`). Recruiter and admin accounts keep the plain account card. See [`semantic-search.md`](semantic-search.md) for the fit logic.
## Resumes
`/resumes` lets you keep up to 5 resumes: upload, rename, make primary, replace the file, re-parse and delete. The primary resume is the active one: the agent, matching, the profile page and tailored CVs read it. Your first upload becomes primary; later uploads do not take over, so use **Make primary**. Each resume shows its resume score and ATS readiness (0 to 100, estimates). The profile page shows the same panel with score gauges and the checks behind each score. The phone resume tab lists the resumes with a primary pill, **Make primary** and a delete confirmation. See [`resume-tools.md`](resume-tools.md) for the score tables.
## Career roles
`GET /career/roles` (job seekers only) assesses which role families your resume supports (Search engineer, Observability engineer, SIEM and security analytics engineer and so on), with evidence, gaps and market salary per family. `PUT /career/roles/{role_id}/preference` pins, hides or clears a family. `GET /career/graph` grows the graph from a role family to locations, companies and jobs. Seekers land on `/career` after sign-in. See [`career-graph.md`](career-graph.md).
## Endpoints
| Endpoint | Purpose |
|---|---|
| `GET /jobs/{id}/match` | Score, skill statuses, action plan |
| `GET /jobs/search?q=&country=&work_mode=&min_salary=&limit=&offset=` | Public hybrid search (mode, parsed filters, match type) |
| `GET /jobs/fit?limit=` | Job seeker only: jobs that fit your resume (fit, why, why_not, level, missing, adjacent, strong_count, message) |
| `PUT/DELETE /jobs/{id}/fit-feedback`, `GET /jobs/fit-feedback` | Job seeker only: your Good fit / Not a fit votes (owner-private) |
| `GET /profile/overview?refresh=` | Job seeker only: generated profile (resume facts, snapshot, recommended jobs, skills to build, career paths, salary, checklist) |
| `GET /career/roles?refresh=` | Job seeker only: role-family assessment (tiers, evidence, gaps, salary, hidden, needs_resume) |
| `PUT /career/roles/{role_id}/preference` | Job seeker only: pin, hide or clear (`none`) a role family |
| `GET /career/graph?role=&location=&company_id=` | Job seeker only: staged career graph (nodes, edges, ranked rows, breadcrumb, empty state) |
| `POST /applications`, `GET /applications?status=` | Track a job, list |
| `GET`, `PATCH`, `DELETE /applications/{id}` | Detail with events, change status or notes, remove |
| `POST /job-alerts`, `GET /job-alerts` | Create, list |
| `PATCH`, `DELETE /job-alerts/{id}` | Edit (including `is_active`), delete |
| `POST /job-alerts/run` | Evaluate the caller's alerts now |
| `GET/POST /resumes`, `GET/PATCH/DELETE /resumes/{id}`, `PUT /resumes/{id}/file`, `POST /resumes/{id}/reparse`, `GET /resumes/{id}/scores` | Job seeker only: resume library, primary resume, resume score and ATS readiness |
| `GET /notifications?unread_only=&limit=`, `GET /notifications/unread-count` | List, count |
| `POST /notifications/{id}/read`, `POST /notifications/read-all` | Mark read |
## Isolation
Every query filters on the caller's `user_id`. The shared client and routers are covered by 401, 403, 404 cross-user and happy-path tests (`tests/test_applications.py`, `test_job_alerts.py`, `test_notifications.py`, `test_match_api.py`). Logs hold hashed ids, counts and error class names only.
## Not verified locally
The Compose `worker` with beat, embeddings mode with a real sentence-transformers model, and browser or device UI. See [`testing.md`](testing.md).

## Job freshness and wider web search (UI)
- Jobs and Market show an "Updated N h ago" badge from `GET /jobs/freshness`; the hover text lists each provider as fresh, stale or failing. Job rows and the job page show "Last verified" from `last_seen_at`.
- Saved, applied and agent-queue jobs that closed stay visible with a "Closed" chip and date. Apply links are disabled for them.
- Jobs page, job seekers only: "Also search the wider web" is off by default. When on, "From the wider web" lists the exact searches ("We searched for:") and links marked "Not verified by SkillRadar, no fit score". Only role names, generic skills, city or country and seniority are sent, never resume text. Local results render first and do not depend on it.
- Admin `/ingestion`: Ingestion health (batches, per-board state, open and closed counts, index mismatch, catch-up) and Discovered boards (approve or reject).

## Open points (profile, resumes and agent prefill)
Suggested answers, none blocks work. The owner may change any of them.
1. **Resume cap: 5.** Upload beyond that returns 409 and asks you to delete one.
2. **What "update" means.** Replace the file (same entry, keeps its name and primary flag) and re-parse, or rename. In-place text editing is not included. CV versions on `/resume` stay the place to edit wording.
3. **ATS and resume score weights** are our own rules (`WEIGHTS` in `app/services/resume_scoring.py`, table in [`resume-tools.md`](resume-tools.md)), kept in one place to retune.
4. **Delete semantics.** Deleting a resume removes its text, parsed fields, CV versions, suggestions and recommendations. Application documents already created for tracked applications are kept as the user's record of what was sent. This is flagged for the owner: say if they must be deleted too.
5. **Default shortlist size stays 5.** It is a ceiling, never padded.
6. **Migration numbering.** The resume migration is `0022_resume_management`, after `0019_job_freshness`, `0020_web_discovery` and `0021_job_fit_feedback` on `main`. It is tested on a scratch database only.
