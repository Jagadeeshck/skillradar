#!/usr/bin/env bash
# Loads the four synthetic people-search candidates (scripts/people-search-poc-candidates.ndjson).
# Used by `make up` and scripts/start-people-search-poc.sh. Safe to run repeatedly (documents are keyed by id).
set -euo pipefail
HOST_ELASTICSEARCH_URL="${HOST_ELASTICSEARCH_URL:-http://localhost:9201}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
NDJSON_FILE="${NDJSON_FILE:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/people-search-poc-candidates.ndjson}"
EXPECTED_DOCS="${EXPECTED_DOCS:-4}"
wait_for_url() {
  local name="$1" url="$2" max_attempts="${3:-60}" attempt status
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
validate_bulk_response() {
  "$PYTHON_BIN" -c 'import json,sys
expected=int(sys.argv[1])
payload=json.load(sys.stdin)
assert payload.get("errors") is False
items=payload.get("items", [])
assert len(items) == expected
for item in items:
    result=item.get("index", {})
    assert 200 <= int(result.get("status", 0)) < 300' "$EXPECTED_DOCS"
}
[[ -f "$NDJSON_FILE" ]] || { printf 'FAIL %s not found\n' "$NDJSON_FILE" >&2; exit 1; }
wait_for_url "Elasticsearch" "$HOST_ELASTICSEARCH_URL"
wait_for_url "Candidate index" "$HOST_ELASTICSEARCH_URL/candidate-profiles-v1"
wait_for_url "Candidate alias" "$HOST_ELASTICSEARCH_URL/_alias/candidate-profiles"
bulk_response="$(curl -sS -X POST "$HOST_ELASTICSEARCH_URL/candidate-profiles-v1/_bulk?refresh=wait_for" \
  -H 'Content-Type: application/x-ndjson' \
  --data-binary @"$NDJSON_FILE")"
validate_bulk_response <<<"$bulk_response"
printf 'PASS Indexed %s synthetic candidate profiles\n' "$EXPECTED_DOCS"
