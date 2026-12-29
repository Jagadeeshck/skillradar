#!/usr/bin/env bash
# One-command local spin-up: stack, schema, Supabase, demo users, seed data, people-search candidates, first ingestion run.
# Safe to re-run. Honours COMPOSE_PROJECT_NAME, COMPOSE_FILE, API_URL, HOST_ELASTICSEARCH_URL, SUPABASE_URL.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
API_URL="${API_URL:-http://localhost:8000}"
WEB_URL="${WEB_URL:-http://localhost:3000}"
HOST_ELASTICSEARCH_URL="${HOST_ELASTICSEARCH_URL:-http://localhost:9201}"
SUPABASE_URL="${SUPABASE_URL:-http://127.0.0.1:54321}"
DATAOBS_NETWORK="${DATAOBS_NETWORK:-dataobs-poc}"
SKIP_SUPABASE_START="${SKIP_SUPABASE_START:-}"
SKIP_INGESTION="${SKIP_INGESTION:-}"
FAILURES=0
pass() { printf 'PASS %s\n' "$1"; }
warn() { printf 'WARN %s\n' "$1" >&2; }
fail() { printf 'FAIL %s\n' "$1" >&2; FAILURES=$((FAILURES + 1)); }
step() { printf '\n== %s\n' "$1"; }
# Local Supabase answers /auth/v1/health with 200, or 401 when the gateway wants an API key; either means it is running.
supabase_running() {
  local code
  code="$(curl -sS -o /dev/null -w '%{http_code}' -A 'SkillRadar-probe/1.0' "$SUPABASE_URL/auth/v1/health" 2>/dev/null || true)"
  [[ "$code" == "200" || "$code" == "401" ]]
}
env_value() {
  local key="$1" default="$2" value=""
  value="$(grep -hE "^${key}=" .env.example .env 2>/dev/null | tail -1 | cut -d= -f2- || true)"
  printf '%s' "${value:-$default}"
}
wait_for_url() {
  local name="$1" url="$2" max_attempts="${3:-90}" attempt status
  printf 'Waiting for %s at %s ...\n' "$name" "$url"
  for attempt in $(seq 1 "$max_attempts"); do
    status="$(curl -sS -o /dev/null -w '%{http_code}' -A 'SkillRadar-probe/1.0' "$url" 2>/dev/null || true)"
    if [[ "$status" == "200" ]]; then pass "$name is reachable"; return 0; fi
    sleep 2
  done
  printf 'FAIL %s did not become ready\n' "$name" >&2
  return 1
}
step "Checking prerequisites"
command -v docker >/dev/null 2>&1 || { echo "FAIL docker is required" >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "FAIL the Docker daemon is not running" >&2; exit 1; }
command -v npx >/dev/null 2>&1 || { echo "FAIL node (npx) is required for the Supabase CLI" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "FAIL python3 is required" >&2; exit 1; }
pass "docker, node and python3 found"
if [[ ! -f .env ]]; then
  cp .env.example .env
  pass "Created .env from .env.example"
else
  pass ".env already exists (left unchanged)"
fi
if docker network inspect "$DATAOBS_NETWORK" >/dev/null 2>&1; then
  pass "Docker network $DATAOBS_NETWORK exists"
else
  docker network create "$DATAOBS_NETWORK" >/dev/null
  pass "Created Docker network $DATAOBS_NETWORK"
fi
step "Starting the Docker Compose stack"
docker compose up -d --build
wait_for_url "API health" "$API_URL/health"
wait_for_url "Elasticsearch" "$HOST_ELASTICSEARCH_URL"
step "Bringing the database schema to head"
docker compose exec -T api python -m app.scripts.db_migrate
step "Supabase (local auth)"
if supabase_running; then
  pass "Supabase is already running at $SUPABASE_URL (left as is)"
elif [[ -n "$SKIP_SUPABASE_START" ]]; then
  warn "Supabase is not reachable at $SUPABASE_URL and SKIP_SUPABASE_START is set"
else
  printf 'Starting Supabase (npx supabase@3.8.0 start) ...\n'
  npx --yes supabase@3.8.0 start
  pass "Supabase started"
fi
step "Demo users (local-only credentials)"
if docker compose exec -T api python -m app.scripts.bootstrap_demo; then
  pass "Demo users ready"
else
  fail "bootstrap_demo reported a problem (see above)"
fi
step "Seeding reference data and sample jobs"
docker compose exec -T api python -m app.scripts.seed_learning_resources
docker compose exec -T api python -m app.scripts.seed_company_boards
docker compose exec -T api python -m app.scripts.seed
# The API creates the candidate index at startup; if Elasticsearch was still booting then, create it now.
docker compose exec -T api python -c "from app.services.people_search import CandidateSearchService; print('candidate index ready:', CandidateSearchService().ensure_index())"
HOST_ELASTICSEARCH_URL="$HOST_ELASTICSEARCH_URL" bash scripts/load-people-search-poc.sh
if [[ -z "$SKIP_INGESTION" ]]; then
  step "Starting one real job-feed ingestion run in the background"
  docker compose exec -d api sh -c "python -c 'from app.workers.tasks import run_scheduled_ingestion; print(run_scheduled_ingestion())' > /tmp/ingestion-first-run.log 2>&1"
  pass "Ingestion started; follow it with: docker compose exec api tail -f /tmp/ingestion-first-run.log"
fi
step "Checks"
if supabase_running; then
  SUPABASE_URL="$SUPABASE_URL" API_URL="$API_URL" python3 scripts/smoke_demo_users.py || fail "demo user smoke test"
else
  warn "Supabase is not reachable, so the demo user smoke test was skipped"
fi
API_URL="$API_URL" HOST_ELASTICSEARCH_URL="$HOST_ELASTICSEARCH_URL" ./scripts/smoke-test.sh || fail "API/Elasticsearch smoke test"
ADMIN_EMAIL="$(env_value DEMO_ADMIN_EMAIL demo.admin@example.com)"
SEEKER_EMAIL="$(env_value DEMO_SEEKER_EMAIL demo.seeker@example.com)"
RECRUITER_EMAIL="$(env_value DEMO_RECRUITER_EMAIL demo.recruiter@example.com)"
cat <<EOT

SkillRadar is up.
  Note: search, fit and profile recommendations use live-source jobs only, so they stay empty until the first ingestion run finishes (20+ minutes).
  Web:            $WEB_URL
  API docs:       $API_URL/docs
  Elasticsearch:  $HOST_ELASTICSEARCH_URL
  Supabase:       $SUPABASE_URL (Studio http://127.0.0.1:54323)

Demo logins (LOCAL ONLY, password is DEMO_USER_PASSWORD from .env, default DemoPass123!):
  admin       $ADMIN_EMAIL
  job seeker  $SEEKER_EMAIL
  recruiter   $RECRUITER_EMAIL

Real jobs: the first ingestion run takes a few minutes and jobs appear while it runs.
Reset everything (asks you to type the project name): make reset-demo
EOT
if [[ "$FAILURES" -gt 0 ]]; then
  printf '\n%s step(s) reported problems; the stack is still running.\n' "$FAILURES" >&2
  exit 1
fi
