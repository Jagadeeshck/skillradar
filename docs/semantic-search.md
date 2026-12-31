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
                       client-side weighted reciprocal rank fusion (k=20, window 100)
                                         v
                  hydrate from Postgres by id (one IN query, ES order kept)
```

- **Filter parsing** (`app/services/hybrid_search.py`, deterministic, no model): `remote`/`hybrid`/`onsite`, `contract`/`permanent`/`freelance`/`part-time`/`internship`, a salary such as `over 70k`, `£70,000` or `paying 70k+`, and a country or city from `app/services/regions.py`. The words that carry a filter are removed and the rest is the semantic text, so `remote Kubernetes roles in Berlin paying over 70k` becomes `work_mode=remote`, `city=Berlin`, `min_salary=70000` and the text `Kubernetes roles`. Ambiguous place names (Reading, Bath, Nice, Cork) only count after `in` or `near`. Skills from the classifier taxonomy and a role family hint are returned in `parsed_filters` but only boost the keyword leg; they never exclude jobs. Explicit request parameters (`country`, `work_mode`, `min_salary`) win over parsed ones.
- **Both legs use the same filters.** Because RRF is done in Python, the Elasticsearch requests are plain `bool` and `knn` searches.
- **Response**: `mode` is `hybrid` or `keyword`; when it is `keyword`, `reason` is one of `semantic_unavailable`, `semantic_failed`, `index_has_no_vectors`, `filters_only` or `search_unavailable`. Each item has `rank`, `match_type` (`both`, `keyword`, `semantic`) and `matched_filters`. The web jobs page shows a **Hybrid** or **Keyword only** chip and a "semantic match" badge. The mobile Jobs tab has the same search box.
- **Fit** (`app/services/semantic_profile.py`, scorer `app/services/context_ranker.py`): the profile text for the embedding is built only from skills, cleaned job titles, seniority and domains. Retrieval is a kNN leg on the profile vector plus a lexical leg on the core terms your roles evidence for your main role family and that family's job titles (never any-skill OR), fused with RRF, 200 candidates per leg. Without an embedder the candidates come from the family's job titles plus jobs sharing at least two skills with the resume (`mode` is `keyword`). Every candidate is scored by the context ranker (work history, level, must-have evidence; see [`matching-quality.md`](matching-quality.md)) and jobs under 50% are dropped. When `RERANKER_ENABLED` is set, a local cross-encoder blends into the top 30 (weight 0.2, never lifting a capped job) and the response has `reranked: true`; off by default (see matching-quality.md section 7). Each item has `fit` (0 to 1), `why` (facts from your work history), `why_not`, `components`, `level` (`strong`, `good`, `stretch`), `missing` (must-have skills with no evidence) and the unchanged `is_adjacent`/`adjacent_to` from `role_adjacency.json`. The response has `strong_count` (70% or more) and a `message` when fewer than five jobs fit well. It has `needs_resume: true` and no items when the user has no resume.

## Ranking, filters, grouping and real-only (Phase 6.1)
**Hard and soft filters.** A filter that is stated in the query or request narrows the result only when it is a place, a work mode or an employment type. Everything else only changes the ranking.
| Signal | Kind | Behaviour |
|---|---|---|
| country, city, work mode, employment type | hard | `filter` clauses on both legs |
| minimum salary | soft | A job whose top annual salary meets the minimum gets its fused score multiplied by `SEARCH_SALARY_BOOST` (1.3). A job without a stated salary is neither boosted nor excluded and is labelled `salary_status: "not_stated"` (`"Salary not stated"` in the web UI). `require_salary=true` makes it a hard range filter. |
| role family, skills | soft | `should` boosts on the keyword leg, as before |
**Relaxation.** When fewer than `SEARCH_MIN_RESULTS` (5) distinct results remain after grouping, the search re-runs with the hard filters dropped in this order and stops as soon as there are enough: work mode, then city widened to its country, then employment type. Exact matches stay first; relaxed matches follow. `relaxed` lists what was dropped (for example `["work_mode", "city"]`) and `relaxation_note` says so in a sentence, which the web UI shows as a `Relaxed:` notice. An explicit `work_mode` request parameter is relaxed the same way and is reported, never dropped silently. The Postgres fallback uses the same ladder.
**Stopwords and generic title words.** `lexical_split` removes stopwords before the keyword leg (`protect`, `from`, `the`, `a`, `for`, `roles`, `jobs`, `work`, `with` and similar; the semantic leg still embeds the full text). Words such as `system(s)`, `engineer`, `developer`, `manager` and `senior` are generic: they sit in a low-boost (0.3) `should` clause. The remaining content terms go in a `multi_match` that needs 34 percent of them (at least one). 60 percent was tried first and dropped the keyword mean to 0.565 because long natural-language queries lose partial matches. `protect systems from attackers` therefore searches `attackers` and only nudges on `systems`, so a security role ranks above a generic `Systems Engineer` (`tests/test_search_eval.py`). The offline eval uses the same function and the same field weights (title x3, skills x2) and the Elasticsearch BM25 defaults (k1 1.2, b 0.75).
**Leg weights.** `rrf_fuse` takes per-leg weights: `SEARCH_KEYWORD_WEIGHT` and `SEARCH_SEMANTIC_WEIGHT` (both 1.0). A concept-like query (no parsed skill, no parsed role family, at least three words) multiplies the semantic weight by `SEARCH_CONCEPT_SEMANTIC_BOOST` (2.0). `SEARCH_RRF_K` went from 60 to 20 so rank position separates results more. All were tuned on the fixtures with the real model; the weights alone moved the hybrid mean by less than 0.01, the lower k by about 0.01.
**Fit definition.** `fit` is the context score: 0.30 role family + 0.30 must-have coverage + 0.20 seniority + 0.08 experience depth + 0.07 domain + 0.05 preferences, with hard demotions (keyword-only overlap 0.40, level gap of two 0.50, adjacent family or weak coverage 0.65, manager against IC 0.69, hidden family x0.4, pinned +0.05). There is no floor, and 90% or more needs a family match, a level within one, at least 80% must-have coverage and no cap; 1.0 needs full coverage. The percentage shown is always `to_percent(fit)`, an integer 0..100. Results sort by `(-fit, -uncapped score, -recency, id)`. `calibrate_fit` and `explain_match` remain for the match panel, the legacy baseline and their tests only.
**Duplicate grouping.** `app/services/job_groups.py` groups postings of the same company with the same normalised title and a matching description (identical first 600 normalised characters, or 3-word shingle Jaccard of at least 0.9 over the first 2,000). The best-ranked posting is the result and keeps its own job id and `apply_url`; `locations` lists every posting in the group, the representative included, each with its own `job_id`, `city`, `country_code`, `work_mode` and `apply_url`. Grouping happens before offset and limit in search, the Postgres fallback and `fit_jobs`, so profile `recommended_jobs` inherit it. Only postings inside the retrieved window (100 per leg for search, 200 per leg for fit) are grouped.
**Real jobs only.** `hydrate`, the Postgres fallback and the skill-overlap candidates keep only `Job.source` in `LIVE_SOURCES` (`app/services/job_origin.py`) unless `include_demo=true` is passed to `GET /jobs/search` or `GET /jobs/fit`. Profile recommendations are always real-only. The filter is applied after retrieval, so no mapping change or reindex is needed.
Settings (all in `.env.example`): `SEARCH_MIN_RESULTS`, `SEARCH_SEMANTIC_WEIGHT`, `SEARCH_KEYWORD_WEIGHT`, `SEARCH_CONCEPT_SEMANTIC_BOOST`, `SEARCH_SALARY_BOOST`, `SEARCH_RRF_K`.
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

The model is `AI_EMBEDDING_MODEL` (default `BAAI/bge-small-en-v1.5`, 384 dimensions). The API image (`infra/docker/api.Dockerfile`) installs CPU-only PyTorch and `requirements-ai.txt`, so semantic mode works out of the box. The image is about 2.5 GB. The model (about 130 MB) downloads on first use into the `hf_models` volume (`HF_HOME=/models`), shared by the `api` and `worker` services, so rebuilds do not download it again. `sentence-transformers` is still optional for local runs outside Docker (`services/api/requirements-ai.txt`). `SEARCH_HYBRID_ENABLED=false` forces keyword-only, and the app also falls back to keyword search when the model cannot load. `match_use_embeddings` does not affect search. Settings: `SEARCH_HYBRID_ENABLED`, `SEARCH_EMBEDDING_DIM` (384, must match the model), `SEARCH_RRF_K` (20), `SEARCH_RRF_WINDOW` (100), plus the Phase 6.1 settings below.

Job embedding text is the title, role family, top skills and the first 800 characters of the description with HTML removed.

## Privacy

- Seeker vectors are computed per request from skills, titles, seniority and domains. They are not stored. Names, emails, employers, free resume text and the file name are never embedded (`tests/test_semantic_profile.py` asserts this on the embedder inputs and the logs).
- Titles are only used when they read like a role (a role word such as engineer or analyst) and are cut at `at`, `-`, `,` and `(`, so a name or employer that a parser put into a title is dropped. This is a heuristic, not a guarantee.
- Query text is never logged. Logs hold the mode, the query length and the result count.
- Job documents contain no personal data.

## Evaluation
`python -m app.scripts.eval_search` prints nDCG@10 and recall@10 for keyword-only (a pure-Python BM25 that mirrors the Elasticsearch keyword leg: stopwords, generic title words, field weights, soft salary) and hybrid (the same BM25 plus cosine over embeddings plus weighted RRF) on 66 synthetic jobs and 22 labelled queries (`tests/fixtures/relevance/`). The queries include synonyms (`site reliability engineer`, `pentest`), adjacent roles, natural-language filters and, since Phase 6.1, `hunt for threats and review code`, `keep critical services reliable with on-call`, generic `Systems Engineer` distractors for `protect systems from attackers`, and a no-salary Berlin Kubernetes job, a salaried London one and an events job for the Berlin Kubernetes query. The labels use grade 2 for the target role family and 1 for a related one. Add `--model` to use the real embedding model.
Mean over all queries, real model `BAAI/bge-small-en-v1.5` (run with the API image, the model from the `hf_models` volume and `HF_HUB_OFFLINE=1`):
| Fixture set | Code | nDCG@10 keyword | nDCG@10 hybrid | recall@10 keyword | recall@10 hybrid |
|---|---|---|---|---|---|
| 60 jobs, 20 queries (Phase 6) | before | 0.579 | 0.754 | 0.447 | 0.610 |
| 60 jobs, 20 queries (Phase 6) | after | 0.573 | 0.772 | 0.433 | 0.635 |
| 66 jobs, 22 queries (Phase 6.1) | before | 0.576 | 0.726 | 0.421 | 0.559 |
| 66 jobs, 22 queries (Phase 6.1) | after | 0.581 | 0.762 | 0.424 | 0.614 |
Concept embedder (deterministic synonym table, pipeline check only): 66 jobs, 22 queries, before 0.576 keyword and 0.873 hybrid, after 0.581 and 0.906.
**Accepted regression (accepted by the project owner on 2026-12-29 after the trade-off was explained):** keyword nDCG@10 on the original 20 queries fell by 0.006 (0.579 to 0.573) and stays that way; stopword removal is kept on. On the extended 66-job, 22-query set keyword is 0.581 against 0.576 before, and hybrid is 0.762 against 0.726. On the original 20 queries hybrid rose from 0.754 to 0.772. The first row pair shows a small keyword loss on the original 20 queries (0.579 to 0.573): stripping stopwords such as `for` and `and` removed matches that were lucky rather than relevant, mostly on `software engineer for APIs` (0.594 to 0.494) and `ranking and relevance` (0.373 to 0.269). The extended set, which includes the new concept queries, is the acceptance set and is above both baselines. In the real run hybrid is still worse than keyword on `site reliability engineer` (0.494 against 0.515, previously 0.469 against 0.506) and on `build data pipelines`, and `ETL` is weak in both. The fixtures are small, synthetic and written by the same people who wrote the code, so the numbers show direction, not production quality.
### Live Elasticsearch check (read-only `_search` on the local `jobs` alias, 3,933 documents)
The Phase 6 and Phase 6.1 `bm25_request` bodies were sent as `_search` requests only, with no writes and no index or alias changes. Both shapes are accepted by Elasticsearch 9.6 (no 4xx or 5xx), including an unbalanced-punctuation query and an empty query (match_all, 3,933 hits). Results, `old` against `new`:
- `remote Kubernetes roles in Berlin paying over 70k` (parsed text `Kubernetes roles`, with the remote and Berlin filters): 1 hit (an events contract role) against 2 hits (two engineering roles). The salary clause is soft and is not part of the ES request, so the query alone shows only the filter and text effect.
- `software engineer for APIs`: 3,797 candidates against 2,710. The top results change from titles with "for" in them (`Software Engineer, Cloudflare for SaaS`) to plain `Software Engineer` titles.
- `ranking and relevance`: 3,792 against 227. The top two (`Search Relevance Engineer`, `... Search Relevance ...`) are unchanged; `Storytelling and narrative lead` no longer appears.
- `kubernetes`: identical (387 hits, same order).
Not verified: the API-level before and after (`/jobs/search`, `/jobs/fit` as the demo seeker, grouping and the fit saturation fix) on the real 3,921-job data. The Postgres dump holds no Elasticsearch index, and reindexing with embeddings into a scratch stack was not done.

## Limits

- The kNN leg has no minimum similarity, so a query with no real match still returns the nearest jobs. Those show a "semantic match" badge.
- Closed jobs may stay in the index until the next reindex; results are filtered to open jobs after loading them from Postgres, so a page can hold fewer items than `limit`.
- Role family and skills from the text are soft hints only.
- `jobs-v1` stays on disk after the swap. Delete it yourself when you no longer need it.
- Not verified on a live cluster: the mapping, the `knn` request, the `_aliases` swap and the licence behaviour. Tests use a fake client that records the requests.

See also: [`company-profiles.md`](company-profiles.md) for company data and reviews, and [`job-seeker-flow.md`](job-seeker-flow.md) for the generated profile that uses `fit_jobs`.

After `make up`, the demo job seeker (`demo.seeker@example.com`) has a synthetic resume and agent preferences, so `GET /jobs/fit`, `GET /profile/overview` and the skill graph return data without uploading a resume. The synthetic resume is created only when the account has none.

Resume fit quality (precision@10, nDCG@10, bad-in-top-10) and its measured baseline: [`matching-quality.md`](matching-quality.md).
