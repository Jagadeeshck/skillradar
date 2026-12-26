#!/usr/bin/env bash
set -u -o pipefail

API_URL="${SKILLRADAR_API_URL:-http://localhost:8000}"
ES_URL="${DATAOBS_ELASTICSEARCH_URL:-http://localhost:9200}"
SERVICE_NAME="${ELASTIC_APM_SERVICE_NAME:-skillradar-api}"
TRANSACTION_NAME="skillradar.apm.test_transaction"
# The APM routes are admin-only: export ADMIN_TOKEN=<jwt> of a user with role admin.
ADMIN_TOKEN="${ADMIN_TOKEN:-}"
ES_AUTH_ARGS=()

if [[ -n "${ELASTIC_PASSWORD:-}" ]]; then
  ES_AUTH_ARGS=(-u "elastic:${ELASTIC_PASSWORD}")
fi

pass() { printf 'PASS %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; FAILED=1; }
info() { printf 'INFO %s\n' "$1"; }

FAILED=0

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    fail "Missing required command: $1"
    exit 1
  fi
}

api_call() {
  local method="$1"
  local path="$2"
  local auth_args=()
  if [[ -n "$ADMIN_TOKEN" ]]; then
    auth_args=(-H "Authorization: Bearer $ADMIN_TOKEN")
  fi
  curl -fsS -X "$method" ${auth_args[@]+"${auth_args[@]}"} "${API_URL}${path}" >/tmp/skillradar-apm-check-response.json
}

es_count() {
  local query="$1"
  local response count
  response=$(curl -fsS "${ES_AUTH_ARGS[@]}" \
    -H 'Content-Type: application/json' \
    "${ES_URL}/traces-apm*/_count" \
    -d "$query") || return 1
  count=$(python -c 'import json,sys; print(json.load(sys.stdin).get("count", 0))' <<<"$response") || return 1
  printf '%s' "$count"
}

require_command curl
require_command python

info "Checking SkillRadar API at ${API_URL}"
if [[ -z "$ADMIN_TOKEN" ]]; then
  fail "ADMIN_TOKEN is not set; the APM routes require an admin bearer token (see make grant-role)"
fi
if api_call GET /observability/apm/status; then
  pass "APM status endpoint responded"
  cat /tmp/skillradar-apm-check-response.json && printf '\n'
else
  fail "APM status endpoint failed"
fi

for run in 1 2 3 4 5; do
  if api_call POST /observability/apm/test-transaction; then
    pass "APM diagnostic transaction trigger ${run}/5 responded"
  else
    fail "APM diagnostic transaction trigger ${run}/5 failed"
  fi
  sleep 0.2
done

api_call GET /jobs && pass "GET /jobs responded" || fail "GET /jobs failed"
api_call GET /dashboard/stats && pass "GET /dashboard/stats responded" || fail "GET /dashboard/stats failed"

info "Waiting briefly for APM intake to index trace documents"
sleep "${APM_INDEX_WAIT_SECONDS:-10}"

transaction_query=$(cat <<JSON
{
  "query": {
    "bool": {
      "filter": [
        {"term": {"service.name": "${SERVICE_NAME}"}},
        {"term": {"processor.event": "transaction"}},
        {"term": {"transaction.name": "${TRANSACTION_NAME}"}}
      ]
    }
  }
}
JSON
)

transaction_count=$(es_count "$transaction_query")
if [[ $? -eq 0 && "$transaction_count" -gt 0 ]]; then
  pass "Found ${transaction_count} '${TRANSACTION_NAME}' transaction document(s) in traces-apm*"
else
  fail "No '${TRANSACTION_NAME}' transaction documents found in traces-apm*"
fi

for span_name in redis.test_ping db.test_query elasticsearch.test_ping; do
  span_query=$(cat <<JSON
{
  "query": {
    "bool": {
      "filter": [
        {"term": {"service.name": "${SERVICE_NAME}"}},
        {"term": {"processor.event": "span"}},
        {"term": {"span.name": "${span_name}"}}
      ]
    }
  }
}
JSON
)
  span_count=$(es_count "$span_query")
  if [[ $? -eq 0 && "$span_count" -gt 0 ]]; then
    pass "Found ${span_count} '${span_name}' span document(s) in traces-apm*"
  else
    fail "No '${span_name}' span documents found in traces-apm*"
  fi
done

if [[ "$FAILED" -eq 0 ]]; then
  pass "APM data verification completed"
  exit 0
fi

fail "APM data verification failed"
exit 1
