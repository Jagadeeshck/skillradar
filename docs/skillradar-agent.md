# SkillRadar Agent
The agent picks a short list of jobs for you each day, prepares an application pack for each one, and waits for your approval. It never applies for you. You read the pack, approve it, and submit on the employer's own page. It is for job seekers only.
## Flow
1. **Settings.** You turn the agent on and set preferences (web: Agent settings, phone: Agent tab, Settings). The agent is off until you do.
2. **Shortlist.** Once per local day after 07:00 in your time zone (Celery beat task `skillradar.run_agent_shortlist`, checked every `AGENT_SHORTLIST_INTERVAL_MINUTES`, default 60), or when you press **Run now** (at most `AGENT_MAX_MANUAL_RUNS_PER_DAY`, default 3). Each user runs in its own transaction, so one failure does not stop the others.
3. **Pack.** For every shortlisted job the agent builds a tailored CV, a cover letter, a recruiter email and screening answers (see Apply pack).
4. **Review.** You open the item, read the explanation, edit any text, then **Approve** or **Dismiss** with a reason.
5. **Apply.** After approval you apply on the employer's page (see Submission routes), then press **I applied**.
6. **Follow-up.** The agent reminds you to follow up and to prepare for interviews (see Nudges).
Item states: `pending` to `approved` or `dismissed`; `approved` to `applied`; `pending` or `approved` to `expired` (the job closed and the item is older than 30 days). Only **Approve** moves a pending item, and it creates or reuses your tracker entry with status `saved`. `applied` is set only by you: **I applied** in the web or mobile app, or the confirmation in the extension. Shortlist generation, nudges, push and the extension never create or change a tracker entry on their own.
## Preferences
All lists are optional; an empty list means no limit.
| Setting | Effect |
| --- | --- |
| `titles`, `role_families` | Job title keyword or role family must match one of them. |
| `countries`, `cities` | Country codes (for example `GB`, `IE`). Cities apply to jobs that are not remote. |
| `work_modes`, `employment_types`, `seniority` | Remote, hybrid, onsite; permanent, contract and so on; a job must be within one seniority level of your choice. |
| `salary_floor`, `currency` | A job is dropped only when it shows a salary in the same currency and the top of its range is below the floor. Jobs without salary stay and are labelled "salary not disclosed". |
| `needs_sponsorship` | A job whose text says it offers no sponsorship, or that requires an existing right to work, is dropped. Unknown stays and is labelled "visa unknown". |
| `include_companies`, `avoid_companies` | Preferred companies score higher. Avoided companies (exact name, case-insensitive) are never shortlisted. |
| `shortlist_size` | 1 to 10, default 5. |
| `followup_days` | 1 to 60, default 7. |
| `timezone` | IANA name, default `Europe/London`. |
| `use_ai` | Default off. When on, **Regenerate** may use the Ollama-first provider chain. Packs are always built by rules at shortlist time. |
| `profile_answers` | Facts you type for screening answers: right to work per country, notice period, earliest start, willingness to relocate, links, salary expectation note. |
Pause stops the daily run, nudges and manual runs without losing settings.
## Ranking and diversity
Candidates are open jobs from the live sources first seen or posted in the last 21 days, which you have not been shown before (a dismissed job is never shown again), whose duplicate key is not already shortlisted or tracked, and which are not in your tracker beyond `saved`. Unknown job fields (country, city, work mode, type, seniority) keep the job eligible; only known mismatches remove it.
Score (0 to 100, one decimal, deterministic): `100 * (0.70 * match + 0.10 * salary_fit + 0.10 * work_fit + 0.05 * freshness + 0.05 * preferred_company)`.
- `match` is the context fit (`context_ranker`, the same score as `/jobs/fit`: work history, level, must-have evidence). A match below 0.50 drops the job.
- `salary_fit` is 0.5 when unknown; otherwise the job midpoint against the role and country salary statistics (1.0 at or above p75, 0.75 at or above median, 0.4 at or above p25, else 0.1; 0.5 when the sample is too small).
- `work_fit` is 1.0 for an exact work-mode and country match, 0.6 for a partial one.
- `freshness` is `max(0, 1 - age_days / 21)`. `preferred_company` is 1.0 for a company you prefer.
Order is score, then newest, then job id. Picking is greedy with two caps: at most 2 jobs per company, and with two or more target role families at most `ceil(0.6 * size)` per family. Fewer eligible jobs than `shortlist_size` is a valid result; the list is not padded (so a day with three eligible jobs shows three, whatever `shortlist_size` is). Each item stores why it was picked (score parts, matched and missing skills, salary, work mode, visa label, one sentence). The reasons come from rules, never from a model.
## Apply pack
- **Tailored CV.** A CV version for that job (the existing tailored-CV feature), downloadable as PDF or DOCX.
- **Cover letter and recruiter email.** Built from templates over your CV. After approval they are also copied into the application's documents.
- **Screening answers.** A closed question bank (`app/data/screening_questions.json`): right to work, sponsorship, notice period, earliest start, salary expectation, relocation, work mode, years of experience, current title and employer, key skills for the role, why this role, links. Answers come only from your CV and your saved profile answers. A fact the agent does not have is left empty and marked **needs input**; it is never guessed. Diversity, equal opportunity, disability, veteran, criminal record and clearance questions are never drafted, and the extension leaves them alone.
- **Prefill from the active resume.** The four CV-driven answers (current employer, key skills, why this role, profile links) are read from your active (primary) resume and rebuilt when it changes (make primary, replace, re-parse, delete). Only open items (pending, approved) are rebuilt; applied, dismissed and expired items and tracker rows are left alone. Each answer can carry `evidence` (employer, title and dates from the CV; the skills that match; links classified as LinkedIn, GitHub, portfolio or other, tracking parameters removed). Key skills lists only skills your CV evidences; core or required job skills it does not are shown as `missing` ("not on your CV") and never claimed. **Why this role** is a short draft from CV facts and job facts, flagged `suggested`: it stays unapproved, is listed as needing input and is not filled by the extension until you edit or approve it. A suggestion drafted from an earlier resume is redrafted when the active resume changes.
- **Guardrail.** All generated text is checked against your CV for invented employers, skills and proper nouns. Text that fails is not stored; that part is left empty and flagged. Edits you save are checked too, and flags are shown on the review screen. See [`resume-tools.md`](resume-tools.md).
## Approval rules
- Nothing leaves SkillRadar and nothing is submitted without your action.
- Only your signed-in session can approve, dismiss, edit or mark applied. The browser extension token cannot do any of these.
- Dismiss needs a reason (not interested, wrong location, salary too low, wrong seniority, company, visa, other) and takes an optional note up to 300 characters.
## Submission routes and the D1 finding
Each item has one route, set from the apply URL:
| Route | When | What you do |
| --- | --- | --- |
| `extension` | The apply page is on a supported ATS host (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Workday, Oracle or Taleo). | Open the page, click the SkillRadar extension, check the filled fields, attach your CV and press the site's submit button yourself. |
| `open_apply_page` | Any other apply URL. | Open the page and use the copy buttons. |
| `copy_paste` | No apply URL. | Copy the text and apply through the employer. |
**No API submission is built.** Date checked: 2026-12-27 (Phase 5 planning). Official documentation of the five ATS providers shows that each submission endpoint needs a credential issued by the employer for its own account:
- Greenhouse Job Board API, https://docs.greenhouse.io/job-board.html: "Only the application submission endpoint (POST https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{id}) requires Basic Auth", using the employer's Job Board API key, which the docs say should be proxied by the employer's own servers.
- Lever Postings API, https://github.com/lever/postings-api: "To use the POST API, you need an API key, which a Super Admin of your account can generate", for a custom form on the employer's own site.
- Ashby, https://developers.ashbyhq.com/reference/applicationformsubmit and https://developers.ashbyhq.com/docs/authentication: `applicationForm.submit` "Requires the candidatesWrite permission" on an API key an Ashby admin creates.
- SmartRecruiters Application API, https://developers.smartrecruiters.com/docs/application-api and https://developers.smartrecruiters.com/docs/authentication-api-key: for customers and partners building their own career site, with an API key from a customer administrator or OAuth with `candidate_applications_manage`.
- Workable, https://workable.readme.io/reference/job-candidates-create: `POST /jobs/:shortcode/candidates` needs scope `w_candidates` on an account access token.
None documents a submission route for a candidate without an employer key. Using one would mean holding or requesting third-party credentials, which SkillRadar does not do and which the providers' terms do not grant to it. So there is no submission code, client or secret setting. Revisit only if a provider documents candidate-side submission. Not verified: partner programmes that might grant such access (out of scope).
- **Suggestion approval.** An answer drafted by the agent (today only why this role) carries `suggested: true` and `approved: false`. Editing it or pressing **Approve this answer** (`PATCH /agent/items/{id}/pack` with `{key, approve: true}`) sets `approved`. Until then the extension reports `awaiting_approval` and types nothing, and the web and mobile apps do not offer it for copying. Nothing is applied without you.
- **Shortlist size.** `shortlist_size` (default 5, range 1 to 10) is a ceiling, never a target. A day with three eligible jobs gives three. "Three per day" therefore means fewer than 5 jobs qualified, not a setting.
## Browser extension
Chrome only, loaded unpacked. Build and load it as described in [`browser-extension.md`](browser-extension.md): `pnpm --filter @skillradar/extension build` (or `make extension-build`), open `chrome://extensions`, switch on Developer mode, choose **Load unpacked** and select `apps/extension/dist`. To pair it, open Agent settings in the web app, press **Create pairing code**, and paste the code into the extension popup within two minutes. The code is shown once, kept only in the page's memory and never saved. The paired extensions are listed on the same page with a **Revoke** button.
## Nudges
Daily task `skillradar.run_agent_nudges` (every `AGENT_NUDGE_INTERVAL_MINUTES`). Rules only, at most one per kind per user per day, skipped while paused or when you switch that kind off:
- **Follow-up** when an application has been `applied` for `followup_days` without a later status change.
- **Interview preparation** when an application is `interviewing` and has no interview preparation yet; the link opens `/interview?job_id=<id>`, which opens or creates the preparation for that job.
- **Near miss**, weekly: "Learn X to unlock N more jobs", linking to the study plan for that skill.
Each is an in-app notification (with a link), and a push when push is on.
## Push and retries
The notification table is the source of truth. Creating a notification writes a push outbox row for each of your active devices unless push or that kind is off. A worker task (`skillradar.deliver_pushes`, every minute) sends in batches of up to 100 to the Expo push service (`EXPO_PUSH_URL`; `EXPO_ACCESS_TOKEN` only if your Expo account requires it). Network errors, HTTP 429 and 5xx are retried after 1 minute, 5 minutes, 30 minutes, 2 hours and 6 hours (plus up to 20% jitter), then the message is marked dead. A `DeviceNotRegistered` answer or receipt turns the device off at once. A receipt check (`skillradar.check_push_receipts`, every 5 minutes) handles late errors. Messages older than 24 hours are dropped.
On the phone, push needs an EAS project id (`extra.eas.projectId` in the Expo config or `EXPO_PUBLIC_EAS_PROJECT_ID`). Without one, the app asks for no permission and shows "Push is not configured". Signing out removes the phone from push. Real device delivery is not verified (see [`testing.md`](testing.md)).
## Quiet hours
Set a start, an end and a time zone in notification settings. Push messages created during quiet hours wait until the end. In-app notifications are not delayed.
## Data stored
Tables: `agent_preferences`, `agent_shortlist_items`, `agent_apply_packs` (letters, answers, a link to the tailored CV), `agent_activity`, `push_devices`, `push_outbox`, `notification_settings`, `extension_pairings` and `extension_tokens` (hashes only), plus the `dedupe_key` and `link` columns on `notifications`. Migrations `0010_agent_core`, `0011_notifications_push` and `0012_extension_auth`.
## Privacy
Your CV and answers are personal data. Logs and trace labels hold hashed ids, counts and error class names only, never CV text, answers, pairing codes or tokens. Packs are built by rules, so nothing goes to a cloud model by default; with `use_ai` on, the local model is tried first and any cloud fallback gets redacted text (see [`ai-providers.md`](ai-providers.md)). Push tokens are never logged and only the last characters are shown. The extension holds a separate limited token (SHA-256 stored on the server, 30 days) and never your sign-in. SkillRadar never stores third-party passwords or cookies, logs in for you, or bypasses CAPTCHAs.
## Not verified locally
Real Expo push delivery on a device, the extension on live employer pages (fixtures are synthetic), the web and mobile screens in a browser or on a device, real Redis and Celery beat in Docker. See [`testing.md`](testing.md).
