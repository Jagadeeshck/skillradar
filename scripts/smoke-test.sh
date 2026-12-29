#!/usr/bin/env bash
set -u -o pipefail

API_URL="${API_URL:-http://localhost:8000}"
HOST_ELASTICSEARCH_URL="${HOST_ELASTICSEARCH_URL:-${ES_URL:-http://localhost:9201}}"
REQUEST_ID="smoke-test-$(date +%s)"
# Optional bearer token for routes that need a signed-in user (telemetry).
API_TOKEN="${API_TOKEN:-}"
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
LAST_HEADERS=""

pass() {
  printf 'PASS %s\n' "$1"
}

fail() {
  printf 'FAIL %s\n' "$1"
  if [[ -n "${2:-}" ]]; then
    printf '     %s\n' "$2"
  fi
  FAILURES=$((FAILURES + 1))
}

request() {
  local method="$1"
  local url="$2"
  local body="${3:-}"
  local tmp_body tmp_headers
  tmp_body="$(mktemp)"
  tmp_headers="$(mktemp)"
  local auth_args=()
  if [[ -n "$API_TOKEN" ]]; then
    auth_args=(-H "Authorization: Bearer $API_TOKEN")
  fi
  if [[ -n "$body" ]]; then
    LAST_STATUS="$(curl -sS -o "$tmp_body" -D "$tmp_headers" -w '%{http_code}' -X "$method" -H 'Content-Type: application/json' -H "x-request-id: $REQUEST_ID" ${auth_args[@]+"${auth_args[@]}"} --data "$body" "$url" || true)"
  else
    LAST_STATUS="$(curl -sS -o "$tmp_body" -D "$tmp_headers" -w '%{http_code}' -X "$method" -H "x-request-id: $REQUEST_ID" ${auth_args[@]+"${auth_args[@]}"} "$url" || true)"
  fi
  LAST_BODY="$(cat "$tmp_body")"
  LAST_HEADERS="$(cat "$tmp_headers")"
  rm -f "$tmp_body" "$tmp_headers"
}

json_query() {
  "$PYTHON_BIN" -c 'import json,sys
path=sys.argv[1].split(".") if sys.argv[1] else []
data=json.load(sys.stdin)
for item in path:
    data=data[int(item)] if isinstance(data, list) else data[item]
print(data)' "$1" 2>/dev/null <<<"$LAST_BODY"
}

check_api_health() {
  request GET "$API_URL/health"
  if [[ "$LAST_STATUS" == "200" ]] && [[ "$(json_query status)" == "ok" ]]; then
    pass "API health returned ok"
  else
    fail "API health" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}

check_request_id_header() {
  request GET "$API_URL/health"
  if printf '%s\n' "$LAST_HEADERS" | tr -d '\r' | grep -qi "^x-request-id: $REQUEST_ID$"; then
    pass "x-request-id response header returned"
  else
    fail "x-request-id response header" "headers=$(printf '%s' "$LAST_HEADERS" | tr '\n' ' ')"
  fi
}

seed_jobs() {
  # POST /seed is admin-only, so seed with the in-container script (same as `make seed`).
  local output
  if output="$(docker compose exec -T api python -m app.scripts.seed 2>&1)"; then
    pass "Seeded sample jobs ($output)"
  else
    fail "Seed sample jobs" "output=$output"
  fi
}

check_jobs() {
  request GET "$API_URL/jobs"
  local count
  count="$("$PYTHON_BIN" -c 'import json,sys; print(len(json.load(sys.stdin)))' <<<"$LAST_BODY" 2>/dev/null || echo 0)"
  if [[ "$LAST_STATUS" == "200" ]] && [[ "$count" -gt 0 ]]; then
    pass "/jobs returned jobs"
  else
    fail "/jobs returned jobs" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}

check_dashboard_stats() {
  request GET "$API_URL/dashboard/stats"
  local total_jobs
  total_jobs="$(json_query total_jobs || echo 0)"
  if [[ "$LAST_STATUS" == "200" ]] && [[ "$total_jobs" =~ ^[0-9]+$ ]] && [[ "$total_jobs" -gt 0 ]]; then
    pass "/dashboard/stats total_jobs > 0"
  else
    fail "/dashboard/stats total_jobs > 0" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}

check_elasticsearch() {
  request GET "$HOST_ELASTICSEARCH_URL"
  if [[ "$LAST_STATUS" == "200" ]]; then
    pass "Elasticsearch reachable"
  else
    fail "Elasticsearch reachable" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}

check_jobs_index() {
  # After `make reindex-jobs` the alias `jobs` points at jobs-v2; before the swap jobs-v1 is still accepted.
  request GET "$HOST_ELASTICSEARCH_URL/jobs"
  if [[ "$LAST_STATUS" == "200" ]]; then
    pass "jobs alias exists"
    return
  fi
  request GET "$HOST_ELASTICSEARCH_URL/jobs-v2"
  if [[ "$LAST_STATUS" == "200" ]]; then
    pass "jobs-v2 index exists (alias swap pending: make reindex-jobs)"
    return
  fi
  request GET "$HOST_ELASTICSEARCH_URL/jobs-v1"
  if [[ "$LAST_STATUS" == "200" ]]; then
    pass "jobs-v1 index exists"
  else
    fail "jobs search index exists" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}
check_safe_telemetry() {
  if [[ -z "$API_TOKEN" ]]; then
    printf 'SKIP Safe frontend telemetry (telemetry requires a signed-in user; set API_TOKEN)\n'
    return
  fi
  local payload
  payload='{"event_name":"page.view","timestamp":"2026-06-02T00:00:00Z","session_id":"smoke-session-0001","page":"/smoke-test","attributes":{"smoke_test":true}}'
  request POST "$API_URL/telemetry/events" "$payload"
  if [[ "$LAST_STATUS" == "200" ]] && [[ "$(json_query status)" == "ok" ]]; then
    pass "Safe frontend telemetry accepted"
  else
    fail "Safe frontend telemetry accepted" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}

check_invalid_telemetry() {
  if [[ -z "$API_TOKEN" ]]; then
    printf 'SKIP Invalid frontend telemetry (set API_TOKEN)\n'
    return
  fi
  local payload
  payload='{"event_name":"resume.text.dump","timestamp":"2026-06-02T00:00:00Z","session_id":"smoke-session-0001","attributes":{}}'
  request POST "$API_URL/telemetry/events" "$payload"
  if [[ "$LAST_STATUS" == "422" ]]; then
    pass "Invalid frontend telemetry rejected with 422"
  else
    fail "Invalid frontend telemetry rejected with 422" "status=$LAST_STATUS body=$LAST_BODY"
  fi
}

printf 'SkillRadar local smoke test\nAPI_URL=%s\nHOST_ELASTICSEARCH_URL=%s\n\n' "$API_URL" "$HOST_ELASTICSEARCH_URL"
check_api_health
check_request_id_header
seed_jobs
check_jobs
check_dashboard_stats
check_elasticsearch
check_jobs_index
check_safe_telemetry
check_invalid_telemetry

if [[ "$FAILURES" -gt 0 ]]; then
  printf '\nSmoke test failed: %s check(s) failed.\n' "$FAILURES"
  exit 1
fi

printf '\nSmoke test passed.\n'
