# People Search POC Start Guide

This guide starts and validates the current **Phase 0 recruiter people-search POC** in SkillRadar.

The POC demonstrates the local API contract, Elasticsearch candidate mapping, include/exclude filters, Boolean logic, facets, geo and numeric filters, lexical search, and `search_after` pagination using synthetic candidate records.

It does **not** demonstrate 200 million profiles, production ingestion, tenant authorization, licensed LinkedIn data, production vector generation, or production latency targets. Those remain benchmark and delivery-roadmap work in [`people-search-platform.md`](people-search-platform.md).

## Prerequisites

Install:

- Docker Desktop or Docker Engine with Docker Compose;
- `curl`;
- Python 3 for response validation;
- Git.

From the repository root, confirm Docker is available:

```bash
docker compose version
python3 --version
curl --version
```

## Fastest start

Run:

```bash
make people-search-poc
```

This command runs `scripts/start-people-search-poc.sh`, which:

1. creates `.env` from `.env.example` when needed;
2. builds and starts the Docker Compose services;
3. waits for FastAPI and Elasticsearch;
4. verifies `GET /people-search/capabilities`;
5. verifies the `candidate-profiles-v1` index and `candidate-profiles` alias;
6. loads the synthetic candidate documents from `scripts/people-search-poc-candidates.ndjson` with `scripts/load-people-search-poc.sh` (the same loader `make up` uses);
7. runs a recruiter-style search through `POST /people-search/query` and validates hits and facet buckets, but only when `API_TOKEN` holds a recruiter token (the people-search routes require the `recruiter` role). Without it that step is skipped; `python3 scripts/smoke_demo_users.py` signs in as the demo recruiter from `make up` and runs the query for you.

When it completes successfully, open:

- API documentation: <http://localhost:8000/docs>
- API health: <http://localhost:8000/health>
- people-search capabilities: <http://localhost:8000/people-search/capabilities>
- Elasticsearch: <http://localhost:9201>

## Verify the index and alias

```bash
curl -s 'http://localhost:9201/_cat/indices/candidate-profiles-v1?v'
curl -s 'http://localhost:9201/_alias/candidate-profiles?pretty'
```

Expected result:

- the physical index is `candidate-profiles-v1`;
- the stable API read alias is `candidate-profiles`.

The local API creates both during application startup. Production deployments should use versioned read/write aliases and blue/green index promotion rather than treating `candidate-profiles-v1` as permanent.

## Inspect capabilities

```bash
curl -s 'http://localhost:8000/people-search/capabilities' | python3 -m json.tool
```

The response should list keyword, faceted, geo, and hybrid-vector search modes, `search_after` pagination, and supported include/exclude and text matching logic.

## Run a recruiter-style search

Search for UK candidates with Elasticsearch skills while excluding a company:

```bash
curl -s -X POST 'http://localhost:8000/people-search/query' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "elasticsearch platform",
    "skills": {
      "include": ["Elasticsearch"],
      "operator": "and",
      "match_mode": "exact"
    },
    "previous_companies": {
      "exclude": ["Example Staffing"],
      "operator": "or",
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
  }' | python3 -m json.tool
```

The response includes:

- `hits` with candidate summaries;
- `facets` such as skills, titles, companies, and locations;
- `total` and `total_relation`;
- `took_ms` and timeout state;
- `next_search_after` when another page may be available.

## Test geo-radius filtering

The synthetic POC records include geo points. Search within 50 miles of central London:

```bash
curl -s -X POST 'http://localhost:8000/people-search/query' \
  -H 'Content-Type: application/json' \
  -d '{
    "geo_radius": {
      "latitude": 51.5072,
      "longitude": -0.1276,
      "radius_miles": 50
    },
    "include_facets": true,
    "page_size": 10
  }' | python3 -m json.tool
```

## Test include/exclude and Boolean logic

Require both Elasticsearch and Kubernetes while excluding candidates currently at one company:

```bash
curl -s -X POST 'http://localhost:8000/people-search/query' \
  -H 'Content-Type: application/json' \
  -d '{
    "skills": {
      "include": ["Elasticsearch", "Kubernetes"],
      "operator": "and",
      "match_mode": "exact"
    },
    "current_companies": {
      "exclude": ["Example Search Co"],
      "operator": "or",
      "match_mode": "exact"
    },
    "include_facets": true
  }' | python3 -m json.tool
```

## Test pagination

The API uses a deterministic sort and `search_after`; it does not use deep `from`/`size` pagination.

1. Send a request with a small `page_size`.
2. Copy the returned `next_search_after` array.
3. Send the same request again with that array in `search_after`.

Example second-page request:

```bash
curl -s -X POST 'http://localhost:8000/people-search/query' \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "engineer",
    "page_size": 1,
    "search_after": [12.34, "2026-07-01T00:00:00Z", "candidate-poc-001"],
    "include_facets": false
  }' | python3 -m json.tool
```

Use the actual cursor returned by your first request; the values above only show the required shape.

## Hybrid-vector contract

The request contract accepts a 1,024-dimension `semantic_query_vector`. The POC seed data intentionally does not add fake embeddings because vector dimensions, model selection, content construction, and relevance evaluation must be treated as a measured enrichment pipeline.

To enable a meaningful hybrid POC, add:

1. a versioned embedding model;
2. deterministic profile text construction;
3. non-zero 1,024-dimension vectors for indexed profiles and queries;
4. a labelled relevance set;
5. lexical-only versus hybrid quality and latency measurements.

Do not use random embeddings to claim semantic-search quality.

## Stop and reset

Stop containers while retaining local volumes:

```bash
make down
```

Remove all containers and volumes for a clean rebuild:

```bash
docker compose down -v
make people-search-poc
```

## Troubleshooting

### Candidate alias is missing

Restart the API so the startup hook runs:

```bash
docker compose restart api
curl -s 'http://localhost:9201/_alias/candidate-profiles?pretty'
```

### API returns `503 Candidate search is temporarily unavailable`

Check:

```bash
docker compose logs api
docker compose logs elasticsearch
curl -s 'http://localhost:9201/_cluster/health?pretty'
```

Confirm the API container uses `ELASTICSEARCH_URL=http://elasticsearch:9201`. Host commands should use `http://localhost:9201`.

### Exact filters return no matches

The POC normalizes exact keyword values to lowercase using the `folded_keyword` normalizer. Confirm documents populated the denormalized fields used by the query, such as:

- `current_company_names`;
- `previous_company_names`;
- `current_title_names`;
- `previous_title_names`;
- `skill_names`;
- `country`, `state`, and `city`.

### Facets are empty

Confirm documents contain the corresponding root-level facet fields. Nested history alone is not used for common interactive facets.

## POC acceptance checklist

The Phase 0 POC is working when:

- [ ] API health returns `200`;
- [ ] `candidate-profiles-v1` exists;
- [ ] `candidate-profiles` resolves to the physical index;
- [ ] capabilities return the documented search modes;
- [ ] synthetic candidate documents are indexed without bulk errors;
- [ ] lexical queries return expected candidates;
- [ ] include/exclude and AND/OR filters behave correctly;
- [ ] geo and numeric filters work;
- [ ] facet buckets are returned;
- [ ] pagination returns a usable `next_search_after` cursor;
- [ ] no real candidate PII or restricted-source data is used.

Passing this checklist validates the application foundation only. Scale, relevance, availability, recovery, security, and compliance must be validated independently before production use.
