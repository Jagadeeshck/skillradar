# Semantic and hybrid job search

Phase 6 replaces keyword-only job search for natural-language queries. `GET /jobs/search` combines BM25 and vector (kNN) retrieval, and `GET /jobs/fit` ranks jobs against the signed-in user's resume. Everything falls back to keyword search when the embedding model, the vectors or Elasticsearch are missing. `GET /jobs` (the structured filter form) is unchanged.

## Architecture

```
query text --> parse_query (rules) --> filters + residual text
                                         |
              +--------------------------+--------------------------+
              | BM25 request (bool: multi_match + filters)           | kNN request (embedding of residual text + same filters)
              +--------------------------+--------------------------+
                                         v
                       client-side reciprocal rank fusion (k=60, window 100)
                                         v
                  hydrate from Postgres by id (one IN query, ES order kept)
```

- **Filter parsing** (`app/services/hybrid_search.py`, deterministic, no model): `remote`/`hybrid`/`onsite`, `contract`/`permanent`/`freelance`/`part-time`/`internship`, a salary such as `over 70k`, `£70,000` or `paying 70k+`, and a country or city from `app/services/regions.py`. The words that carry a filter are removed and the rest is the semantic text, so `remote Kubernetes roles in Berlin paying over 70k` becomes `work_mode=remote`, `city=Berlin`, `min_salary=70000` and the text `Kubernetes roles`. Ambiguous place names (Reading, Bath, Nice, Cork) only count after `in` or `near`. Skills from the classifier taxonomy and a role family hint are returned in `parsed_filters` but only boost the keyword leg; they never exclude jobs. Explicit request parameters (`country`, `work_mode`, `min_salary`) win over parsed ones.
- **Both legs use the same filters.** Because RRF is done in Python, the Elasticsearch requests are plain `bool` and `knn` searches.
- **Response**: `mode` is `hybrid` or `keyword`; when it is `keyword`, `reason` is one of `semantic_unavailable`, `semantic_failed`, `index_has_no_vectors`, `filters_only` or `search_unavailable`. Each item has `rank`, `match_type` (`both`, `keyword`, `semantic`) and `matched_filters`. The web jobs page shows a **Hybrid** or **Keyword only** chip and a "semantic match" badge. The mobile Jobs tab has the same search box.
- **Fit** (`app/services/semantic_profile.py`): the profile text is built only from skills, cleaned job titles, seniority and domains inferred from the skills' categories and target roles. The retrieval is a kNN leg on the profile vector plus a lexical leg on skills and titles, fused with RRF, then each candidate is re-scored with `matching.explain_match`. `app/data/role_adjacency.json` lists groups of related roles (devops, sre, platform and cloud engineer; backend and software engineer; data and analytics engineer; and more). A job whose title is in the same group as one of your titles, but is a different role, gets `is_adjacent` and a `adjacent: <your role>` reason and a small score boost (0.08). Each item has `fit` (0 to 1), `why`, and `missing` (skills). The response has `needs_resume: true` and no items when the user has no resume. Without an embedder the candidates come from a skill-overlap query and `mode` is `keyword`.

## Elasticsearch licence finding

The Compose stack runs Elasticsearch 9.6.0 with the default Basic licence (`xpack.security.enabled=false`, no trial). Elastic's subscriptions matrix lists "Retrievers: Standard, kNN, pinned, rescorer" separately from "Retrievers: linear, rule, RRF, text similarity re-ranker" and "Reciprocal Rank Fusion (RRF) for hybrid search". Decision: client-side RRF used because the RRF/linear retrievers are listed under a higher subscription tier than Basic; not verified on a live cluster. The two requests (`bool` and `knn`) are both Basic features. If you later hold a licence that includes the RRF retriever, the fusion can move into Elasticsearch without changing the API.

## Index versioning and the reindex runbook

| Name | Purpose |
|---|---|
| `jobs-v1` | The old mapping, no vectors. Never deleted by SkillRadar. |
| `jobs-v2` | Same fields plus `embedding` (`dense_vector`, 384 dims, cosine, indexed). Excluded from `_source`. Only the vector is stored, never the text it came from. All writes (ingestion, create, classify, seed) go here. |
| `jobs` (alias) | Read alias. Searches use it when it exists and fall back to `jobs-v1` before the first swap. |

After merging, run these on the machine that runs the stack (this repository's tests never touch your Docker volumes):

```bash
docker compose exec api python -m app.scripts.reindex_jobs --dry-run   # counts only
docker compose exec api python -m app.scripts.reindex_jobs             # same as: make reindex-jobs
```

The command creates `jobs-v2` if needed, streams every job from Postgres (the source of truth) in batches (`--batch`, default 200), embeds and bulk-indexes them, refreshes the index and compares the document count with the Postgres job count. Only when the counts are equal and nothing failed does it move the `jobs` alias to `jobs-v2` with one `_aliases` call (removing it from `jobs-v1` when it is there). On a mismatch it exits with status 1 and leaves the alias alone. `--no-swap` builds `jobs-v2` and stops. The command is idempotent; run it again after fixing a failure. New jobs from ingestion are written to `jobs-v2` with vectors, so there is no second backfill. Until the first swap, searches still read `jobs-v1`.

## Embeddings and the Docker image

The model is `AI_EMBEDDING_MODEL` (default `BAAI/bge-small-en-v1.5`, 384 dimensions). The API image (`infra/docker/api.Dockerfile`) installs CPU-only PyTorch and `requirements-ai.txt`, so semantic mode works out of the box. The image is about 2.5 GB. The model (about 130 MB) downloads on first use into the `hf_models` volume (`HF_HOME=/models`), shared by the `api` and `worker` services, so rebuilds do not download it again. `sentence-transformers` is still optional for local runs outside Docker (`services/api/requirements-ai.txt`). `SEARCH_HYBRID_ENABLED=false` forces keyword-only, and the app also falls back to keyword search when the model cannot load. `match_use_embeddings` does not affect search. Settings: `SEARCH_HYBRID_ENABLED`, `SEARCH_EMBEDDING_DIM` (384, must match the model), `SEARCH_RRF_K` (60), `SEARCH_RRF_WINDOW` (100).

Job embedding text is the title, role family, top skills and the first 800 characters of the description with HTML removed.

## Privacy

- Seeker vectors are computed per request from skills, titles, seniority and domains. They are not stored. Names, emails, employers, free resume text and the file name are never embedded (`tests/test_semantic_profile.py` asserts this on the embedder inputs and the logs).
- Titles are only used when they read like a role (a role word such as engineer or analyst) and are cut at `at`, `-`, `,` and `(`, so a name or employer that a parser put into a title is dropped. This is a heuristic, not a guarantee.
- Query text is never logged. Logs hold the mode, the query length and the result count.
- Job documents contain no personal data.

## Evaluation

`python -m app.scripts.eval_search` prints nDCG@10 and recall@10 for keyword-only (a pure-Python BM25) and hybrid (the same BM25 plus cosine over embeddings plus RRF) on 60 synthetic jobs and 20 labelled queries (`tests/fixtures/relevance/`). The queries include synonyms (`site reliability engineer`, `pentest`), adjacent roles and natural-language filters. The labels use grade 2 for the target role family and 1 for a related one. Add `--model` to use the real embedding model.

Real model, `BAAI/bge-small-en-v1.5` (measured once, on a laptop CPU, with torch 2.2.2, sentence-transformers 3.0.1 and transformers 4.44.2 in a throwaway venv because newer sentence-transformers releases need a newer torch than this Intel Mac offers):

```
Embedder: BAAI/bge-small-en-v1.5; 60 jobs, 20 queries; metrics at k=10
query                                                 kw nDCG  hy nDCG  kw rec  hy rec
site reliability engineer                               0.506    0.469   0.400   0.300
container orchestration                                 0.269    0.748   0.100   0.500
build data pipelines                                    0.738    0.770   0.800   0.700
language models engineer                                0.785    0.855   0.500   0.600
user interface developer                                0.613    0.614   0.500   0.500
ranking and relevance                                   0.373    0.520   0.200   0.300
remote Kubernetes roles in Berlin paying over 70k       1.000    1.000   1.000   1.000
machine learning                                        0.623    0.832   0.400   0.600
ETL                                                     0.269    0.326   0.100   0.200
protect systems from attackers                          0.326    0.781   0.200   0.700
pentest                                                 0.000    0.628   0.000   0.400
mobile apps for iPhone                                  0.889    0.889   0.600   0.600
automated testing                                       0.494    0.983   0.333   1.000
business dashboards and reporting                       0.689    0.862   0.500   0.700
remote backend developer                                1.000    1.000   1.000   1.000
DevOps                                                  0.269    0.489   0.100   0.300
elasticsearch engineer hybrid London                    1.000    1.000   1.000   1.000
kafka streaming                                         0.573    0.779   0.300   0.500
React                                                   0.576    0.894   0.400   0.800
software engineer for APIs                              0.594    0.645   0.500   0.500
MEAN                                                    0.579    0.754   0.447   0.610
```

Deterministic concept embedder (a synonym table used by the tests; it validates the pipeline only and is **not** evidence of real-model quality). Mean nDCG@10 0.579 keyword vs 0.909 hybrid, recall@10 0.447 vs 0.752.

| Embedder | nDCG@10 keyword | nDCG@10 hybrid | recall@10 keyword | recall@10 hybrid |
|---|---|---|---|---|
| bge-small-en-v1.5 (real) | 0.579 | 0.754 | 0.447 | 0.610 |
| concept embedder (pipeline check) | 0.579 | 0.909 | 0.447 | 0.752 |

The fixtures are small, synthetic and written by the same people who wrote the code, so the numbers show direction, not production quality. In the real run hybrid is worse on `site reliability engineer` (0.506 to 0.469) and equal on a few queries.

## Limits

- The kNN leg has no minimum similarity, so a query with no real match still returns the nearest jobs. Those show a "semantic match" badge.
- Closed jobs may stay in the index until the next reindex; results are filtered to open jobs after loading them from Postgres, so a page can hold fewer items than `limit`.
- Role family and skills from the text are soft hints only.
- `jobs-v1` stays on disk after the swap. Delete it yourself when you no longer need it.
- Not verified on a live cluster: the mapping, the `knn` request, the `_aliases` swap and the licence behaviour. Tests use a fake client that records the requests.

See also: [`company-profiles.md`](company-profiles.md) for company data and reviews, and [`job-seeker-flow.md`](job-seeker-flow.md) for the generated profile that uses `fit_jobs`.

After `make up`, the demo job seeker (`demo.seeker@example.com`) has a synthetic resume and agent preferences, so `GET /jobs/fit`, `GET /profile/overview` and the skill graph return data without uploading a resume. The synthetic resume is created only when the account has none.
