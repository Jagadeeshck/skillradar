# Roadmap

Everything on this page except the "Built today" section is **planned, not built**. Phases 7.2 onward come from [`phase-7-plan.md`](phase-7-plan.md), which is still a draft for owner approval. Dates are not committed.

## Principles

- **The product has no funding, so free options come first.** Local Docker Compose now, a cheap VPS later. Paid services stay optional and off until a key is added to `.env`.
- Proprietary and `UNLICENSED`, owned by KJC InfoTech Limited.
- UK and Europe first.
- No scraping of LinkedIn, Indeed or Glassdoor. Adzuna stays disabled.
- The job seeker approves every application. Nothing is applied automatically.
- Resumes are personal data. Recruiter search uses synthetic data only until the legal work in phase 7.4 is done.
- Elasticsearch is the only vector database. PostgreSQL has no pgvector and none is planned.
- Supabase local auth stays as it is. No change to the Supabase setup is proposed.

## Built today

Summarised in [`../README.md`](../README.md): resume library and scoring, ingestion from public ATS boards with reconcile and catch-up, own board discovery with admin approval, hybrid search and fit, the job seeker agent with approval queue, web, Expo mobile and Chrome extension clients, and the recruiter people-search proof of concept on synthetic data.

## Phases

| Phase | Goal | Status |
|---|---|---|
| 7.1 Verify what is unverified | Owner runs the from-scratch `make up`, Expo Go, extension and Ollama checks. The written report is in [`testing.md`](testing.md). | Partly done. Owner steps are in [`phase-7-1-owner-steps.md`](phase-7-1-owner-steps.md). |
| 7.2 Product polish | Loading, empty and error states, onboarding per role, accessibility, UK/EU copy, performance. | Planned |
| 7.3 Recruiter experience | Recruiter onboarding, explainable shortlist and notes, candidate consent, recruiter verification. | Planned |
| 7.4 Trust, legal and data protection | Terms, privacy policy, GDPR export and deletion, retention, per-source terms check, security review. | Planned |
| 7.5 Cheap VPS | Compose production profile, HTTPS, backups with a restore test, uptime monitoring, no demo accounts. | Planned |
| 7.6 Friends beta | Invite-only, 5 to 10 friends across roles, feedback loop. | Planned |
| 7.7 Revenue readiness | Plan limits and pricing design only. | Planned |
| Later | Stripe billing and recruiter plan (phase 8), on-demand discovery and free feed adapters (below). | Not started |

## Near-term fixes

| Item | Detail |
|---|---|
| Profile tab timeouts | The owner reports that the profile tab still times out and reloads, even though resume upload, replace and delete now work. A list performance fix has landed (no spelling suggestions in scoring, content-hash score cache warmed on upload, a 2 second list budget, Retry states in the web app), and this report comes after it. To be investigated after the documentation. |
| CORS origin setting | The API allows only `http://localhost:3000`. A `CORS_ALLOW_ORIGINS` setting is needed before any deployment (finding F1 in [`testing.md`](testing.md)). Needs owner approval. |
| Model warm-up | `/health` returns 200 before the embedding model loads, so the first hybrid search after a start is slow (finding F2). |
| Review the ATS terms | The terms of Greenhouse, Lever, Ashby, SmartRecruiters and Workable have not been reviewed. Do this before commercial launch and record the result in [`job-source-strategy.md`](job-source-strategy.md). |
| Account and data deletion | Only resume deletion exists ([`security-and-privacy.md`](security-and-privacy.md)). Part of 7.4. |

## PLANNED, NOT IMPLEMENTED: on-demand discovery (after the friends beta)

Owner idea, decision postponed. When a search returns few strong matches, a background job would look for more boards for that role family and location, using non-identifying signals only, with daily and per-user caps. It would validate boards, auto-approve only those on the five trusted platforms that meet a minimum number of open jobs, and give an admin a "disable this board" undo. Approved boards go through the normal ingestion and indexing, then the user is told to refresh. The first search never waits on the web. It cannot reach jobs that exist only on LinkedIn or Indeed. The sequence diagram is in [`architecture.md`](architecture.md) section 15.

Open decisions, none made yet:

1. The auto-approval policy: which platforms, what minimum number of open jobs, and whether any board may skip admin review.
2. How an admin reviews and undoes auto-approved boards, and how quickly.
3. The caps: daily global, per user, and per role family and location.
4. Which signals may be queued and how they stay non-identifying.

## Free job feeds (researched, not implemented)

Checked December 2026 from each provider's own pages. Each would be a separate source adapter. None is wired in. Full table with limits and links: [`job-source-strategy.md`](job-source-strategy.md#free-job-apis-worth-adding-next-not-implemented).

| Source | Region | Terms as read |
|---|---|---|
| Himalayas | Remote | Free, key optional. Apply must use their `applicationLink` with visible credit. Commercial use allowed under those conditions. |
| Remotive | Remote | Link back and name Remotive. 24 hour delay. At most 4 fetches a day advised. No passing jobs to other boards. |
| Reed.co.uk | UK | Free API key, up to 100 results a request. Terms not shown on the developer page. |
| Arbeitnow | EU, UK | No key. Commercial users are asked to agree a monthly fee. |
| Jobicy | Remote | No key, 7 day window, 3 hour delay. Original apply URLs need paid commercial access. |
| RemoteOK | Remote | Must link back with a followed link and name Remote OK. Logo needs written permission. |
| The Muse | Not verified | Terms not verified. The documentation URLs redirected to a marketing page. |
| Working Nomads | Not verified | Terms not verified. Our fetch got HTTP 403. |
| EURES | EU | Terms not verified. Our fetch got HTTP 429. |

Decision needed from the owner: which feeds to add first. Himalayas and Remotive allow display with attribution. Arbeitnow and Jobicy need paid or agreed terms for commercial use.

## Open decisions for the owner

- Supabase in production: self-hosted on the VPS or the hosted free tier.
- Domain name and where to buy it.
- Whether friends test the recruiter side with synthetic candidates only (recommended) or real data.
- Whether a solicitor review is budgeted before a wider launch.
- Which free feeds to add, and the on-demand discovery decisions above.
