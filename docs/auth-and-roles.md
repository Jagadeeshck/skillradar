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
| `job_seeker` | `POST /me` with `role=job_seeker` | Upload resumes, get recommendations for their own resumes |
| `recruiter` | `POST /me` with `role=recruiter`, only when `ALLOW_RECRUITER_SELF_SIGNUP=true` | Use `/people-search/*` |
The role cannot be changed through the API.
## Self-signup gate
`ALLOW_RECRUITER_SELF_SIGNUP` defaults to `false` in code. `.env.example` sets `true` for local development only. When false, `POST /me` with `recruiter` returns 403 `recruiter_signup_disabled`. There is no recruiter vetting yet (Phase 2).
## Isolation rules
- `resume_profiles.owner_user_id` stores the owner. A resume that is not the caller's returns 404, never 403, so ids cannot be probed.
- Resumes created before auth existed have no owner and are not reachable.
- Resume text is not logged. Logs hold hashed ids and counts only.
## Route protection
| Route | Requirement |
|---|---|
| `GET /me`, `POST /me` | Valid token (registration not needed) |
| `POST /resume/analyse`, `POST /recommendations/jobs` | Registered user (403 `registration_required` otherwise) |
| `/people-search/*` | Role `recruiter` (403 `insufficient_role`) |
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
- Admin-only routes: `POST /jobs`, `/jobs/{id}/classify`, `/seed`, `/sources*`, `/ingestion/*`, `/observability/apm/*` and `POST /admin/users/{id}/role`. `POST /telemetry/events` needs any registered user and stamps events with a hashed user id. Recruiter and admin roles are granted by an admin or with `make grant-role USER_ID=<uuid> ROLE=admin`; self-signup can only yield `job_seeker` (or `recruiter` when `ALLOW_RECRUITER_SELF_SIGNUP=true`).
- No recruiter vetting, no tenant model, no audit log, no account or data deletion flow.
- The JWKS path is covered by code review only; tests exercise HS256.
