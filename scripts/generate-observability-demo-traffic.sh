#!/usr/bin/env bash
set -euo pipefail

API_URL="${API_URL:-http://localhost:8000}"
WEB_URL="${WEB_URL:-http://localhost:3000}"
KIBANA_URL="${KIBANA_URL:-http://localhost:5601}"
TMP_DIR="${TMPDIR:-/tmp}/skillradar-demo-traffic"
RESUME_FILE="$TMP_DIR/sample-resume.txt"
# Admin-only routes (ingestion, APM) need an admin bearer token: export ADMIN_TOKEN=<jwt>.
ADMIN_TOKEN="${ADMIN_TOKEN:-}"
ADMIN_AUTH=()
if [[ -n "$ADMIN_TOKEN" ]]; then
  ADMIN_AUTH=(-H "Authorization: Bearer $ADMIN_TOKEN")
fi

mkdir -p "$TMP_DIR"

call() {
  local method="$1"
  local path="$2"
  shift 2
  echo "\n>>> ${method} ${API_URL}${path}"
  curl --fail --show-error --silent --request "$method" "$API_URL$path" ${ADMIN_AUTH[@]+"${ADMIN_AUTH[@]}"} "$@"
  echo
}

json_post() {
  local path="$1"
  local payload="$2"
  call POST "$path" -H "Content-Type: application/json" --data "$payload"
}

echo "Generating SkillRadar observability demo traffic against ${API_URL}"

call GET "/health"
if [[ -z "$ADMIN_TOKEN" ]]; then
  echo "ADMIN_TOKEN not set: seeding via 'docker compose exec' and skipping admin-only routes (APM status, ingestion runs)."
  docker compose exec -T api python -m app.scripts.seed
else
  call GET "/observability/apm/status"
  call POST "/seed"
fi

if [[ -n "$ADMIN_TOKEN" ]]; then json_post "/ingestion/runs" '{"source":"global_banks_watchlist","config":{"provider":"global_banks_watchlist","mode":"mock","limit":10}}'; fi
if [[ -n "$ADMIN_TOKEN" ]]; then json_post "/ingestion/runs" '{"source":"mock_linkedin","config":{"provider":"mock_linkedin","mode":"mock","limit":10}}'; fi
if [[ -n "$ADMIN_TOKEN" ]]; then json_post "/ingestion/runs" '{"source":"mock_indeed","config":{"provider":"mock_indeed","mode":"mock","limit":10}}'; fi

call GET "/jobs?skill=Kubernetes"
call GET "/jobs?skill=Java"
call GET "/jobs?keyword=Elasticsearch"
call GET "/jobs?remote_policy=remote"
call GET "/dashboard/stats"

cat > "$RESUME_FILE" <<'RESUME'
Senior Platform Engineer with Kubernetes, Java, Python, AWS, Terraform, Elasticsearch, observability, Kafka, and SQL experience. Interested in platform engineering and search reliability roles.
RESUME

resume_response=$(curl --fail --show-error --silent --request POST "$API_URL/resume/analyse" -F "file=@${RESUME_FILE};type=text/plain")
echo "\n>>> POST ${API_URL}/resume/analyse"
echo "$resume_response"
profile_id=$(python -c 'import json,sys; print(json.load(sys.stdin)["profile"]["id"])' <<< "$resume_response")

json_post "/recommendations/jobs" "{\"resume_profile_id\":${profile_id},\"limit\":10}"
if [[ -n "$ADMIN_TOKEN" ]]; then call GET "/ingestion/runs"; fi

echo "\nDemo traffic complete. Check:"
echo "- Kibana APM Services: ${KIBANA_URL}/app/apm/services"
echo "- Kibana Discover: ${KIBANA_URL}/app/discover"
echo "- SkillRadar dashboard: ${WEB_URL}/dashboard"
echo "- SkillRadar ingestion page: ${WEB_URL}/ingestion"
