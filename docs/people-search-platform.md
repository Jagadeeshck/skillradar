# SkillRadar People Search Platform

## Purpose

This document defines the target architecture for adding recruiter-grade people search to SkillRadar. The target experience is comparable in interaction depth to LinkedIn Recruiter, Sales Navigator, Juicebox, and other large people-search products, while remaining a separate bounded capability from the existing job-search MVP.

The target scale is approximately **200 million normalized candidate profiles** with continuous updates, complex Boolean filters, fast facet counts, high relevance, semantic retrieval, high availability, and auditable handling of sensitive personal data.

This is a target architecture and implementation roadmap. It is not a claim that the current local Docker environment can serve 200 million profiles.

## Product boundary

SkillRadar now has two distinct search domains:

1. **Job intelligence**: ingest jobs, classify skills, and recommend roles to a candidate.
2. **People intelligence**: search candidate profiles using recruiter-style filters and ranking.

These domains may share normalized skill, company, title, location, and industry taxonomies, but they should use separate indices, APIs, authorization policies, scaling plans, and relevance models.

## Recommended starting stack

### Search serving

Use **Elasticsearch 9.x** as the initial serving engine because SkillRadar already operates Elasticsearch, the repository already includes the Python client and observability integration, and the required keyword, Boolean, geo, aggregation, autocomplete, and vector primitives can initially live in one search system.

Keep the application contract engine-neutral. A later benchmark may justify Vespa, OpenSearch, or a specialist vector engine for a particular workload, but a dual-search architecture should not be introduced before measurements show that one engine cannot satisfy the agreed service-level objectives.

### System of record

Do not use the search index as the source of truth.

- Raw licensed or consented source documents: versioned object storage.
- Canonical profile metadata, ingestion state, consent, retention, and deletion state: PostgreSQL initially; partition or move high-volume event state as scale requires.
- Search documents: denormalized, rebuildable projections.
- Analytics and aggregate product telemetry: ClickHouse or an equivalent columnar analytics system when PostgreSQL is no longer sufficient.
- Relationship intelligence: introduce a graph store only for validated graph use cases; do not put graph traversal in the critical search path by default.

### Ingestion and enrichment

Use a durable event pipeline for production ingestion. A practical progression is:

1. Object storage landing zone.
2. Queue or event log for profile-created, profile-updated, and profile-deleted events.
3. Deterministic normalization service.
4. Enrichment workers for skills, companies, titles, industries, seniority, summaries, and embeddings.
5. Bulk indexing workers with retry, dead-letter handling, idempotency, and external version checks.
6. Reconciliation jobs that compare the source of truth with the search projection.

Kafka-compatible infrastructure, managed queues, Spark, Flink, or other tools may be selected according to deployment constraints. The important requirement is replayability and deterministic rebuilds, not a particular brand.

## Compliance and data provenance

Candidate and LinkedIn-style profile data is highly sensitive. Production ingestion must only use data that SkillRadar is legally entitled to process, such as licensed feeds, explicit user uploads, customer-provided data under an appropriate agreement, or sources whose terms permit the use.

The platform must not depend on unrestricted scraping of LinkedIn or other restricted sources.

Every canonical profile should carry:

- source identifier and source record identifier;
- ingestion and source update timestamps;
- consent or lawful-basis metadata where applicable;
- retention class and deletion state;
- enrichment model and taxonomy versions;
- confidence and provenance for inferred attributes;
- tenant and access-control identifiers;
- a stable profile version used for idempotent indexing.

Deletion must propagate through the source of truth, event log, search indices, caches, analytics stores, backups according to policy, and derived embeddings.

## Candidate search document

The search document is deliberately denormalized. Recruiter filters and facets should not require joins at query time.

### Root-level fields for fast filters and facets

Store frequently filtered values as root arrays with keyword/doc-values subfields:

- current and previous company names and normalized IDs;
- current and previous title names and normalized IDs;
- normalized skills and skill IDs;
- country, state, city, and geo point;
- schools, degrees, fields of study, and school classes;
- industries, certifications, clearances, employment types, languages;
- work authorization, work mode, seniority, and management level;
- total years of experience and other precomputed duration features.

These fields support fast term filters, cached bit sets, and terms aggregations.

### Nested fields for precise relationship semantics

Retain nested history for queries that require attributes to belong to the same employment or education record:

- employment history: company, title, industry, dates, current flag, duration;
- education history: school, degree, field, dates;
- skill details: normalized skill, years, last-used date, confidence.

Do not use nested queries for every common facet. The root-level projection exists specifically to avoid that cost.

### Searchable text

Build a controlled `search_text` field from approved sections of the profile. Use field-specific boosts rather than treating an entire resume as one undifferentiated text blob.

High-value fields normally include:

- current title;
- normalized skills;
- headline;
- current and previous companies;
- previous titles;
- summary and selected experience text.

Raw emails, phone numbers, addresses, government identifiers, and other unnecessary PII must not be copied into broad search fields.

### Embeddings

Create one or more versioned embeddings from normalized profile content. The first API contract uses a single 1,024-dimension profile vector, but production dimensions and models must be benchmarked.

Embeddings should be regenerated asynchronously when relevant source fields or the embedding model version changes. Store the model version in the canonical record even if it is not exposed in the search response.

## Query model

The initial API supports:

- include and exclude values;
- Boolean AND or OR across selected values;
- exact, phrase, prefix, and fuzzy matching;
- current and previous company/title filters;
- skills, location, education, experience, industry, and additional recruiter filters;
- geo-radius filtering from 1 to 100 miles;
- lexical and vector retrieval in one request;
- facet aggregation;
- deterministic `search_after` pagination.

### Filter execution

Exact normalized filters should run in filter context so they do not affect scoring and can benefit from Elasticsearch filter caching. User-entered phrase, prefix, and fuzzy values are more expensive and must have limits, timeout protection, and telemetry.

Large exclusion lists and unrestricted fuzzy clauses require explicit product limits. They can consume substantial CPU and create unpredictable tail latency.

### Pagination

Do not use deep `from` plus `size` pagination.

Use a deterministic sort containing score, update time, and candidate ID with `search_after`. For long-lived result traversal and exports, add point-in-time search so each page sees a stable index view.

Result export is a separate workload and should not share the same latency objective as the interactive recruiter UI.

### Facets

Fast facets depend on data modeling more than query syntax.

- Aggregate only on normalized keyword fields with doc values.
- Enable eager global ordinals only for proven hot facets.
- Return a bounded top-N list for the interactive UI.
- Preserve selected values even when they are not in the current top-N.
- Use composite aggregations for exhaustive batch enumeration, not interactive screens.
- Consider separate sampled or approximate analytics only if exact filtered facet counts cannot meet the measured objective.

Avoid caching arbitrary full query responses in Redis as the primary performance strategy. The filter combinations are too numerous and invalidation is difficult. Cache small, stable dictionaries and suggestion payloads; let the search engine cache reusable filter structures.

## Relevance strategy

Relevance should be developed as a measured product capability.

### Stage 1: deterministic lexical ranking

- field boosts for current title, skills, headline, company, prior title, and summary;
- exact normalized matches above analyzed text matches;
- phrase matches above fuzzy matches;
- recency and profile-completeness features with bounded influence;
- penalties for stale, low-confidence, or incomplete records;
- explicit explainability fields showing why a candidate matched.

### Stage 2: hybrid retrieval

Combine lexical retrieval and approximate nearest-neighbour vector retrieval. Tune lexical and semantic weights against labelled recruiter judgements, not intuition alone.

### Stage 3: learning to rank or reranking

Retrieve a bounded candidate set, then rerank using features such as:

- current-title similarity;
- required skill coverage;
- excluded-term violations;
- company and industry relevance;
- years and recency of experience;
- location and work-authorization fit;
- semantic similarity;
- profile quality and freshness.

Any model must preserve hard filters. A reranker must never reintroduce candidates removed by authorization or recruiter exclusions.

## Normalization and taxonomies

Search quality depends on canonical entities.

Maintain versioned dictionaries for:

- companies and aliases;
- job titles and seniority;
- skills and synonyms;
- industries;
- schools and school groups;
- locations and geo hierarchy;
- certifications and clearances.

Prefer normalization during ingestion. Query-time synonyms should be a controlled supplement, not the primary entity-resolution strategy.

Store both the normalized identifier and the display value. Identifiers make filters stable when names, aliases, or preferred display labels change.

## Autocomplete and suggestions

Autocomplete is a separate endpoint and workload.

Use normalized dictionaries and popularity signals for company, title, skill, school, and location suggestions. Do not run a broad profile search for every keystroke.

The index mapping contains edge-ngram subfields for an initial implementation. At production scale, suggestion dictionaries may be placed in dedicated, small indices that can be updated and cached independently from the 200-million-profile index.

## Multi-tenancy and authorization

Every profile must include tenant and access-control identifiers. Authorization filters must be added server-side and cannot be supplied or removed by a client request.

For strong isolation, evaluate separate indices or clusters for large regulated tenants. Shared-index document filtering is operationally efficient but increases the impact of an authorization defect.

Audit:

- who searched;
- tenant and purpose;
- filters used, with sensitive values protected;
- candidate records viewed or exported;
- administrative changes to taxonomies and ranking models.

## Index lifecycle and deployment

Use versioned physical indices and stable read/write aliases.

Example:

```text
candidate-profiles-v17
candidate-profiles-read  -> candidate-profiles-v17
candidate-profiles-write -> candidate-profiles-v17
```

A full rebuild creates `v18`, validates counts, mappings, sample queries, deletion state, and performance, then atomically switches the read alias. Keep the previous index for a bounded rollback period.

Use external versioning or an equivalent monotonic version check so an old event cannot overwrite a newer profile.

## Capacity planning

No production node count should be selected from document count alone.

Measure:

- average and P95 source document size;
- indexed primary-store size per profile;
- vector-store size per profile;
- segment and doc-values overhead;
- replica count;
- query mix and concurrency;
- update rate and delete rate;
- aggregation cardinality;
- cache hit ratios;
- merge throughput and recovery time.

A planning model should calculate:

```text
primary indexed bytes = profile count × measured indexed bytes per profile
serving bytes = primary indexed bytes × (1 + replica count)
required disk = serving bytes / target disk utilisation
required shards = primary indexed bytes / target primary-shard size
```

Start shard experiments around a measured 30–60 GB primary-shard range, then tune using representative searches, recovery tests, and merge behaviour. This is an experiment range, not a fixed rule.

Keep enough free disk for merges, relocations, and incident recovery. Capacity must also satisfy recovery-time objectives after losing a node or availability zone.

## Performance objectives

The final service-level objectives must specify query mix, concurrency, index size, update load, and percentile. "Sub-second" without those conditions is not testable.

An initial interactive target for validation is:

- keyword/filter search P95 below 700 ms;
- facet response included within the same P95 budget for the agreed top facets;
- autocomplete P95 below 150 ms;
- no result page uses deep `from/size` pagination;
- error rate below 0.1% excluding rejected invalid requests;
- defined P99 and timeout limits for fuzzy and hybrid requests.

The desired steady-state goal may be stricter, but it must be proven at 200-million-document scale under continuous update load.

## Benchmark programme

Build a repeatable benchmark harness before production procurement.

### Dataset stages

1. One million synthetic or licensed profiles for functional correctness.
2. Five million for mapping and query-shape tuning.
3. Twenty-five million for shard, heap, and facet experiments.
4. One hundred million for scale validation.
5. Two hundred million for final capacity, recovery, and cost validation.

### Query corpus

Create weighted query classes:

- simple title plus location;
- multi-skill AND queries;
- current plus previous company combinations;
- high-cardinality facets;
- large exclusions;
- geo radius;
- phrase, prefix, and fuzzy searches;
- lexical-only and hybrid search;
- first page and later `search_after` pages;
- concurrent indexing and update load.

### Measurements

Capture P50, P95, P99, timeout rate, CPU, heap, garbage collection, page cache, disk latency, segment counts, merge load, search thread-pool queues, rejected requests, cache behaviour, shard skew, recovery time, and cost per one thousand searches.

## High availability

Production should use:

- at least three master-eligible nodes across failure domains;
- data replicas across zones;
- dedicated coordinating/API entry points when measured load justifies them;
- snapshots with restore tests;
- tested node-loss and zone-loss procedures;
- admission control and request limits;
- circuit breakers, query timeouts, and slow-query telemetry;
- blue/green mapping and ranking releases.

A replica is not a backup. Snapshots and source-of-truth rebuild capability are both required.

## Observability

Instrument the end-to-end recruiter request:

- API validation time;
- query construction time;
- Elasticsearch took time and total request time;
- query class and feature flags;
- facet count and requested facet size;
- lexical/vector mode;
- result count relation (`eq` or `gte`);
- timeout, rejection, and error type;
- pagination depth;
- anonymized relevance feedback.

Do not record raw resume content, unrestricted search text, emails, or phone numbers in logs or APM labels.

## Delivery roadmap

### Phase 0: architecture foundation

- Candidate index mapping and alias.
- Recruiter query and response contracts.
- Include/exclude, AND/OR, text modes, geo, ranges, facets, hybrid vector input, and `search_after`.
- Architecture, compliance, and benchmark plan.

### Phase 1: canonical profile ingestion

- Licensed source adapter and raw landing zone.
- Canonical candidate schema.
- Deterministic company/title/skill/location normalization.
- Idempotent bulk indexing, update, delete, retry, and dead-letter handling.
- Reconciliation dashboard.

### Phase 2: recruiter UI

- Search builder.
- Selected filter chips and exclusions.
- Facet panels and result explanations.
- Autocomplete dictionary endpoints.
- Saved searches with tenant authorization.

### Phase 3: relevance and semantic search

- Labelled judgement set.
- Lexical baseline metrics.
- Embedding pipeline and model versioning.
- Hybrid weighting experiments.
- Explainable reranking.

### Phase 4: scale validation

- Dataset growth stages through 200 million.
- Capacity and cost model.
- Failure and recovery tests.
- P95/P99 tuning under continuous updates.

### Phase 5: enterprise controls

- Tenant isolation and SSO.
- Field and document authorization.
- Consent, retention, deletion, export, and audit workflows.
- Abuse prevention and rate limiting.

### Phase 6: relationship intelligence

- Validate recruiter relationship use cases.
- Build an event-derived relationship graph.
- Keep graph traversal outside the primary interactive search path unless benchmarks prove otherwise.

## Explicit non-goals for the first increment

The initial code does not:

- ingest 200 million profiles;
- claim a production cluster size;
- provide a LinkedIn scraping mechanism;
- implement a complete LLM enrichment pipeline;
- implement learning-to-rank;
- guarantee the proposed latency targets without benchmark evidence;
- replace the existing job-search capability.

It creates the contracts and search foundation required to build and test those capabilities deliberately.
