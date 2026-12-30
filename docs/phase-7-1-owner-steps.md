# Phase 7.1 owner steps

These steps change your real stack, so you run them yourself. No agent runs `make reset-demo`, `docker compose down -v`, alembic or a backfill against your database. Everything below uses synthetic demo data and local-only demo logins. Do not paste passwords or tokens into issues or chat.

Time: about 45 minutes, plus the first ingestion run (20+ minutes, runs in the background).

## A. Back up first

```bash
mkdir -p ~/Desktop/ELK/skillradar-backups
TS=$(date +%Y%m%d-%H%M%S)
docker compose exec -T postgres pg_dump -U skillradar -Fc skillradar > ~/Desktop/ELK/skillradar-backups/skillradar-pre-phase7-1-$TS.dump
pg_restore --list ~/Desktop/ELK/skillradar-backups/skillradar-pre-phase7-1-$TS.dump | head -20
ls -lh ~/Desktop/ELK/skillradar-backups/skillradar-pre-phase7-1-$TS.dump
```

The dump must be larger than a few hundred KB and `pg_restore --list` must print table entries (`jobs`, `users`, `alembic_version`). If `pg_restore` is not installed on the host, run it inside the postgres container: `docker compose exec -T postgres pg_restore --list < <dump>`. Stop here if the check fails.

## B. Wipe (owner only)

```bash
make reset-demo                      # keeps Supabase data
RESET_SUPABASE=yes make reset-demo   # optional: also wipes local Supabase users
```

The script prints the Compose project name and its volumes, then asks you to type the project name. It then runs `docker compose down -v --remove-orphans`, which deletes the database, search index and model cache volumes. Without `RESET_SUPABASE=yes` the demo accounts survive in Supabase, and the second `bootstrap_demo` run will report `supabase=existing` for them even on a fresh database. Use `RESET_SUPABASE=yes` if you want to test true first-time account creation.

## C. Rebuild

```bash
make up
```

Expected output: `PASS` lines for docker, `.env`, network, API health and Elasticsearch, `Bringing the database schema to head`, the demo users step (`Demo users ready`), seeds, the `candidate index ready: True` line, a started ingestion run, then the banner `SkillRadar is up.` with the three demo logins. Exit code 0. `WARN` about Supabase means `make supabase-up` is needed. Recommendations and search stay empty until the first ingestion run produces jobs.

## D. Verify

Sign in to the web app once as `demo.seeker@example.com` (password `DEMO_USER_PASSWORD`, default in `.env.example`) and upload a synthetic resume on the Resume page, so `/jobs/fit` has something to rank. Wait until the dashboard shows live jobs. Then:

```bash
bash scripts/verify-phase-7-1-fresh-run.sh
# optional: also measure API cold start (restarts only the api service)
MEASURE_COLD_START=yes bash scripts/verify-phase-7-1-fresh-run.sh
```

It checks: the three demo logins and role guards, a second `bootstrap_demo` run reporting `existing` for all accounts, the Berlin Kubernetes search (`GET /jobs/search?q=remote Kubernetes roles in Berlin paying over 70k`, Berlin or Kubernetes jobs ranked above events jobs), `GET /jobs/fit`, `GET /jobs/{id}/match` on three live-source jobs, and API cold start. `WARN` lines mean not enough live jobs or no resume yet; wait or upload and rerun. Any `FAIL` exits 1. Send the output to the agent for the verification report. It contains no secrets.

## E. Expo Go on a real phone

1. Phone and Mac on the same Wi-Fi. Install Expo Go from the app store.
2. Find the Mac LAN IP: `ipconfig getifaddr en0`.
3. Create `apps/mobile/.env` (gitignored) from the `EXPO_PUBLIC_*` values in the root `.env.example`. Set `EXPO_PUBLIC_API_URL=http://<mac-lan-ip>:8000` (not `localhost`; the phone would look at itself) and `EXPO_PUBLIC_SUPABASE_URL=http://<mac-lan-ip>:54321`.
4. `make mobile` (same as `pnpm --filter @skillradar/mobile start`). Scan the QR code with the phone camera or Expo Go.
5. Sign in as `demo.seeker@example.com`. Expected: tabs for jobs, fit/profile and applications open without a red error screen; the job list loads live jobs; a job detail shows a match explanation. Note any screen that stays blank.
6. Push notifications are unavailable in this setup: they need an EAS project id (`EXPO_PUBLIC_EAS_PROJECT_ID`), and Expo Go does not register remote push on current SDKs. The app should show push as not configured, not crash.
7. If the phone cannot reach the API: check the macOS firewall, and that the API port 8000 is published on all interfaces.

## F. Restore if something goes wrong

```bash
make up    # recreates empty volumes and containers if they are gone
docker compose stop api worker
docker compose exec -T postgres dropdb -U skillradar --if-exists skillradar
docker compose exec -T postgres createdb -U skillradar skillradar
docker compose exec -T postgres pg_restore -U skillradar -d skillradar --no-owner < ~/Desktop/ELK/skillradar-backups/skillradar-pre-phase7-1-<timestamp>.dump
docker compose restart api worker
docker compose exec -T api python -m app.scripts.reindex_jobs   # rebuild the search index from the database
```

The Elasticsearch index is rebuilt from Postgres by `reindex_jobs`; it is not in the dump.

## G. Ollama (only if installed on the host)

```bash
ollama --version && make ollama-pull    # pulls qwen2.5:7b-instruct (about 5 GB); use OLLAMA_MODEL=llama3.2:3b on 8 GB machines
```

1. Set in `.env`: `AI_LLM_PROVIDER=ollama`, `OLLAMA_MODEL=<model>`, `AI_FALLBACK_PROVIDER=none` (nothing leaves your machine). Restart only the api: `docker compose up -d api`.
2. With the model present: parse a synthetic resume in the web app and confirm it succeeds and the profile fills in.
3. Model missing: `ollama rm <model>` (or set `OLLAMA_MODEL=does-not-exist`), parse again. Expected: the app falls back to the rule-based parser and shows a result, with no 500 error.
4. Ollama stopped: quit Ollama, parse again. Same expectation.
5. Report what happened for each case. `docs/ai-providers.md` describes the expected fallback order.

## H. Chrome extension on a real apply page (you click Submit)
The extension fills fields and never submits. This check needs a real Chrome and a signed-in stack, so it is yours to run. Use a throwaway or real job you are happy to look at; do not submit an application unless you mean to.
1. `pnpm --filter @skillradar/extension build` (or `make extension-build`). Output goes to `apps/extension/dist`.
2. In Chrome open `chrome://extensions`, switch on **Developer mode**, click **Load unpacked**, choose `apps/extension/dist`, and pin the icon.
3. Sign in to the web app as `demo.seeker@example.com`, open the Agent settings page, and create a pairing code (valid 120 seconds, single use). Click the extension icon, paste the code, press **Connect**. Expected: the popup shows connected.
4. Approve a pack for a job (Agent page), then open a real apply page on a supported board. Three that were fetched read-only on 2026-12-29 (jobs may have closed; pick a live one from the same boards):
   - Greenhouse: `https://job-boards.greenhouse.io/monzo/jobs/<id>` (the form is on the same page).
   - Lever: `https://jobs.lever.co/zopa/<id>/apply`.
   - Ashby: `https://jobs.ashbyhq.com/multiverse/<id>/application` (JavaScript-rendered; the static HTML has no form, so this is the case most likely to differ).
5. Click **Autofill** in the popup. Expected: first name, last name, email, phone and city fill on Greenhouse; full name, email, phone, current employer, city and links fill on Lever; the CV upload shows "attach manually" and stays empty; no page navigation happens and no form is submitted.
6. Check that sensitive questions (right to work, sponsorship, salary, equality monitoring) are either left empty or filled only from your approved answers. Note any field filled with the wrong value or any field that broke the page.
7. Review the page yourself and click the employer's Submit button only if you want to apply. Report per page: filled fields, fields missed, anything wrong.
