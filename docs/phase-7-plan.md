# Phase 7: Product readiness, then recruiter-first launch

Status: draft for owner approval. Base: local `main`. 7.1 report is written in `docs/testing.md`; items 1 and 5 (real browser) await the owner, see `docs/phase-7-1-owner-steps.md`.

## Goal

Make SkillRadar a product we are both satisfied with, test it end to end, then
let friends try it and collect feedback. Revenue plan 1 (recruiter
subscriptions) comes after this phase passes its exit gate. No billing code is
written in Phase 7 beyond what the gate requires.

## Ground rules (unchanged decisions)

- Proprietary, owned by KJC InfoTech Limited. Run free locally via Docker Compose; VPS later.
- UK and Europe first. No scraping of forbidden sites. Adzuna stays disabled.
- Job seeker approves every application. No auto-apply.
- Resumes are PII: no logs, no embeddings of raw PII, synthetic data in tests.
- Workflows never stop, recreate, or delete the user's containers or volumes, and never migrate the user's DB. The orchestrator applies migrations after merge, after a pg_dump backup.

## Sub-phases

### 7.1 Verify what is still unverified (blocker for everything else)
Close the known gaps listed in the Phase 6.1 notes:
- Real from-scratch run: owner wipes volumes, then `make up`. Verify the three demo logins, an idempotent second run, the Berlin Kubernetes query, and `/jobs/fit`.
- Browser walkthrough of every web page as each role (seeker, recruiter, admin).
- Expo app run on a simulator and on a real phone via Expo Go.
- Ollama local LLM run, with fallback off and with no model.
- Chrome extension autofill against 2-3 real ATS apply pages (user clicks Submit).
- API-level search before/after on real data.
- GitHub Actions: first real CI run on the pushed branch.
- First import of UK gender pay gap CSV and (optional) Companies House.
- Fix the two known gaps: employer-name guardrail for sentence-initial or lowercase names, and the "Go" skill check on real resumes.
Exit: a written verification report in `docs/testing.md` with pass/fail per item.

### 7.2 Product polish
- Empty, loading, and error states on every screen. First-run onboarding for each role.
- Mobile and responsive pass on the web app. Accessibility basics (labels, contrast, keyboard).
- UK/EU copy, GBP/EUR formatting, consistent brand use.
- Recommendations empty after fresh spin-up: show a clear "ingestion running" state.
- Performance: API cold start (about 27 s), search latency, large-result pagination.

### 7.3 Recruiter experience (the product we will sell)
- Recruiter onboarding: company profile, post or claim roles, saved searches.
- Candidate search with explainable match, shortlist, notes, and a pipeline view.
- Candidate consent: job seekers opt in to being discoverable, can see who viewed or contacted them, and can opt out any time. Contact goes through the platform.
- Recruiter verification: recruiter role granted by admin or a verified company email domain, never self-selected.
- Admin console: user and role management, review moderation, ingestion health.

### 7.4 Trust, legal, and data protection (needed before outside users)
- Terms of service, privacy policy, cookie notice, acceptable-use policy (drafts to be reviewed by a solicitor).
- GDPR: lawful basis for candidate discovery, data export, account and data deletion, retention periods, DPA template for recruiters.
- Review moderation policy and takedown route.
- Per-source terms check for ATS data used commercially (record in `docs/job-source-strategy.md`).
- Rate limiting, abuse controls, security review (OWASP top 10, dependency audit, secrets scan).

### 7.5 Deployment to a cheap VPS
- Hetzner-class server, 8 GB RAM minimum (Elasticsearch about 4 GB).
- Docker Compose production profile, Caddy or Traefik for HTTPS, domain, environment-specific config.
- Supabase self-hosted or hosted free tier: decide and record.
- Backups (nightly pg_dump plus ES snapshot), restore test, uptime monitoring, log retention without PII.
- Staging versus production separation. No demo accounts in production.
- Expo: EAS preview builds for friends (internal distribution only).

### 7.6 Friends beta and feedback loop
- Invite-only access code or allow-list. 5-10 friends across seeker and recruiter roles.
- In-app feedback button and a short survey. Optional privacy-respecting analytics (self-hosted, no PII).
- Test script of 6-8 tasks per role. Weekly triage of feedback into fixes.
- Success measures: a task completes without help, fit scores judged sensible, no data or privacy incident.

### 7.7 Revenue readiness (design only, no code unless gate passes)
- Plan limits design for free vs recruiter paid tier, Stripe and VAT approach under KJC InfoTech Limited, pricing hypotheses to test with beta recruiters.

## Exit gate

Phase 7 is done when all of these hold:
1. 7.1 report shows no open blocker.
2. Owner and agent both sign off after a joint full walkthrough.
3. Deployed on a VPS with HTTPS, backups, and a successful restore test.
4. Legal documents in place and GDPR export/delete working.
5. At least 5 friends completed the test script and feedback is triaged.

Then Phase 8: Stripe billing, recruiter plan, plan-limit enforcement.

## Suggested workflow order

1. 7.1 first (single workflow, with the owner running the volume wipe).
2. 7.2 and 7.3 in parallel worktrees.
3. 7.4, then 7.5, then 7.6. 7.7 runs alongside 7.6.

## Open decisions for the owner

- Supabase in production: self-hosted on the VPS or the hosted free tier?
- Domain name and where to buy it.
- Do friends test on real data or synthetic only for the recruiter side? (Recommended: synthetic candidates, real jobs.)
- Is a solicitor review budgeted before wider launch?
