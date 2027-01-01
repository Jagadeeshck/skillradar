# Security and privacy

SkillRadar is proprietary software (`UNLICENSED`, owned by KJC InfoTech Limited) and is not deployed to production. This page describes what the code does today. Open gaps are listed at the end, not hidden.

Resumes are personal data (PII). Every rule below follows from that.

## What counts as sensitive

| Data | Where it lives | Notes |
|---|---|---|
| Resume text and parsed fields | PostgreSQL, `resume_profiles` (`extracted_text` and parsed columns) | The core PII. Owned by one user. |
| Agent answers, application packs, generated CVs and letters | PostgreSQL | Derived from the resume. |
| Email, role, Supabase user id | Supabase Auth (sign-in) and the API `users` table | |
| Career preferences, saved searches, applications, alerts | PostgreSQL | Owned by `user_id`. |
| Company reviews | PostgreSQL | First-party and anonymous, see [Reviews](#reviews). |
| Recruiter candidate data | Elasticsearch people-search index | **Synthetic data only.** No real candidate is loaded. |
| Secrets (API keys, JWT secret) | `.env` on your machine only | Never committed. |

## Authentication and roles

Sign-in uses Supabase Auth (local Supabase CLI now). The API only verifies the token: signature (JWKS or HS256 secret), `exp`, `sub` (must be a UUID), audience, and issuer when `SUPABASE_JWT_ISSUER` is set. The algorithm `none` is rejected. With neither `SUPABASE_JWKS_URL` nor `SUPABASE_JWT_SECRET` set, every protected route returns 401.

The role (`job_seeker`, `recruiter`, `admin`) is read from the API `users` table, never from the token, because token metadata is user-editable. `admin` cannot be self-assigned. Recruiter self-signup is off by default (`ALLOW_RECRUITER_SELF_SIGNUP=false`). Full detail, including the route table: [`auth-and-roles.md`](auth-and-roles.md) and [`web-auth.md`](web-auth.md).

This project makes no changes to the Supabase setup.

## Isolation between users

- A resume, application, alert, notification or saved search that is not the caller's returns 404, never 403, so ids cannot be probed.
- The resume library routes (`/resumes*`) require the job seeker role. The admin web pages have no resume screen.
- Database administrators with direct access can still read the tables. Treat database access as access to PII.

## Resumes

- **Upload checks:** a size limit (`RESUME_MAX_BYTES`, 5 MB by default), a file type check (PDF, DOCX or TXT), a content signature check (`%PDF-` for PDF, a ZIP header for DOCX), only the first 20 PDF pages are read, and a zip-bomb check for DOCX (at most 1,000 entries and 50 MB uncompressed). See `services/api/app/services/resume_parser.py`.
- **ATS check with a file:** `POST /resume/ats-check` reads an uploaded file in memory for that check only and does not store it ([`resume-tools.md`](resume-tools.md)).
- **Derived facts:** file inspection keeps booleans and counts only, never text.
- **Delete:** `DELETE /resumes/{id}` removes the resume and everything derived from it in one transaction. Replacing a file deletes the derived rows first ([`architecture.md`](architecture.md) section 8.1).
- **Score cache:** scores are cached under a hash of the text and file facts. The key is a hash, not the resume.

## AI providers and what leaves the machine

- **Default is local.** Resume parsing uses a rules parser and, when configured, a local Ollama model on the host. Embeddings come from a local `BAAI/bge-small-en-v1.5` model. Nothing is sent to a cloud service for these.
- **Optional cloud fallback (Gemini)** is off (`AI_FALLBACK_PROVIDER=none`). When you turn it on and local confidence is below `AI_CONFIDENCE_THRESHOLD`, the text is first passed through `redact_text`, which removes emails, URLs, phone numbers and street-address lines (`services/api/app/ai/redact.py`). Names and other free text are not removed by this function, so treat the fallback as a deliberate choice. See [`ai-providers.md`](ai-providers.md).
- **Web discovery** queries are built from closed-vocabulary signals only (role family labels, up to three known skill names, one city or country, a seniority word). Resume text, name, employer, email and phone never reach the query builder. With the default `own` provider the query never leaves SkillRadar. It is opt-in per user and off by default ([`job-source-strategy.md`](job-source-strategy.md)).

## Logging and observability

- Logs are ECS JSON on stdout. Fields whose names contain `authorization`, `cookie`, `token`, `secret`, `api_key`, `password`, `resume_text`, `extracted_text` or `raw_text` are replaced with `[REDACTED]` (`services/api/app/core/logging.py`).
- Client IPs in access logs are truncated (IPv4 to /24, IPv6 to /48) through `truncate_ip`.
- Elastic APM request body capture is off by default (`ELASTIC_APM_CAPTURE_BODY=off`). APM and RUM send to the separate `dataobs-poc` stack, and the overlay is optional.
- The Elastic Fleet enrollment token and APM secret token in `.env.example` are local demo values for the optional overlay. Do not reuse them anywhere real.

## Reviews

Company reviews are first-party and anonymous. Aggregates and text stay hidden until `REVIEW_MIN_COUNT` (5) visible reviews exist. Per-user daily limits apply (`REVIEW_MAX_PER_DAY`, `REVIEW_MAX_REPORTS_PER_DAY`), and a reporter must have an account at least `REVIEW_REPORTER_MIN_AGE_DAYS` (7) old. Contact details in review text are detected and redacted by `services/api/app/services/pii.py`. See [`company-profiles.md`](company-profiles.md).

## Browser extension tokens

The extension uses a scoped `skx_` token, not a JWT. Only the SHA-256 hash is stored. Tokens expire after 30 days, can be revoked, and a revoked or unknown token gets 401 on every `/extension` route. Pairing attempts are limited to 5 failures a minute per client IP. The extension fills forms and you submit them yourself: nothing is applied for you. See [`browser-extension.md`](browser-extension.md).

## Network and abuse controls

- **CORS** allows only `http://localhost:3000` today (`services/api/app/main.py`). A deployed web origin needs a code change.
- **Rate limits:** the public routes (job search, freshness, companies, insights, reviews read, web discovery search) share a fixed one-minute window per client IP, `PUBLIC_RATE_LIMIT_PER_MINUTE` (120 by default). Counters use Redis and fall back to process memory. `TRUST_PROXY_HEADERS` is false by default and should be enabled only behind a proxy you control.
- **Outbound fetches** for company logos only accept public (global) addresses (`services/api/app/services/logo_fetch.py`). Own board discovery reads company pages with robots.txt obeyed and a 512 KB cap, and it identifies itself as `SkillRadar-ingest/1.0`.
- **Web search budgets** (per user per day, cooldown, global daily and monthly) fail closed when Redis is unavailable.
- **Brave results** are shown once and never stored, because Brave's terms forbid it. **SearXNG** is dev only, needs an explicit flag and is refused when `APP_ENV=production`.

## Sources and compliance

- Jobs come from public ATS boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable) that expose public job APIs by design.
- **No scraping of LinkedIn, Indeed or Glassdoor.** Adzuna is disabled: its code exists but runs only when `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` are set, and `.env.example` leaves them empty.
- The ATS providers' own terms pages have not been reviewed yet. Review them before any commercial launch ([`roadmap.md`](roadmap.md)).
- Free job feeds researched but not built are listed in [`job-source-strategy.md`](job-source-strategy.md).

## Secrets

- Keys go in `.env` only (it is gitignored). `.env.example` holds placeholders and public local demo values.
- The Supabase publishable (anon) key in `.env.example` is the public local-dev key, not a secret. `EXPO_PUBLIC_*` and `NEXT_PUBLIC_*` values are bundled into clients, so never put a secret in them.
- The demo logins and `DEMO_USER_PASSWORD` are local only. The bootstrap refuses to run unless `APP_ENV=local` and the Supabase URL is a local host.
- Never paste a key into chat, code, logs or issues.

## Licence and third-party software

The repository is proprietary and `UNLICENSED`. Copyright is held by KJC InfoTech Limited and no licence is granted to anyone else (`LICENSE`, `NOTICE`). Third-party components keep their own licences, listed in `THIRD_PARTY_LICENSES.md` (`make licenses` regenerates it and `make licenses-check` fails when it is out of date).

## Known gaps

- No account or data deletion flow beyond deleting a resume.
- No audit log of role grants, searches or data access.
- No tenant model: recruiters share one candidate index.
- No recruiter vetting.
- No rate limit on authenticated, non-public routes other than the extension pairing limit.
- Elasticsearch runs with security disabled in the local Compose file. Do not expose it beyond your machine.
- Postgres uses the demo credentials in `docker-compose.yml`. Change them before any shared host.
- No encryption at rest is configured by the repository. It depends on the host disk.
- No production deployment, backup or incident process exists yet ([`operations.md`](operations.md)).

These gaps are consistent with the stage: local development and friends-beta preparation, with recruiter search on synthetic data only.
