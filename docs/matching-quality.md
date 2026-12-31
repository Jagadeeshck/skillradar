# Matching quality

How well the jobs we show a seeker fit their resume, how we measure it, and what the current ranking gets wrong. Fit % is always an integer 0..100 (`to_percent` in the API, `fractionToPercent` in the web client).

## 1. Problem

Reported by the owner: the jobs shown for a resume are matched on keywords, not on the work and experience in the resume, and most of the top results do not fit.

## 2. How we measure it

`cd services/api && python -m app.scripts.eval_matching --ranker legacy` (add `--json` for machine output, `--model` for the real embedding model).

- Fixtures in `services/api/tests/fixtures/matching/`: 8 synthetic resumes (`resumes/*.txt`, fictional people and employers, no contact details), 184 synthetic open jobs (`jobs.json`, fictional companies) and graded labels (`labels.json`). `build_fixtures.py` regenerates the two JSON files; the tests only read the committed output.
- The 8 resumes: an Elasticsearch/search engineer (the owner archetype), an observability SRE, a data engineer, a frontend developer, a junior career changer (former teacher), a senior engineering manager, a senior Elasticsearch engineer whose frontend role ended more than six years ago, and a support/QA person whose skills block lists many tools the roles never used.
- The jobs cover every family in `career_roles.json` (12 families), plus QA, interns, manager roles and deliberate keyword-only distractors: sales and pre-sales engineers that mention Elasticsearch, junior QA using Kibana, marketing analysts with SQL, a VP and a Director of Engineering naming Elasticsearch, interns, a Python reporting analyst, and frontend roles that mention Kubernetes. Every job description has separate `Requirements / Must have` and `Nice to have / Bonus` sections.
- Grades: 2 relevant, 1 acceptable, 0 irrelevant. A job is graded against the resume's expected family and level: grade 2 when the family is a primary one and the level is within one step, grade 1 when the family is primary and two steps away or adjacent and within one step, otherwise 0. Every distractor is 0 for the resumes it would fool. Each resume has at least 8 grade 2 and 8 grade 1 jobs.
- Metrics at k=10: precision@10 (grade >= 1 counts), strict precision@10 (grade 2 only), nDCG@10 (gain 2^grade - 1, ideal from all labelled jobs), bad-in-top-10 (share of the top 10 graded 0), and a confusion count of job families in each top 10. Macro is the plain mean over resumes.
- Rankers: `legacy keyword` is the production ranking with the SQL fallback retrieval (any shared skill, most shared first, in memory). `legacy hybrid` adds a semantic leg fused by RRF, using the deterministic `ConceptEmbedder` from `search_eval.py` (it validates the pipeline and is not evidence of real-model quality). Both score through `semantic_profile.score_job_fit`, the same function `fit_jobs` calls, so the baseline is production scoring (`tests/test_matching_eval.py` asserts equal fit for the same job).

## 3. Diagnosis (root causes found in the code)

Measured on the fixtures with the legacy keyword ranker unless stated.

1. **`FIT_FLOOR = 0.35` pads unrelated jobs.** `calibrate_fit` maps a blended score of 0 to 35%, and the role, seniority and location terms alone add up to 45% of the score, so a job with little skill overlap still reads well above 35%. Jobs graded 0 reach 100% for six of the eight resumes. Between 33 and 65 irrelevant jobs per resume (frontend: 9) scored 60% or more.
2. **The skill score counts every job skill equally.** `explain_match` weights a skill 3/2/1 by `is_core`/`is_required`, but there is no must-have versus nice-to-have split taken from the description, no years of use and no recency. A skill listed in a resume skills block counts the same as one used for six years in the current role (the support/QA resume lists 20 tools and gets 9 of its top 10 from platform, cloud and data jobs).
3. **`role_score` comes from keyword `ROLE_RULES`.** `resume.target_roles` is built by keyword hits (`detect_target_roles`), not from the work done. The frontend developer resume gets `DevOps/SRE` and `Platform Engineering` and no frontend role. The role term is 20% of the score.
4. **`detect_seniority` is a substring match.** One mention sets the level: the junior career changer is parsed as Senior (a bullet says "reviewed by a senior engineer"), the engineering manager as Architect ("architecture reviews"), the data engineer and the frontend developer as Junior (an earlier job title), and the support/QA person as Graduate (no "N years" phrase). `years_experience` merges all dated ranges, so a teaching career counts as 10.1 engineering years.
5. **Seniority is 15% and symmetric (1.0, 0.75, 0.45, 0.2 by distance).** A level two steps away still scores 0.45, so with overlapping skills a wrong-level job stays near 80%. An intern role scores 100% for the data engineer and for the support/QA resume (SRE Intern), and a pre-sales consultant scores 94% for the Elasticsearch engineer.
6. **Location is 10% and any remote or hybrid job gets 1.0.** The term does not use the seeker's country or city, and most jobs are remote or hybrid, so it adds a constant for nearly every job.
7. **Candidate retrieval is any-skill OR.** `_skill_overlaphit_ids` (and the lexical leg of the hybrid path) returns every job that shares one skill, up to 100, ordered by overlap count. A pre-sales job that mentions Elasticsearch is a candidate for an Elasticsearch engineer.
8. **No demotion of hidden career families.** `career_preferences` stores hidden and pinned role families, but `fit_jobs` does not use them when ranking.
9. **Company recommendations average raw explain scores.** `company_profiles.recommended_companies` averages `explain_match` scores (no calibration, no family or level gate), so a company with many loosely related roles can rank above a company with one good role.
10. **The semantic leg does not fix it.** With the concept embedder the Elasticsearch engineer's precision drops from 0.90 to 0.20, because sales engineer jobs that talk about search are close in meaning to the profile text, which holds only skills, titles and domains.

## 4. Baseline (unchanged ranking)

Fixtures: 8 resumes, 184 jobs, k=10. Run with `python -m app.scripts.eval_matching --ranker legacy`; the commit message of this file records the run.

### legacy keyword

| resume | P@10 | strict P@10 | nDCG@10 | bad in top 10 |
| --- | --- | --- | --- | --- |
| data-engineer | 0.50 | 0.10 | 0.379 | 0.50 |
| elasticsearch-engineer-old-frontend | 0.40 | 0.30 | 0.492 | 0.60 |
| elasticsearch-search-engineer | 0.90 | 0.90 | 0.936 | 0.10 |
| frontend-developer | 1.00 | 0.90 | 0.948 | 0.00 |
| junior-career-changer | 0.50 | 0.30 | 0.320 | 0.50 |
| observability-sre | 1.00 | 0.80 | 0.913 | 0.00 |
| senior-engineering-manager | 0.90 | 0.80 | 0.863 | 0.10 |
| tool-lister-support-qa | 0.10 | 0.10 | 0.069 | 0.90 |
| **macro** | **0.66** | **0.53** | **0.615** | **0.34** |

### legacy hybrid (concept embedder)

| resume | P@10 | strict P@10 | nDCG@10 | bad in top 10 |
| --- | --- | --- | --- | --- |
| data-engineer | 0.70 | 0.50 | 0.689 | 0.30 |
| elasticsearch-engineer-old-frontend | 0.40 | 0.30 | 0.495 | 0.60 |
| elasticsearch-search-engineer | 0.20 | 0.20 | 0.305 | 0.80 |
| frontend-developer | 1.00 | 0.90 | 0.943 | 0.00 |
| junior-career-changer | 0.70 | 0.60 | 0.581 | 0.30 |
| observability-sre | 1.00 | 0.80 | 0.880 | 0.00 |
| senior-engineering-manager | 0.90 | 0.90 | 0.931 | 0.10 |
| tool-lister-support-qa | 0.00 | 0.00 | 0.000 | 1.00 |
| **macro** | **0.61** | **0.53** | **0.603** | **0.39** |

The context-heavy resumes (old frontend role, career changer, support/QA with a tool list, data engineer) show bad-in-top-10 between 0.30 and 1.00. The resumes with clean keyword-to-role mapping (frontend, observability, engineering manager) already score well, which is why the macro average hides the problem.

### Top-10 job families per resume (confusion, legacy keyword)

Counts of the job family of the ranked jobs, expected family in brackets.

| resume [expected family] | top 10 by job family |
| --- | --- |
| data-engineer [data-engineer] | analyst-engineer 4, solutions-engineer 3, backend-engineer 1, data-engineer 1, marketing 1 |
| elasticsearch-engineer-old-frontend [search-engineer] | frontend-engineer 4, search-engineer 4, qa-test 1, solutions-engineer 1 |
| elasticsearch-search-engineer [search-engineer] | search-engineer 6, observability-engineer 3, solutions-engineer 1 |
| frontend-developer [frontend-engineer] | frontend-engineer 10 |
| junior-career-changer [backend-engineer] | backend-engineer 5, qa-test 3, analyst-engineer 1, solutions-engineer 1 |
| observability-sre [observability-engineer] | platform-sre 5, observability-engineer 3, cloud-engineer 2 |
| senior-engineering-manager [backend-engineer] | backend-engineer 10 |
| tool-lister-support-qa [solutions-engineer] | platform-sre 5, cloud-engineer 3, data-engineer 1, qa-test 1 |

### Top-10 job families per resume (confusion, legacy hybrid with the concept embedder)

| resume [expected family] | top 10 by job family |
| --- | --- |
| data-engineer [data-engineer] | data-engineer 7, analyst-engineer 1, marketing 1, solutions-engineer 1 |
| elasticsearch-engineer-old-frontend [search-engineer] | frontend-engineer 4, search-engineer 4, solutions-engineer 2 |
| elasticsearch-search-engineer [search-engineer] | solutions-engineer 7, observability-engineer 2, search-engineer 1 |
| frontend-developer [frontend-engineer] | frontend-engineer 10 |
| junior-career-changer [backend-engineer] | backend-engineer 8, frontend-engineer 1, qa-test 1 |
| observability-sre [observability-engineer] | platform-sre 5, observability-engineer 3, cloud-engineer 2 |
| senior-engineering-manager [backend-engineer] | backend-engineer 10 |
| tool-lister-support-qa [solutions-engineer] | platform-sre 6, cloud-engineer 4 |

Observations: the old-frontend Elasticsearch engineer gets 4 frontend jobs because React and JavaScript sit in the skills block; the support/QA person gets platform and cloud jobs because of the tool list and never a support job in the top 10; the Elasticsearch engineer's hybrid top 10 is mostly sales engineers (a Sales Engineer and a Director of Engineering both show at 100%).

### Baseline for the 22-query search evaluation

`python -m app.scripts.eval_search` (66 jobs, 22 queries, k=10, concept embedder), unchanged by this work:

| | keyword | hybrid |
| --- | --- | --- |
| mean nDCG@10 | 0.581 | 0.906 |
| mean recall@10 | 0.424 | 0.758 |

`python -m app.scripts.eval_search --model` and `eval_matching --model` were not run. On the machine used for the baseline (macOS x86_64) pip installs `torch 2.2.2` for `requirements-ai.txt`, which `transformers` 5 rejects, so the real model cannot load. Run them in the API Docker image or on a machine with a current torch and record the numbers here.

Search ranking (`/jobs/search`) is a separate system from resume fit. This work changes fit only, and the 22-query numbers are the regression guard for search.

## 5. Evaluating on your own resume

`python -m app.scripts.fit_report` is for the owner, run locally against your own database. It reads one user's latest resume by email and prints only job id, title, company, fit %, role family, seniority and reason codes. It never prints resume text, your skill list or the email, and it writes nothing to the database.

```
cd services/api
# 1. look at the ranking and write a label template (the CSV holds job ids and titles only)
python -m app.scripts.fit_report --email you@example.com --limit 30 --labels-out /tmp/my-labels.csv
# 2. fill the label column by hand: 2 relevant, 1 acceptable, 0 irrelevant (leave unsure rows blank)
# 3. score the current ranking against your labels
python -m app.scripts.fit_report --email you@example.com --limit 30 --labels-in /tmp/my-labels.csv
```

Add `--hybrid` to rank the way the API does (Elasticsearch kNN plus the embedding model; read only). The score line gives P@10, strict P@10, nDCG@10 and bad-in-top-10 over the labelled rows that are in the current list; unlabelled rows are counted and skipped. Keep the CSV out of the repository. Compare the numbers before and after a ranking change with the same label file.

## 6. After (FEAT-002: context-aware ranker)

The ranking now reads the resume's work history and the job's structure instead of overlapping keywords. Code: `experience_profile.py` (dated roles, years per skill with recency, role families, level, domains), `job_understanding.py` (families, level, must-have vs nice-to-have, years asked), `context_ranker.py` (the scorer). No LLM and no embedding model are needed; an embedder only adds a 0.5 "related skill" evidence level. Same fixtures, `python -m app.scripts.eval_matching --ranker context`.

### Scoring parts

| Part | Weight | Value 0..1 |
|---|---|---|
| Role family | 0.30 | your primary family 1.0; a secondary family with its own evidence 0.85; an adjacent family (`adjacent_from`) 0.55; none 0.0; no family evidence on the resume 0.30 |
| Must-have coverage | 0.30 | each must-have counts 1.0 x evidence, each nice-to-have 0.2 x evidence. Evidence: 1.0 with 2 or more recency-weighted years in your roles (or the years the job asks for), 0.6 to 1.0 with some role evidence, 0.6 listed in the skills block only, 0.5 related through an embedder, 0 otherwise |
| Seniority | 0.20 | same level 1.0, job one level below you 0.75, one above 0.7, two or more 0.25, manager against individual contributor 0.2, level unknown 0.6 (you) or 0.7 (job) |
| Experience depth | 0.08 | your years in the job's families and skills against the years the job asks for (or a default by level) |
| Domain | 0.07 | 1.0 when a job domain appears in your recent roles, 0.2 when not, 0.5 when the job names none |
| Preferences | 0.05 | `work_fit` and `salary_fit` from the agent shortlist, soft only, never a filter |

Recency weight of a role: 1.0 within two years of today, then a half-life of four years, never below 0.25.

### Caps and calibration

| Rule | Effect |
|---|---|
| Job family differs and shares no family with you (keyword-only overlap) | fit at most 0.40 |
| Seniority gap of two levels or more | at most 0.50 |
| Adjacent family only, fewer than half of the must-haves evidenced, or no family evidence or no dated roles on the resume | at most 0.65 |
| Manager against individual contributor | at most 0.69 |
| Every family of the job hidden by you | multiplied by 0.4 and flagged |
| A family pinned by you | plus 0.05 |
| Not eligible for 90+ (needs a family match, level within one, at least 80% must-have coverage, no cap, a dated resume) | at most 0.89 |
| Eligible | at most 0.97; exactly 1.0 only with every must-have fully evidenced, same level and primary family, raw score of 0.95 or more |

There is no floor. `GET /jobs/fit` drops everything under 50% and returns `strong_count` (70% or more) and a `message` when fewer than five jobs are strong. Levels: strong 70+, stretch 50 to 69 when the role family or level is a step away, otherwise good.

Deviations from the first sketch, made after measuring: a secondary family with its own evidence scores 0.85 (not 0.55) so an Elasticsearch engineer still sees observability and SIEM roles as good matches; the adjacent-only, weak-coverage and track caps were added because the four listed caps alone left a sales engineer at 87% and an IC developer at 76% "strong" for a manager; ties on a capped fit are broken by the uncapped score.

### Result (k=10, 8 resumes, 184 jobs)

| Ranker | P@10 | strict P@10 | nDCG@10 | bad-in-top-10 |
|---|---|---|---|---|
| legacy keyword (before) | 0.66 | 0.53 | 0.615 | 0.34 |
| **context keyword (after)** | **0.95** | **0.81** | **0.888** | **0.05** |
| legacy hybrid, concept embedder (before) | 0.61 | 0.53 | 0.603 | 0.39 |
| **context hybrid, concept embedder (after)** | **0.93** | **0.79** | **0.872** | **0.08** |

Context keyword per resume:

```
resume                                   P@10  strict   nDCG    bad
data-engineer                            1.00    0.80  0.949   0.00
elasticsearch-engineer-old-frontend      1.00    1.00  1.000   0.00
elasticsearch-search-engineer            1.00    0.80  0.880   0.00
frontend-developer                       1.00    0.90  0.956   0.00
junior-career-changer                    1.00    1.00  1.000   0.00
observability-sre                        0.90    0.90  0.931   0.10
senior-engineering-manager               0.80    0.40  0.614   0.20
tool-lister-support-qa                   0.90    0.70  0.778   0.10
MACRO                                    0.95    0.81  0.888   0.05
```

Targets: bad-in-top-10 at least halved (0.34 to 0.05, 0.39 to 0.08) and P@10 up at least 0.15 (+0.29 and +0.32). Beyond the top 10, at 70% and above 4 of 96 returned jobs (summed over the 8 resumes) are labelled irrelevant, at 90% and above 2 of 52, at 50% and above 148 of 449 (the 50 to 69 band is the stretch band). The manager resume is the weakest (labels count senior IC roles as relevant for a manager; the ranker keeps them at 69% or less as stretch). The hybrid variant is slightly worse than keyword because the toy concept embedder marks unrelated skills as "related"; measure with `--model` in the Docker image before trusting that leg. Not run on this machine (torch 2.2.2 is incompatible with transformers 5).

These fixtures were written by the same people who wrote the ranker, so the numbers show the direction, not the real-world level. Check with your own labels (section 5).

### 22-query search evaluation after the change

`hybrid_search.py` is untouched. `python -m app.scripts.eval_search` (concept embedder): keyword nDCG 0.581, recall 0.424; hybrid nDCG 0.906, recall 0.758. Identical to the baseline above, no regression.
## 7. Local reranker (FEAT-003, off by default)
An optional cross-encoder rereads the top of the fit list. It is behind `RERANKER_ENABLED` (default `false`) and the shipped default stays off, because on the evaluation set it does not improve the ranking enough to justify its cost.
### Decision
| | |
|---|---|
| Model | `cross-encoder/ms-marco-MiniLM-L-6-v2` through `sentence_transformers.CrossEncoder` (`max_length=256`) |
| Size | 22.7M parameters, 90.9 MB safetensors (Hugging Face API `safetensors.totalFileSize`) |
| Licence | Apache-2.0, read from the model card `license` field on 2026 (listed in `NOTICE`) |
| New dependency | none: `sentence-transformers` is already in `requirements-ai.txt` |
| Image impact | none at build time. The model downloads on first use into `HF_HOME=/models` (the `hf_models` volume, as for `bge-small`), about 91 MB more in that volume. `api.Dockerfile` and the pgvector and Elasticsearch setup are unchanged |
| Rejected | `BAAI/bge-reranker-base`, `bge-reranker-large`, `bge-reranker-v2-m3`: 278M to 568M parameters and 1 to 2 GB, too heavy for the image and for first-search latency on a CPU-only Docker host |
Settings: `RERANKER_ENABLED=false`, `RERANKER_MODEL`, `RERANKER_TOP_N=30`, `RERANKER_WEIGHT=0.2`, `RERANKER_TIMEOUT_SECONDS=3`.
### How it works
- After context scoring, `fit_jobs` takes the top N, builds a query from the resume (role family, level, the top 8 skills with years, up to 3 recent role titles; no name, email, employer or free text) and a document per job (title, role family, must-have skills, first 600 characters of the description), and scores the pairs. Scores that are not already 0..1 go through a sigmoid.
- Blend: `fit = 0.8 * context + 0.2 * reranker`. A job with a cap is never lifted above its context fit, no job goes above its own ceiling (0.89 not eligible for 90+, 0.97 eligible), and a job shown at 50% or more stays at 50% or more. Fit stays an integer 0..100 through `to_percent`.
- Fallback: with the setting off, `sentence-transformers` missing, a model that fails to load (only the exception type is logged), a timeout, an exception or a wrong-length answer, the context scores are returned unchanged and `reranked` is `false` in `GET /jobs/fit`. With the reranker off the output equals the FEAT-002 output.
- Warm-up: when enabled, `main.py` startup loads the reranker and the embedder in a daemon thread, so startup is not blocked.
### Numbers (real model, same 8 resumes and 184 jobs)
Measured in a scratch `python:3.12-slim` linux/amd64 container (CPU torch, sentence-transformers 6.3.0, 10 vCPUs on an x86_64 Mac), because torch 2.2.2 on the Mac itself cannot load the model. `python -m app.scripts.eval_matching --ranker context --rerank --model`:
| Ranker (k=10) | P@10 | strict P@10 | nDCG@10 | bad-in-top-10 |
|---|---|---|---|---|
| context keyword (FEAT-002) | 0.95 | 0.81 | 0.888 | 0.05 |
| context hybrid, bge-small | 0.95 | 0.81 | 0.888 | 0.05 |
| context + rerank (weight 0.2, top 30), keyword | 0.95 | 0.81 | 0.893 | 0.05 |
| context + rerank (weight 0.2, top 30), hybrid | 0.95 | 0.81 | 0.893 | 0.05 |
| context + rerank, weight 0.4 | 0.95 | 0.81 | 0.892 | 0.05 |
| context + rerank, weight 0.6 | 0.95 | 0.81 | 0.892 | 0.05 |
The reranker moves nDCG@10 by +0.005 and nothing else. That is inside what 8 resumes written by the ranker's authors can resolve, so it is not evidence of a gain; the weight sweep is flat. Without `--model`, `--rerank` uses a deterministic lexical stand-in (nDCG 0.938) that only validates the pipeline.
CPU latency for one batch of 30 pairs (256 tokens max), median of 10 runs after a warm-up call: 1715 ms with 10 torch threads, 863 ms with 4, 2824 ms with 1; model load 9 s. This is far above the 20 to 60 ms first estimate. `/jobs/fit` is not cached, so enabling the reranker adds about one second to each call on this hardware and can hit the 3 s timeout on a busy host. The numbers come from Docker on a Mac, so a native Linux CPU may be faster.
Decision: keep `RERANKER_ENABLED=false`. Turn it on only after a run on your own labels (section 5) shows a gain and the latency is acceptable. A cache of reranker scores per resume and job, or ONNX/quantised weights, are the next steps if it is worth enabling.
