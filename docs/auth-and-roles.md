# Authentication and roles
SkillRadar uses Supabase Auth (free, local via the Supabase CLI, hosted free tier later) for sign-in. The FastAPI service only verifies tokens. Roles live in the API `users` table.
## Flow
```text
Web / Mobile --email+password--> Supabase Auth (localhost:54321) --> access token (JWT)
Web / Mobile --Authorization: Bearer <token>--> FastAPI
FastAPI: verify signature, exp, aud (and iss if set) -> sub = user id
FastAPI: POST /me once (register role) -> users row; later calls load the role from users
```
## Token verification
- `SUPABASE_JWKS_URL` set: the API verifies asymmetric tokens (ES256, RS256, EdDSA) with keys fetched from that URL (cached). The JWKS wins when both are set. Current Supabase CLI versions sign with asymmetric keys, so Docker Compose sets the JWKS URL to `http://host.docker.internal:54321/auth/v1/.well-known/jwks.json`.
- Only `SUPABASE_JWT_SECRET` set: HS256 with that secret (older CLI/projects).
- Neither set: every protected route returns 401.
- `exp` and `sub` are required, `sub` must be a UUID, `aud` must equal `SUPABASE_JWT_AUDIENCE` (`authenticated`), `iss` is checked only when `SUPABASE_JWT_ISSUER` is set. Algorithm `none` is rejected.
- The role is never read from the token (`user_metadata` is user-editable).
## Roles
| Role | How it is assigned | Can do |
|---|---|---|
| `job_seeker` | `POST /me` with `role=job_seeker` | Upload resumes, get recommendations, match explanations, application tracker, job alerts, notifications (see [`job-seeker-flow.md`](job-seeker-flow.md)) |
| `recruiter` | `POST /me` with `role=recruiter`, only when `ALLOW_RECRUITER_SELF_SIGNUP=true`, or granted by an admin | Use `/people-search/*` and saved searches (see [`recruiter-search.md`](recruiter-search.md)) |
| `admin` | Never self-assigned. Granted by an admin (`POST /admin/users/{id}/role`) or `make grant-role` | Ingestion, job seeding, sources, APM routes, role grants |
`POST /me` accepts only `job_seeker` or `recruiter`; `admin` is rejected. After registration the role changes only through an admin grant.
### Granting a role
```bash
make grant-role USER_ID=<supabase-user-uuid> ROLE=admin     # or recruiter / job_seeker
```
The target must already have registered (`POST /me`, which happens at first sign-in). The command runs `python -m app.scripts.grant_role` inside the `api` container. An existing admin can instead call `POST /admin/users/{id}/role` with `{"role": "..."}`. The first admin is created by `make up` (demo admin) or with `make grant-role`.
## Demo accounts
`make up` (or `make bootstrap-demo`) creates three local demo logins so every role can be tried without signing up:

| Role | Email (setting) | Notes |
|---|---|---|
| `admin` | `demo.admin@example.com` (`DEMO_ADMIN_EMAIL`) | Reaches `/admin/*` |
| `job_seeker` | `demo.seeker@example.com` (`DEMO_SEEKER_EMAIL`) | Gets a synthetic resume (`Alex Example (synthetic demo profile)`, parser `demo-bootstrap`) and agent preferences, only when the account has none |
| `recruiter` | `demo.recruiter@example.com` (`DEMO_RECRUITER_EMAIL`) | Reaches `/people-search/*` |

The shared password is `DEMO_USER_PASSWORD` (default `DemoPass123!`). It is a **local-only demo credential**: never reuse it, and never set it on a hosted deployment.

How it works: the bootstrap calls the public Supabase endpoints (`POST /auth/v1/signup`, then `POST /auth/v1/token?grant_type=password` for an existing user) with the publishable key, so no service-role secret is needed. It then writes the `users` row and role directly in Postgres. Statuses are `created`, `existing`, `repaired` (missing row or wrong role fixed) and `password_differs` (left unchanged). Output holds emails, roles and statuses only.

Safety rules:
- It runs only as a CLI inside the API container (`python -m app.scripts.bootstrap_demo`). There is no HTTP route, so it cannot be enabled on a deployed API.
- It refuses to start (exit code 2, nothing written) unless `APP_ENV=local`, `SUPABASE_URL` points at `localhost`, `127.0.0.1`, `::1` or `host.docker.internal`, and the password has at least 8 characters.
- `ALLOW_RECRUITER_SELF_SIGNUP` is never read or changed; self-signup stays off. The demo recruiter role is written by the script, as `make grant-role` would.
- An existing resume or agent preferences row is never overwritten, and an existing Supabase password is never reset.
- `scripts/smoke_demo_users.py` signs in as each user and checks `/me` plus one allowed and one forbidden route per role. It never prints tokens or the password.

## Extension tokens
The browser extension uses a scoped `skx_` token, not a JWT. `POST /extension/revoke` (token auth) revokes the caller's own token; job seekers can also list and revoke tokens with `GET` and `DELETE /agent/extension/tokens`. A revoked token gets 401 on every `/extension` route. See [`browser-extension.md`](browser-extension.md).

## Self-signup gate
`ALLOW_RECRUITER_SELF_SIGNUP` defaults to `false` in code and in `.env.example` (Phase 2 changed the example from `true`). When false, `POST /me` with `recruiter` returns 403 `recruiter_signup_disabled`, and the web and mobile signup forms hide the recruiter option (`NEXT_PUBLIC_ALLOW_RECRUITER_SIGNUP` and `EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP`, which must match). To try recruiter features locally, either set all three to `true` or sign up as a job seeker and run `make grant-role`. There is no recruiter vetting.
## Isolation rules
- `resume_profiles.owner_user_id` stores the owner. A resume that is not the caller's returns 404, never 403, so ids cannot be probed.
- Resumes created before auth existed have no owner and are not reachable.
- Application tracker rows, job alerts, notifications and saved searches are owned by `user_id`. Another user's id returns 404, never 403.
- Resume text is not logged. Logs hold hashed ids and counts only.
## Route protection
| Route | Requirement |
|---|---|
| `GET /me`, `POST /me` | Valid token (registration not needed) |
| `POST /resume/analyse`, `POST /recommendations/jobs` | Registered user (403 `registration_required` otherwise) |
| `GET /jobs/{id}/match`, `/applications*`, `/job-alerts*`, `/notifications*` | Role `job_seeker` (403 `insufficient_role`) |
| `/people-search/*` (query, capabilities) | Role `recruiter` (403 `insufficient_role`) |
| `/people-search/saved*` | Role `recruiter`; admin gets 403 |
| `POST /jobs`, `/jobs/{id}/classify`, `/seed`, `/sources*`, `/ingestion/*`, `/observability/apm/*`, `POST /admin/users/{id}/role` | Role `admin` |
| `POST /telemetry/events` | Any registered user |
| `/jobs`, `/companies`, `/dashboard/stats`, `/health` | Public |
## Local Supabase setup
Requires Docker and Node.
```bash
make supabase-up        # npx supabase@latest start, uses supabase/config.jsonc
make supabase-status    # prints API URL, publishable (anon) key, JWKS details
```
`supabase/config.jsonc` comes from `supabase init` of CLI 3.8.0 (newer CLI versions use JSONC, not `config.toml`). Ports: API 54321, DB 54322, Studio 54323, mail inbox 54324. Email signup is enabled and `enable_confirmations` is false, so local users can sign in at once.
Copy the printed publishable key into `NEXT_PUBLIC_SUPABASE_ANON_KEY` and `EXPO_PUBLIC_SUPABASE_ANON_KEY` in your `.env` if it differs from `.env.example`. These are public local demo keys, not secrets. Then `make dev` (web and API reach the CLI stack through `host.docker.internal`). For `make api` outside Docker set `SUPABASE_JWKS_URL=http://localhost:54321/auth/v1/.well-known/jwks.json`.
## Moving to the hosted free tier
1. Create a project at supabase.com and copy the project URL and publishable key.
2. Set `NEXT_PUBLIC_SUPABASE_URL`, `SUPABASE_INTERNAL_URL`, `EXPO_PUBLIC_SUPABASE_URL` to the project URL and the two anon-key variables to the publishable key.
3. Set `SUPABASE_JWKS_URL` to `https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json` and `SUPABASE_JWT_ISSUER` to `https://<project-ref>.supabase.co/auth/v1`.
4. Turn email confirmation on, set the site URL and redirect URLs in the dashboard, and set `ALLOW_RECRUITER_SELF_SIGNUP=false`.
## Known gaps
- No tenant model: recruiters share one candidate index and one set of rules, and there is no organisation boundary.
- No audit log of role grants, searches or data access.
- Rate limiting covers the public routes (per client IP) and extension pairing only. Authenticated routes are not limited.
- No recruiter vetting, and no account or data deletion flow.
- The demo scripts seed through `make seed` (the seed script inside the API container). Admin-only routes called by `scripts/generate-observability-demo-traffic.sh` and `scripts/check-apm-data.sh` need `ADMIN_TOKEN=<jwt>` (grant the role with `make grant-role`); `scripts/smoke-test.sh` runs the telemetry checks only when `API_TOKEN=<jwt>` is set.
- The JWKS path is covered by code review only; tests exercise HS256.
