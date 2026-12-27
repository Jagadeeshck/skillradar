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

validate_capabilities() {
  local response="$1"
  "$PYTHON_BIN" -c 'import json,sys
payload=json.load(sys.stdin)
assert payload.get("index") == "candidate-profiles"
assert payload.get("pagination") == "search_after"
assert "faceted" in payload.get("search_modes", [])
assert "hybrid_vector" in payload.get("search_modes", [])' <<<"$response"
}

validate_bulk_response() {
  local response="$1"
  "$PYTHON_BIN" -c 'import json,sys
payload=json.load(sys.stdin)
assert payload.get("errors") is False
items=payload.get("items", [])
assert len(items) == 4
for item in items:
    result=item.get("index", {})
    assert 200 <= int(result.get("status", 0)) < 300' <<<"$response"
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

capabilities="$(curl -sS "$API_URL/people-search/capabilities")"
validate_capabilities "$capabilities"
printf 'PASS People-search capabilities are available\n'

wait_for_url "Candidate index" "$HOST_ELASTICSEARCH_URL/candidate-profiles-v1"
wait_for_url "Candidate alias" "$HOST_ELASTICSEARCH_URL/_alias/candidate-profiles"

bulk_response="$(curl -sS -X POST "$HOST_ELASTICSEARCH_URL/candidate-profiles-v1/_bulk?refresh=wait_for" \
  -H 'Content-Type: application/x-ndjson' \
  --data-binary @- <<'NDJSON'
{"index":{"_id":"candidate-poc-001"}}
{"candidate_id":"candidate-poc-001","tenant_id":"poc-tenant","display_name":"Asha Rao","headline":"Principal Search Architect","summary":"Designs large-scale Elasticsearch and Lucene platforms for recruiter and enterprise search.","search_text":"principal search architect elasticsearch lucene kubernetes relevance ranking faceted search","current_company":"Example Search Co","current_company_names":["Example Search Co"],"previous_company_names":["Amazon"],"current_title":"Principal Search Architect","current_title_names":["Principal Search Architect"],"previous_title_names":["Senior Elasticsearch Engineer"],"skills":["Elasticsearch","Lucene","Kubernetes","Python","Relevance Tuning"],"skill_names":["Elasticsearch","Lucene","Kubernetes","Python","Relevance Tuning"],"city":"London","state":"England","country":"UK","school_names":["University of Edinburgh"],"degree_names":["MSc Computer Science"],"industries":["Technology","Recruiting Software"],"certifications":["Elastic Certified Engineer"],"security_clearances":[],"employment_types":["Permanent"],"languages":["English"],"work_authorizations":["UK"],"work_modes":["Hybrid","Remote"],"seniority":["Principal"],"management_levels":["Individual Contributor"],"location":{"lat":51.5072,"lon":-0.1276},"total_years_experience":14,"years_at_current_company":3,"years_in_industry":14,"years_in_current_role":3,"profile_updated_at":"2026-07-01T00:00:00Z","source_updated_at":"2026-07-01T00:00:00Z"}
{"index":{"_id":"candidate-poc-002"}}
{"candidate_id":"candidate-poc-002","tenant_id":"poc-tenant","display_name":"Daniel Morgan","headline":"Senior SRE and Observability Engineer","summary":"Operates Elasticsearch, OpenSearch, Grafana and AWS platforms with strong SRE practices.","search_text":"senior sre observability engineer elasticsearch opensearch grafana aws terraform ansible","current_company":"Example Bank","current_company_names":["Example Bank"],"previous_company_names":["Accenture"],"current_title":"Senior SRE","current_title_names":["Senior SRE","Observability Engineer"],"previous_title_names":["DevOps Engineer"],"skills":["Elasticsearch","OpenSearch","Grafana","AWS","Terraform","Ansible","Kubernetes"],"skill_names":["Elasticsearch","OpenSearch","Grafana","AWS","Terraform","Ansible","Kubernetes"],"city":"Edinburgh","state":"Scotland","country":"UK","school_names":["Heriot-Watt University"],"degree_names":["BSc Information Systems"],"industries":["Financial Services","Technology"],"certifications":["AWS Solutions Architect"],"security_clearances":[],"employment_types":["Contract","Permanent"],"languages":["English"],"work_authorizations":["UK"],"work_modes":["Hybrid","Remote"],"seniority":["Senior"],"management_levels":["Individual Contributor"],"location":{"lat":55.9533,"lon":-3.1883},"total_years_experience":11,"years_at_current_company":4,"years_in_industry":11,"years_in_current_role":4,"profile_updated_at":"2026-07-02T00:00:00Z","source_updated_at":"2026-07-02T00:00:00Z"}
{"index":{"_id":"candidate-poc-003"}}
{"candidate_id":"candidate-poc-003","tenant_id":"poc-tenant","display_name":"Priya Shah","headline":"Staff Data Platform Engineer","summary":"Builds distributed data platforms with Spark, Kafka, Databricks and cloud-native infrastructure.","search_text":"staff data platform engineer spark kafka databricks python aws kubernetes","current_company":"Example Data Co","current_company_names":["Example Data Co"],"previous_company_names":["HSBC"],"current_title":"Staff Data Platform Engineer","current_title_names":["Staff Data Platform Engineer"],"previous_title_names":["Senior Data Engineer"],"skills":["Spark","Kafka","Databricks","Python","AWS","Kubernetes"],"skill_names":["Spark","Kafka","Databricks","Python","AWS","Kubernetes"],"city":"Manchester","state":"England","country":"UK","school_names":["University of Manchester"],"degree_names":["MSc Data Science"],"industries":["Data Platforms","Financial Services"],"certifications":["Databricks Data Engineer"],"security_clearances":[],"employment_types":["Permanent"],"languages":["English","Hindi"],"work_authorizations":["UK"],"work_modes":["Hybrid"],"seniority":["Staff"],"management_levels":["Individual Contributor"],"location":{"lat":53.4808,"lon":-2.2426},"total_years_experience":10,"years_at_current_company":2,"years_in_industry":10,"years_in_current_role":2,"profile_updated_at":"2026-07-03T00:00:00Z","source_updated_at":"2026-07-03T00:00:00Z"}
{"index":{"_id":"candidate-poc-004"}}
{"candidate_id":"candidate-poc-004","tenant_id":"poc-tenant","display_name":"Mateo Silva","headline":"Search Relevance Engineer","summary":"Develops multilingual search ranking, analyzers, synonyms and evaluation systems.","search_text":"search relevance engineer lucene solr analyzers synonyms ranking evaluation multilingual","current_company":"Example Commerce Co","current_company_names":["Example Commerce Co"],"previous_company_names":["Example Staffing"],"current_title":"Search Relevance Engineer","current_title_names":["Search Relevance Engineer"],"previous_title_names":["Search Engineer"],"skills":["Lucene","Solr","Python","Relevance Tuning","Information Retrieval"],"skill_names":["Lucene","Solr","Python","Relevance Tuning","Information Retrieval"],"city":"Berlin","state":"Berlin","country":"Germany","school_names":["Technical University of Berlin"],"degree_names":["MSc Computer Science"],"industries":["E-commerce","Technology"],"certifications":[],"security_clearances":[],"employment_types":["Permanent"],"languages":["English","Portuguese","German"],"work_authorizations":["EU"],"work_modes":["Remote","Hybrid"],"seniority":["Senior"],"management_levels":["Individual Contributor"],"location":{"lat":52.52,"lon":13.405},"total_years_experience":9,"years_at_current_company":2,"years_in_industry":9,"years_in_current_role":2,"profile_updated_at":"2026-07-04T00:00:00Z","source_updated_at":"2026-07-04T00:00:00Z"}
NDJSON
)"
validate_bulk_response "$bulk_response"
printf 'PASS Indexed four synthetic candidate profiles\n'

search_response="$(curl -sS -X POST "$API_URL/people-search/query" \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "elasticsearch",
    "skills": {
      "include": ["Elasticsearch"],
      "operator": "and",
      "match_mode": "exact"
    },
    "countries": {
      "include": ["UK"],
      "operator": "or",
      "match_mode": "exact"
    },
    "total_years_experience": {
      "minimum": 5,
      "maximum": 25
    },
    "include_facets": true,
    "facet_size": 10,
    "page_size": 10
  }')"
validate_search_response "$search_response"
printf 'PASS Recruiter query returned expected candidates and skill facets\n'

cat <<'EOF'

SkillRadar people-search POC PASS.

Open:
  API docs: http://localhost:8000/docs
  Capabilities: http://localhost:8000/people-search/capabilities
  Elasticsearch: http://localhost:9201

Detailed guide:
  docs/people-search-poc-start.md
EOF
