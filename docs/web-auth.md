# Web authentication (Supabase)

The web app signs users in with Supabase Auth (email + password) and sends the Supabase access token as `Authorization: Bearer` to the FastAPI service. The role (`job_seeker` or `recruiter`) is stored in the API `users` table, never read from the token.

## Environment

| Variable | Used by | Local value |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | browser | `http://localhost:54321` |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | browser, server | public local demo key from `supabase status` |
| `SUPABASE_INTERNAL_URL` | Next.js server inside Docker | `http://host.docker.internal:54321` |

The session cookie has a fixed name (`sb-skillradar-auth-token`) so the browser URL and the Docker-internal URL share one session.

## Behaviour

- `proxy.ts` (Next 16 name for middleware) refreshes session cookies and redirects anonymous users from `/resume`, `/profile`, `/ingestion`, `/recruiter` and `/complete-registration` to `/login?next=...`. `/jobs`, `/companies` and `/dashboard` stay public.
- Sidebar by role: job seekers see Dashboard, Jobs, Companies, Resume, Profile. Recruiters see Jobs, Companies, Profile and a disabled "Candidate search (coming soon)". Anonymous users see a Sign in link. Ingestion is shown to any signed-in user. `/resume` renders only for job seekers.
- Signup asks for a role and calls `POST /me` once a session exists. If the API answers 403 `recruiter_signup_disabled`, the form shows a clear message and sends the user to `/complete-registration`. A signed-in user whose `GET /me` returns 404 is routed to `/complete-registration`.

## Manual flow (not run in CI)

1. `make supabase-up` (Supabase CLI) and start the API with `ALLOW_RECRUITER_SELF_SIGNUP=true` for the recruiter case.
2. Open `/signup`, pick Job seeker, submit. If email confirmation is on, confirm, then sign in and finish at `/complete-registration`.
3. Open `/resume`, upload a synthetic resume, and check the parser, years of experience and skills shown.
4. Sign out, open `/resume`, and confirm the redirect to `/login`.
5. Sign up as Recruiter and confirm the sidebar shows the disabled candidate search item and `/resume` is blocked.
