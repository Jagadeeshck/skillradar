# Contributing and conventions

SkillRadar is proprietary software owned by KJC InfoTech Limited (`UNLICENSED`, see `LICENSE`). Contributions are by invitation. Submitting a change does not grant any licence to anyone else.

## Ground rules

- **Free first.** The product has no funding. Prefer free, local or self-hosted options. A paid service may be added only as an optional provider that is off until a key is set in `.env`.
- **British English** in documentation, comments and user-facing text (for example "normalise", "licence", "colour").
- **UK and Europe first** for data sources, currency and copy.
- **No scraping of LinkedIn, Indeed or Glassdoor.** Adzuna stays disabled. A new job source needs its terms read and recorded in [`job-source-strategy.md`](job-source-strategy.md) before code is written.
- **Resumes are PII.** Never log resume text, never put real resumes or real personal data in tests, fixtures, docs or screenshots. Use synthetic data. See [`security-and-privacy.md`](security-and-privacy.md).
- **Nothing is applied for the user.** The job seeker approves every application and submits it themselves.
- **Elasticsearch is the only vector database.** PostgreSQL holds relational data and has no pgvector. Do not add a vector column or extension.
- **Secrets live in `.env` only.** Never commit a key or paste one into code, logs, issues or chat. Client variables that start with `NEXT_PUBLIC_` or `EXPO_PUBLIC_` are public.
- **Supabase local auth** is the sign-in service. Roles live in the API `users` table, never in token metadata.

## Repository layout

| Path | What it holds |
|---|---|
| `services/api` | FastAPI app (`app/api` routers, `app/services`, `app/models`, `app/workers`, `app/scripts`), Alembic migrations, tests |
| `apps/web` | Next.js web app |
| `apps/mobile` | Expo (React Native) app |
| `apps/extension` | Chrome extension |
| `packages/shared` | Generated OpenAPI client and shared code |
| `infra` | Dockerfiles and SearXNG dev settings |
| `supabase` | Supabase CLI config |
| `scripts` | Spin-up, reset, smoke and check scripts |
| `docs` | This documentation. Start at [`README.md`](README.md). |

## Branches and commits

- Work on a branch, never directly on `main`. Open a pull request for review.
- Commit messages are short and conventional: `feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`, `ci:`. Scopes such as `feat(web):` are used when one app is touched.
- Say what was checked in the commit body when the change is documentation or tooling, for example "link check: 0 broken".
- Keep one topic per commit. Do not mix a refactor with a feature.
- Do not rewrite shared history, and do not commit `.env`, data dumps or build output.

## Code conventions

- **Python (API):** follow the surrounding style. Type hints on public functions. Routers stay thin and call `app/services`. Database access uses SQLAlchemy sessions from `get_db`. Use `require_role(...)` for protected routes and return 404, not 403, for another user's object.
- **Logging:** use the ECS JSON logger. Never put resume text, tokens or keys in a log line or a span. Log ids and counts.
- **TypeScript (web, mobile, shared):** strict mode, no `any` without a reason. Read `EXPO_PUBLIC_*` variables by literal name, because Expo only inlines literal reads.
- **API client:** after any API change run `make gen-api`. CI fails when `packages/shared` drifts from the OpenAPI export.
- **Defaults:** new optional features ship off by default and are documented in `.env.example`.

## Database changes

- Schema changes go through Alembic only. Migration files are numbered in order (`services/api/alembic/versions`, head `0022_resume_management`).
- Every migration needs a working downgrade. CI runs up, down and up again.
- Do not run a new migration against data you want to keep without a backup ([`operations.md`](operations.md)).
- Update [`data-model.md`](data-model.md) when tables or columns change.

## Tests

| Area | Command |
|---|---|
| Backend | `cd services/api && python -m pytest` (needs a Postgres test database, see [`testing.md`](testing.md)) |
| Types, all packages | `pnpm -r typecheck` |
| Web | `pnpm --filter skillradar-web test`, `lint`, `build` |
| Mobile, shared, extension | `pnpm --filter @skillradar/mobile test`, `@skillradar/shared test`, `@skillradar/extension test` |
| Docs links | `bash scripts/check-doc-links.sh` |

Add a test with each behaviour change. Tests use synthetic data, mocked HTTP transports and fake Elasticsearch and Redis clients, so they never need the network. CI (`.github/workflows/ci.yml`) runs all of the above. The weekly `link-check.yml` is the only workflow that uses the real network.

## Documentation conventions

- Keep the README short and put detail in `docs/`. Add every new page to [`README.md`](README.md) in this folder.
- Diagrams are Mermaid in fenced code blocks, one italic caption line under each. The full set lives in [`architecture.md`](architecture.md). If a diagram also appears in the root README, change both.
- Label anything that is not built as **planned** or **not implemented**. State only what the code does today, and check it against the code before writing it.
- Use relative links. Run `bash scripts/check-doc-links.sh` before you commit. It checks files, images and `#anchors`.
- Describe behaviour with the setting name (for example `INGESTION_INTERVAL_MINUTES`) so readers can find it in `.env.example`.
- Never include secrets, real emails, real names or real resume content. Demo addresses use `example.com`.

## Reviewing a change

A reviewer checks that:

1. The change does what the request says and nothing else.
2. Tests and type checks pass, and new behaviour has a test.
3. No secret or real personal data is added, and no resume text reaches a log.
4. Defaults stay free and local, and optional paid services stay off.
5. The documentation and `.env.example` match the code.
