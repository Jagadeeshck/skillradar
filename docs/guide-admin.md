# User guide: administrator
This guide covers what an administrator can do in SkillRadar and how jobs move from discovery to the job board that users search. Each statement was checked against `apps/web`, `apps/mobile`, `services/api` and the `Makefile`. Commands run from the repository root on the machine that hosts the stack.
## What the admin role is for
| Where | What you can do |
|---|---|
| Web `/ingestion` (admin only) | Read ingestion health, approve or reject discovered boards, run the three mock demo feeds, read recent runs |
| Web Market, Jobs, Companies, Profile | Same public pages as everyone. Profile shows the plain account card. |
| API (`/admin/*`, `/sources*`, `/ingestion/*`, `POST /jobs`, `POST /seed`) | Manage boards and roles, run ingestion, create jobs. See [`api-overview.md`](api-overview.md). |
| Command line (`make` targets and `python -m app.scripts.*`) | Grant roles, discover boards, reindex, seed |
The web sidebar for an administrator shows Market, Ingestion, Jobs, Companies and Profile. The phone app shows Market, Jobs and Profile only. There are no admin screens on the phone.
Administrators cannot use job seeker features (resume library, agent, applications, alerts) or recruiter search. Those routes return 403 for the admin role.
## Signing in
- On a developer's machine, `make up` creates a local-only demo administrator, `demo.admin@example.com`, beside a demo job seeker and recruiter. Its password is a documented default in `.env.example`. It works only on a local stack. Never reuse it, never set it on a hosted deployment, and never put a real person's details on these accounts.
- The creation script refuses to run unless `APP_ENV=local` and the sign-in service runs on the same machine. It is a command line script with no web route.
- On any real deployment, make your own first administrator with the command in [Granting a role](#granting-a-role).
## Granting a role
The target user must already have signed in once, so that a SkillRadar profile exists.
1. Find the user's id (the Supabase Studio user list at `http://localhost:54323` on a local stack, or `GET /me` while signed in as that user).
2. Run `make grant-role USER_ID=<uuid> ROLE=<job_seeker|recruiter|admin>`.
3. Ask the user to sign out and in again.
An existing administrator can also call `POST /admin/users/{id}/role` with `{"role": "..."}`. It refuses to change your own role (`cannot_change_own_role`). There is no web screen for either route. Self-sign-up can never create an administrator. Details: [`auth-and-roles.md`](auth-and-roles.md).
## How jobs get from discovery to the board
"The board" here means the company career boards SkillRadar reads, and the Jobs page users search after they have been read. Jobs are never typed in by hand in normal use.
### The sources
- **Registry boards.** `services/api/app/data/company_boards.json` lists verified public boards on Greenhouse, Lever, Ashby, SmartRecruiters and Workable. `make seed-boards` loads them into the `company_boards` table when that table is empty. It is safe to run again.
- **Discovered boards.** Found by the discovery script, then approved by you.
- **Adzuna** runs only if its keys are set in `.env`. By default they are empty, so it is off.
- **Not used.** SkillRadar does not scrape LinkedIn, Indeed or Glassdoor. The three "Mock" cards on `/ingestion` are labelled **Mock (not real data)**.
### Discovering new boards
Discovery is a command you run by hand. Nothing starts it automatically.
```bash
docker compose exec api python -m app.scripts.discover_boards --dry-run
docker compose exec api python -m app.scripts.discover_boards
```
- The first command probes and reports, and saves nothing. The second saves what passed.
- Options: `--no-homepages`, `--common-crawl N`, `--guess`, `--wikidata N`, `--max-companies N`, `--max-probes N`. They are off or small by default.
- Candidates come from your own board registry and companies table, company homepages and careers pages (robots.txt respected), and optionally Common Crawl, Wikidata and slug guesses from company names.
- Each candidate gets one call to the board's public jobs API. It passes only on HTTP 200 with at least one job.
- A board that passes is saved **disabled** with `review_status=pending` and `origin=discovered`. Nothing is ingested yet.
### Approving a discovered board
1. Open `/ingestion` and find **Discovered boards**.
2. Each pending board shows the company, provider and board id. Choose **Approve** or **Reject**.
3. **Approve** checks the board once more. If it is no longer public, the request fails and the board stays pending. Otherwise the board is enabled and approved and joins the normal schedule.
4. **Reject** disables the board and marks it rejected. It will not be offered again.
A board must be approved before it can be enabled. Enabling a pending board through the API returns `board_pending_review`.
### Board lifecycle
```mermaid
stateDiagram-v2
    [*] --> Candidate: discovery script finds a URL
    Candidate --> Discarded: probe fails or no jobs
    Candidate --> Pending: probe passes (saved disabled)
    Pending --> Approved: admin approves (enabled)
    Pending --> Rejected: admin rejects
    Approved --> Ingested: scheduled run fetches jobs
    Ingested --> Ingested: next scheduled run
    Ingested --> AutoDisabled: 5 failed runs in a row
    AutoDisabled --> Approved: admin re-enables
    Rejected --> [*]
    Discarded --> [*]
```
Registry boards start at Approved. An approved board that fails five runs in a row is disabled by the scheduler. Re-enable it with the company boards API (`PATCH /admin/company-boards/{id}` with `enabled: true`) after it recovers. `POST /admin/company-boards/{id}/verify` probes it again.
### The ingestion run
```mermaid
sequenceDiagram
    autonumber
    participant S as Celery beat / worker start
    participant I as Ingestion service
    participant B as Public board APIs
    participant P as PostgreSQL
    participant E as Elasticsearch
    S->>I: Scheduled pass (every 360 min by default) or catch-up
    loop each enabled and approved board
        I->>B: Fetch all jobs (polite, one request gap)
        B-->>I: Job list
        I->>I: Parse, remove duplicates, classify skills
        I->>P: Insert new jobs, update changed jobs, reopen returning jobs
        I->>E: Index jobs with local embeddings
        I->>I: Reconcile: count missed runs for unseen jobs
        I->>P: Close jobs after repeated misses (capped)
    end
    I->>P: Record the batch (counts, status)
```
- **Schedule.** A pass runs every `INGESTION_INTERVAL_MINUTES` (default 360, minimum 15) while `INGESTION_SCHEDULE_ENABLED` is true, which is the default.
- **Catch-up.** When the worker starts it first waits for the database schema to reach the latest version, then checks the last finished pass. If none exists or it is older than `INGESTION_CATCHUP_AFTER_HOURS` (default 24), it queues a catch-up run 90 seconds later. An hourly check retries a catch-up that was missed. This matters because the stack is often up for only a few hours a day.
- **Only enabled, approved boards** are fetched. A failed board does not stop the others.
- **Closing jobs.** A job that is absent from a complete, plausibly sized fetch gets a missed run. It closes after 2 in a row (`JOB_CLOSE_AFTER_MISSES`) once it was last seen more than 20 hours earlier (`JOB_CLOSE_GRACE_HOURS`). One board pass closes at most 40% of that board's open jobs, or 3 jobs if that is higher (`JOB_CLOSE_MAX_FRACTION`). Empty, incomplete or very small fetches close nothing. Jobs of disabled or failing boards that nothing has refreshed for 30 days close with the reason `expired`. Closed jobs leave search and fit lists, but stay visible to users who saved, applied to or were shortlisted for them.
- **Reopening.** If a closed job appears on its board again, the next run reopens it.
- **Search index.** Elasticsearch is the only vector store. The `jobs` alias points at the `jobs-v2` index that holds embeddings from the local bge-small model. PostgreSQL holds relational data only. Rebuild the index with `make reindex-jobs` (add `ARGS=--dry-run` or `ARGS=--no-swap`).
### Job lifecycle
```mermaid
stateDiagram-v2
    [*] --> Open: first seen on an approved board
    Open --> Open: seen again (missed runs reset to 0)
    Open --> Missed: absent from a complete fetch
    Missed --> Open: seen again
    Missed --> Closed: 2 misses and grace period passed
    Open --> Closed: board disabled or failing for 30 days (expired)
    Closed --> Open: appears on the board again (reopened)
```
### What becomes a record in the database
| Item | Stored? |
|---|---|
| Jobs from an approved, enabled board | Yes, through normal ingestion and reconcile |
| A discovered board that passed the probe | Yes, as a disabled pending board. Its jobs are not fetched until you approve it. |
| A rejected board | Yes, marked rejected, so it is not offered again |
| Links from a user's optional "wider web" search with the default (`own`) provider | Not stored. The provider reads boards already in our database. |
| Results from the optional Brave provider | Never stored. They are shown once, because Brave's terms forbid storing them. |
More on the providers, budgets and free feeds that were researched but not built: [`job-source-strategy.md`](job-source-strategy.md) and [`architecture.md`](architecture.md).
## Reading the ingestion page
Open `/ingestion`. Sections, top to bottom:
1. **Reliable ingestion demo flows.** Three mock cards (Global Banks, Mock LinkedIn, Mock Indeed) and their **Run** buttons. They create clearly marked mock jobs. Demo and mock jobs are hidden from users unless they tick **Include demo jobs**.
2. **Discovered boards.** The review list described above.
3. **Ingestion health.**
    - Tiles: open jobs, closed jobs, closed in 24 hours, closed in 7 days.
    - A **Search index mismatch** warning appears when Elasticsearch and PostgreSQL disagree on open jobs. Run `make reindex-jobs`.
    - A line that says whether the schedule is on, when the last pass finished, and whether a catch-up is due.
    - **Recent batches**: started, trigger (scheduled, catch-up or manual), status, boards ok out of total, closed and reopened counts.
    - **Boards**: company, provider, state, jobs, last complete fetch and a note. State is *ok*, *stale* (no complete fetch for 48 hours), *failing* or *disabled*.
4. **Recent ingestion runs**: a table of runs with source, status, found, created, updated, started and error.
Users see a matching freshness badge ("Updated N h ago") on Jobs and Market, based on the same data.
## Routine tasks
| Task | Command or place |
|---|---|
| Start everything | `make up` (see [`build-guide.md`](build-guide.md)) |
| Load the board registry | `make seed-boards` |
| Find new boards | `docker compose exec api python -m app.scripts.discover_boards` |
| Approve or reject a board | `/ingestion`, **Discovered boards** |
| Rebuild the search index | `make reindex-jobs` |
| Give someone a role | `make grant-role USER_ID=<uuid> ROLE=<role>` |
| Check the stack is running | `make ps` |
| Stop the stack when you are done | `make down` (stop Supabase separately with `make supabase-down`) |
The product has no funding, so the default choices are the free ones. The stack runs locally, the default discovery provider needs no key, and paid options such as Brave are off until you add a key to `.env`. Keys live only in `.env`, never in the repository.
## Privacy for administrators
- Resumes and agent answers belong to job seekers. The resume library routes (`/resumes*`) require the job seeker role and return only the caller's own resumes. The admin web pages have no resume screen. Database administrators with direct access can still read the tables, so treat database access as access to PII.
- Logs and traces hold hashed ids and counts, never resume text, answers or tokens.
- The admin matching export (`GET /admin/matching/feedback-export`) is aggregated. It has no user ids, emails or job text, and it hides groups of fewer than three users.
- Keep the demo logins local. They are for developer machines only.
## Not built yet
A background discovery that runs after a search with few matches, and free job feed adapters, are described as planned or researched only. They are not part of the product today. See [`architecture.md`](architecture.md) and [`job-source-strategy.md`](job-source-strategy.md).
