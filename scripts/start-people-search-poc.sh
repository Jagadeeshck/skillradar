#!/usr/bin/env bash
set -euo pipefail

API_URL="${API_URL:-http://localhost:8000}"
HOST_ELASTICSEARCH_URL="${HOST_ELASTICSEARCH_URL:-http://localhost:9201}"
PYTHON_BIN="${PYTHON_BIN:-}"
DATAOBS_NETWORK="${DATAOBS_NETWORK:-dataobs-poc}"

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

wait_for_url() {
  local name="$1"
  local url="$2"
  local max_attempts="${3:-60}"
  local attempt status

  printf 'Waiting for %s at %s ...\n' "$name" "$url"
  for attempt in $(seq 1 "$max_attempts"); do
    status="$(curl -sS -o /dev/null -w '%{http_code}' "$url" || true)"
    if [[ "$status" == "200" ]]; then
      printf 'PASS %s is reachable\n' "$name"
      return 0
    fi
    sleep 2
  done

  printf 'FAIL %s did not become ready\n' "$name" >&2
  return 1
}

validate_search_response() {
  local response="$1"
  "$PYTHON_BIN" -c 'import json,sys
payload=json.load(sys.stdin)
assert payload.get("timed_out") is False
assert int(payload.get("total", 0)) >= 2
hits=payload.get("hits", [])
assert len(hits) >= 2
ids={hit.get("candidate_id") for hit in hits}
assert "candidate-poc-001" in ids
assert "candidate-poc-002" in ids
facets=payload.get("facets", {})
assert "skills" in facets
assert any(bucket.get("key") == "elasticsearch" for bucket in facets["skills"])' <<<"$response"
}

printf 'Starting SkillRadar people-search POC...\n'

if [[ ! -f .env ]]; then
  cp .env.example .env
  printf 'PASS Created .env from .env.example\n'
else
  printf 'PASS .env already exists\n'
fi

if docker network inspect "$DATAOBS_NETWORK" >/dev/null 2>&1; then
  printf 'PASS Docker network %s already exists\n' "$DATAOBS_NETWORK"
else
  docker network create "$DATAOBS_NETWORK" >/dev/null
  printf 'PASS Created Docker network %s\n' "$DATAOBS_NETWORK"
fi

docker compose up -d --build
printf 'PASS Docker Compose services started\n'

wait_for_url "API health" "$API_URL/health"
wait_for_url "Elasticsearch" "$HOST_ELASTICSEARCH_URL"

HOST_ELASTICSEARCH_URL="$HOST_ELASTICSEARCH_URL" PYTHON_BIN="$PYTHON_BIN" bash "$(dirname "${BASH_SOURCE[0]}")/load-people-search-poc.sh"
# The people-search routes need a recruiter token (the demo recruiter from `make up`).
# scripts/smoke_demo_users.py signs in and checks them; here the query runs only when API_TOKEN is set.
if [[ -z "${API_TOKEN:-}" ]]; then
  printf 'SKIP Recruiter query (set API_TOKEN to a recruiter token, or run python3 scripts/smoke_demo_users.py)\n'
else
  search_response="$(curl -sS -X POST "$API_URL/people-search/query" \
    -H 'Content-Type: application/json' -H "Authorization: Bearer $API_TOKEN" \
    -d '{
      "query": "elasticsearch",
      "skills": {"include": ["Elasticsearch"], "operator": "and", "match_mode": "exact"},
      "countries": {"include": ["UK"], "operator": "or", "match_mode": "exact"},
      "total_years_experience": {"minimum": 5, "maximum": 25},
      "include_facets": true,
      "facet_size": 10,
      "page_size": 10
    }')"
  validate_search_response "$search_response"
  printf 'PASS Recruiter query returned expected candidates and skill facets\n'
fi

cat <<'EOF'

SkillRadar people-search POC PASS.

Open:
  API docs: http://localhost:8000/docs
  Elasticsearch: http://localhost:9201

Detailed guide:
  docs/people-search-poc-start.md
EOF
