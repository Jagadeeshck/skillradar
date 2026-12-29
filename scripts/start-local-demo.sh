#!/usr/bin/env bash
set -euo pipefail

API_URL="${API_URL:-http://localhost:8000}"
HOST_ELASTICSEARCH_URL="${HOST_ELASTICSEARCH_URL:-http://localhost:9201}"
DOCKER_ELASTICSEARCH_URL="${DOCKER_ELASTICSEARCH_URL:-http://elasticsearch:9201}"
PYTHON_BIN="${PYTHON_BIN:-}"

if [[ -z "$PYTHON_BIN" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  elif command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
  else
    echo "FAIL Python is required for JSON validation. Install python3 or set PYTHON_BIN." >&2
    exit 1
  fi
fi

FAILURES=0
LAST_BODY=""
LAST_STATUS=""

pass() {
  printf 'PASS %s\n' "$1"
}

fail() {
  printf 'FAIL %s\n' "$1" >&2
  if [[ -n "${2:-}" ]]; then
    printf '     %s\n' "$2" >&2
  fi
  FAILURES=$((FAILURES + 1))
}

request() {
  local method="$1"
  local url="$2"
  local tmp_body
  tmp_body="$(mktemp)"
  LAST_STATUS="$(curl -sS -o "$tmp_body" -w '%{http_code}' -X "$method" "$url" || true)"
  LAST_BODY="$(cat "$tmp_body")"
  rm -f "$tmp_body"
}

json_count() {
  "$PYTHON_BIN" -c 'import json,sys
try:
    data = json.load(sys.stdin)
except Exception:
    raise SystemExit(1)
print(len(data) if isinstance(data, list) else 0)' 2>/dev/null || {
    printf 'WARN Could not parse JSON count from response\n' >&2
    echo 0
  }
}

json_value() {
  local path="$1"
  "$PYTHON_BIN" -c 'import json,sys
path = sys.argv[1].split(".") if sys.argv[1] else []
try:
    data = json.load(sys.stdin)
    for item in path:
        data = data[int(item)] if isinstance(data, list) else data[item]
except Exception:
    raise SystemExit(1)
print(data)' "$path" 2>/dev/null || {
    printf 'WARN Could not parse JSON value for key %s from response\n' "$path" >&2
    true
  }
}

wait_for_url() {
  local name="$1"
  local url="$2"
  local max_attempts="${3:-60}"
  local attempt
  printf 'Waiting for %s at %s ...\n' "$name" "$url"
  for attempt in $(seq 1 "$max_attempts"); do
    request GET "$url"
    if [[ "$LAST_STATUS" == "200" ]]; then
      pass "$name is reachable"
      return 0
    fi
    sleep 2
  done
  fail "$name did not become ready" "last_status=$LAST_STATUS body=$LAST_BODY"
  return 1
}

check_docker_elasticsearch() {
  local url="$1"
  if docker compose exec -T api python - "$url" <<'PY_CHECK'
import sys
from urllib.request import urlopen

url = sys.argv[1]
with urlopen(url, timeout=5) as response:
    raise SystemExit(0 if response.status == 200 else 1)
PY_CHECK
  then
    pass "Docker/internal Elasticsearch is reachable at $url"
  else
    fail "Docker/internal Elasticsearch is reachable" "url=$url"
  fi
}

check_jobs() {
  request GET "$API_URL/jobs"
  local count
  count="$(json_count <<<"$LAST_BODY")"
  if [[ "$LAST_STATUS" == "200" && "$count" -gt 0 ]]; then
    pass "/jobs returned $count job(s)"
  else
    fail "/jobs returned jobs" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}

check_dashboard_stats() {
  request GET "$API_URL/dashboard/stats"
  local total_jobs open_jobs
  total_jobs="$(json_value total_jobs <<<"$LAST_BODY")"
  open_jobs="$(json_value open_jobs <<<"$LAST_BODY")"
  if [[ "$LAST_STATUS" == "200" && "$total_jobs" =~ ^[0-9]+$ && "$open_jobs" =~ ^[0-9]+$ && "$total_jobs" -gt 0 && "$open_jobs" -gt 0 ]]; then
    pass "/dashboard/stats reports total_jobs=$total_jobs and open_jobs=$open_jobs"
  else
    fail "/dashboard/stats reports seeded open jobs" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}

check_elasticsearch_indices() {
  # New writes go to jobs-v2; jobs-v1 may still exist from an older install until `make reindex-jobs` runs.
  request GET "$HOST_ELASTICSEARCH_URL/_cat/indices?v"
  if [[ "$LAST_STATUS" == "200" && ( "$LAST_BODY" == *"jobs-v2"* || "$LAST_BODY" == *"jobs-v1"* ) ]]; then
    pass "Elasticsearch jobs index is listed"
  else
    fail "Elasticsearch jobs index is listed" "status=$LAST_STATUS body=$LAST_BODY"
  fi
  request GET "$HOST_ELASTICSEARCH_URL/jobs-v2/_search?pretty"
  if [[ "$LAST_STATUS" != "200" ]]; then
    request GET "$HOST_ELASTICSEARCH_URL/jobs-v1/_search?pretty"
  fi
  if [[ "$LAST_STATUS" == "200" && "$LAST_BODY" == *'"hits"'* ]]; then
    pass "Elasticsearch jobs search returned hits payload"
  else
    fail "Elasticsearch jobs search" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}
printf 'Starting SkillRadar local demo...\n'

if [[ ! -f .env ]]; then
  cp .env.example .env
  pass "Created .env from .env.example"
else
  pass ".env already exists"
fi

DATAOBS_NETWORK="${DATAOBS_NETWORK:-dataobs-poc}"
if ! docker network inspect "$DATAOBS_NETWORK" >/dev/null 2>&1; then
  docker network create "$DATAOBS_NETWORK" >/dev/null
  printf 'PASS Created Docker network %s\n' "$DATAOBS_NETWORK"
fi
docker compose up -d --build
pass "Docker Compose services started"

wait_for_url "API health" "$API_URL/health" "${API_WAIT_ATTEMPTS:-90}"
wait_for_url "Elasticsearch" "$HOST_ELASTICSEARCH_URL"
check_docker_elasticsearch "$DOCKER_ELASTICSEARCH_URL"

# POST /seed is admin-only, so seed with the in-container script (same as `make seed`).
if seed_output="$(docker compose exec -T api python -m app.scripts.seed 2>&1)"; then
  pass "Seeded sample jobs ($seed_output)"
else
  fail "Seed sample jobs" "output=$seed_output"
fi

check_jobs
check_dashboard_stats
check_elasticsearch_indices

if [[ "$FAILURES" -gt 0 ]]; then
  printf '\nSkillRadar local demo FAILED with %s check(s) failing.\n' "$FAILURES" >&2
  exit 1
fi

cat <<'EOF_URLS'

SkillRadar local demo PASS.

Final URLs:
  Web: http://localhost:3000
  API docs: http://localhost:8000/docs
  Elasticsearch: http://localhost:9201
EOF_URLS
