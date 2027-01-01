# Data model

This page describes the PostgreSQL schema as defined in `services/api/app/models/entities.py` and built by Alembic migrations `0001` to `0022` (head: `0022_resume_management`). It also describes the one Elasticsearch job index, because search data lives there.

## Where data lives

| Store | Holds | Notes |
| --- | --- | --- |
| PostgreSQL | Relational data: users, jobs, companies, resumes, applications, agent, notifications, reviews, ingestion bookkeeping | Relational data only. There is no vector extension and no vector column |
| Elasticsearch 9.x | The searchable copy of open jobs, including the vector, and the recruiter candidate index | The only vector store. See [Elasticsearch](#elasticsearch) |
| Redis | Celery broker and short-lived caches and rate-limit counters | Not a system of record |
| Supabase (local CLI) | Sign-in accounts and JWTs | `users.id` in PostgreSQL is the Supabase user id (`String(36)`) |

Resume files are not stored. The API keeps the extracted text and parsed fields in `resume_profiles`. Company logos are stored in PostgreSQL (`company_logos`) as small PNGs.

## Entity relationship overview

The diagram shows keys and the relationships that matter. Columns are listed per table below.

```mermaid
erDiagram
    USERS ||--o{ RESUME_PROFILES : owns
    USERS ||--o{ RESUME_DOCUMENTS : owns
    RESUME_PROFILES ||--o{ RESUME_DOCUMENTS : "base or tailored CV"
    RESUME_PROFILES ||--o{ JOB_RECOMMENDATIONS : scored
    COMPANIES ||--o{ JOBS : posts
    COMPANIES ||--o| COMPANY_LOGOS : "logo PNG"
    COMPANIES ||--o{ COMPANY_REVIEWS : "reviewed in"
    COMPANY_REVIEWS ||--o{ COMPANY_REVIEW_REPORTS : "reported by"
    JOBS ||--o{ JOB_SKILLS : requires
    SKILLS ||--o{ JOB_SKILLS : "named in"
    JOBS ||--o{ JOB_RECOMMENDATIONS : recommended
    JOBS ||--o{ JOB_APPLICATIONS : "tracked as"
    USERS ||--o{ JOB_APPLICATIONS : tracks
    JOB_APPLICATIONS ||--o{ APPLICATION_EVENTS : "status history"
    JOB_APPLICATIONS ||--o{ APPLICATION_DOCUMENTS : "letter or email"
    JOB_APPLICATIONS ||--o{ INTERVIEW_PREPS : "prepared for"
    INTERVIEW_PREPS ||--o{ INTERVIEW_ATTEMPTS : practised
    USERS ||--o{ JOB_ALERTS : sets
    JOB_ALERTS ||--o{ NOTIFICATIONS : produces
    USERS ||--o{ NOTIFICATIONS : receives
    NOTIFICATIONS ||--o{ PUSH_OUTBOX : "queued as"
    PUSH_DEVICES ||--o{ PUSH_OUTBOX : "sent to"
    USERS ||--o{ PUSH_DEVICES : registers
    USERS ||--|| AGENT_PREFERENCES : configures
    USERS ||--o{ AGENT_SHORTLIST_ITEMS : "shortlisted for"
    JOBS ||--o{ AGENT_SHORTLIST_ITEMS : picked
    AGENT_SHORTLIST_ITEMS ||--o| AGENT_APPLY_PACKS : "prepared pack"
    AGENT_SHORTLIST_ITEMS ||--o{ AGENT_ACTIVITY : audited
    USERS ||--o{ EXTENSION_PAIRINGS : "pairs with"
    USERS ||--o{ EXTENSION_TOKENS : "issued"
    USERS ||--o{ JOB_FIT_FEEDBACK : gives
    JOBS ||--o{ JOB_FIT_FEEDBACK : "judged in"
    USERS ||--o| WEB_DISCOVERY_SETTINGS : "opts in"
    USERS ||--o{ WEB_DISCOVERY_LOG : "queries logged"
    USERS ||--o{ STUDY_PLANS : plans
    USERS ||--o{ CAREER_ROLE_PREFERENCES : "pins or hides"
    USERS ||--o{ SAVED_SEARCHES : saves
    JOB_SOURCES {
        int id PK
        string provider
        bool enabled
    }
    COMPANY_BOARDS {
        int id PK
        string provider
        string board_id
        string origin
        string review_status
        bool enabled
    }
    INGESTION_BATCHES {
        int id PK
        string trigger
        string status
    }
    INGESTION_RUNS {
        int id PK
        string board_key
        bool complete
    }
    JOBS {
        int id PK
        int company_id FK
        string status
        string board_key
        int missed_runs
    }
```

`company_boards`, `job_sources`, `ingestion_runs` and `ingestion_batches` have no database foreign keys. They connect to jobs by value: `jobs.board_key` and `ingestion_runs.board_key` name a board, and `jobs.source` names a provider. `ingestion_batches` and `ingestion_runs` are not linked by a column either: a batch is one pass, and its per-board detail is in the runs of that period. `learning_resources` (keyed by `skill_name`, which matches the skill catalogue in code) also has no foreign key.

## Tables

Types are abbreviated: `int`, `str(n)`, `bool`, `ts` (timestamp with time zone), `jsonb`. `PK` primary key, `FK` foreign key, `UQ` unique.

### Jobs, companies and skills

| Table | Key columns | Notes |
| --- | --- | --- |
| `companies` | `id` PK, `name` UQ, `normalized_name`, `website`, `career_url`, `industry`, `hq_country`, `company_size`, `revenue_rank`, `origin` (default `demo`), `facts` jsonb, `logo_url`, `logo_status`, `logo_attempts`, `logo_attempted_at` | `origin` separates demo companies from live ones. `logo_url` is a path on our own API |
| `company_logos` | `company_id` PK and FK (cascade), `content_type`, `data` (bytes), `source_url`, `width`, `updated_at` | One PNG per company, fetched from the company's own website |
| `jobs` | `id` PK, `company_id` FK, `source`, `external_job_id`, `title`, `description`, `city`, `country`, `country_code`, `region`, `work_mode`, `remote_policy`, `seniority`, `employment_type`, `salary_min/max`, `salary_min/max_annual`, `salary_period`, `salary_source`, `currency`, `posted_date`, `status` (default `open`), `apply_url`, `role_family`, `skillradar_score`, `content_hash`, `dedup_key`, `duplicate_sources` jsonb | Index `ix_jobs_region_status` on (`region`, `status`) |
| `jobs` freshness columns | `first_seen_at`, `last_seen_at`, `missed_runs` (default 0), `closed_at`, `closed_reason`, `closed_date`, `board_key` | `first_seen_at`, `last_seen_at` and `closed_date` come from `0001`. The other four arrived in `0019`. See [Job lifecycle](#job-lifecycle) |
| `skills` | `id` PK, `name` UQ, `category` | |
| `job_skills` | `id` PK, `job_id` FK, `skill_id` FK, `confidence`, `evidence_text`, `is_required`, `is_core` | Result of skill classification |

### Job sources, boards and ingestion

| Table | Key columns | Notes |
| --- | --- | --- |
| `job_sources` | `id` PK, `name` UQ, `provider`, `mode`, `base_url`, `country_scope`, `global_scope`, `enabled` (default false), `compliance_status` (default `needs_review`), `notes`, `last_run_at`, `last_success_at`, `last_failure_at` | Registry of ingestion sources. `compliance_status` values in code: `approved`, `needs_review`, `blocked`, `mock_only` |
| `company_boards` | `id` PK, `provider`, `board_id`, `company_name`, `region_hint`, `enabled` (default true), `notes`, `last_status`, `last_job_count`, `last_run_at`, `consecutive_failures`, `verified_at`, `last_complete_at`, `origin` (default `registry`), `review_status` (default `approved`) | UQ (`provider`, `board_id`). Boards found by discovery are saved with `origin=discovered`, `review_status=pending`, `enabled=false` until an admin approves them |
| `ingestion_runs` | `id` PK, `source`, `status`, `started_at`, `completed_at`, `jobs_found`, `jobs_created`, `jobs_updated`, `jobs_closed`, `jobs_reopened`, `complete`, `skipped_reason`, `board_key`, `error_message` | One row per board fetch |
| `ingestion_batches` | `id` PK, `trigger` (`scheduled`, catch-up or manual), `started_at`, `completed_at`, `status`, `boards_total/ok/failed/skipped/suspicious`, `jobs_seen/created/updated/closed/reopened`, `es_deleted` | One row per pass over all boards |
| `web_discovery_settings` | `id` PK, `user_id` FK UQ, `enabled` (default false), `updated_at` | A missing row means off |
| `web_discovery_log` | `id` PK, `user_id` FK, `provider`, `queries` jsonb, `result_count`, `created_at` | Queries and counts only. Results are not stored |

### Users and resumes

| Table | Key columns | Notes |
| --- | --- | --- |
| `users` | `id` PK (Supabase user id), `email`, `role` (`job_seeker`, `recruiter` or `admin`), `display_name`, `created_at` | |
| `resume_profiles` | `id` PK, `owner_user_id` FK, `original_filename`, `extracted_text`, `summary`, `seniority`, `target_roles`, `extracted_skills`, `years_experience`, `education`, `titles` (jsonb), `parser`, `label`, `is_primary`, `file_checks` jsonb, `created_at`, `updated_at` | `label`, `is_primary`, `updated_at` and `file_checks` arrived in `0022`. `file_checks` holds booleans and counts, never text |
| `job_recommendations` | `id` PK, `resume_profile_id` FK, `job_id` FK, `match_score`, `match_summary`, `missing_skills`, `recommended_actions` | |
| `resume_documents` | `id` PK, `user_id` FK, `resume_profile_id` FK, `kind` (`base` or tailored), `target_job_id` FK (set null), `target_role`, `title`, `variant` (default `en-GB`), `template`, `content` jsonb | Partial unique indexes: one tailored document per user and target job, one base document per user and profile |
| `rewrite_suggestions` | `id` PK, `user_id` FK, `document_id` FK (cascade), `path`, `section`, `before`, `after`, `reason`, `status`, `guardrail` jsonb, `mode` | |
| `career_role_preferences` | `id` PK, `user_id` FK, `role_id`, `state` (`pinned` or `hidden`) | UQ (`user_id`, `role_id`) |
| `study_plans` | `id` PK, `user_id` FK, `title`, `inputs` jsonb, `plan` jsonb, `mode` | |
| `learning_resources` | `id` PK, `skill_name`, `title`, `url`, `provider`, `type`, `level`, `is_free`, `language`, `est_hours`, `is_active`, `link_ok`, `link_checked_at` | UQ (`skill_name`, `url`) |
| `job_fit_feedback` | `id` PK, `user_id` FK, `job_id` FK, `verdict` (`good` or `bad`), `reason`, `job_role_family`, `job_seniority` | UQ (`user_id`, `job_id`). Holds job attributes only, never resume content |

### Applications, interview and documents

| Table | Key columns | Notes |
| --- | --- | --- |
| `job_applications` | `id` PK, `user_id` FK, `job_id` FK, `status` (default `saved`), `notes`, `applied_at`, `status_updated_at` | UQ (`user_id`, `job_id`). Rows with status `saved` are the saved jobs |
| `application_events` | `id` PK, `application_id` FK (cascade), `from_status`, `to_status`, `created_at` | Status history |
| `application_documents` | `id` PK, `application_id` FK (cascade), `user_id` FK, `kind`, `subject`, `body`, `mode`, `guardrail` jsonb | UQ (`application_id`, `kind`). Cover letter or recruiter email |
| `interview_preps` | `id` PK, `user_id` FK, `job_id` FK (set null), `application_id` FK (set null), `target_role`, `title`, `content` jsonb | |
| `interview_attempts` | `id` PK, `prep_id` FK (cascade), `user_id` FK, `question_key`, `answer`, `score`, `feedback` jsonb, `mode` | |

### Alerts, notifications and push

| Table | Key columns | Notes |
| --- | --- | --- |
| `job_alerts` | `id` PK, `user_id` FK, `name`, `criteria` jsonb, `is_active`, `last_checked_at` | |
| `notifications` | `id` PK, `user_id` FK, `kind`, `title`, `body`, `job_id` FK, `alert_id` FK (set null), `read_at`, `dedupe_key`, `link` | UQ (`user_id`, `alert_id`, `job_id`), and a partial unique index on (`user_id`, `dedupe_key`) where the key is set |
| `notification_settings` | `id` PK, `user_id` FK UQ, `push_enabled`, `in_app_enabled`, `quiet_start`, `quiet_end`, `timezone` (default `Europe/London`), `kinds` jsonb | |
| `push_devices` | `id` PK, `user_id` FK, `expo_token` UQ, `platform`, `last_seen_at`, `disabled_at`, `failure_count` | The token is a credential and is never logged or listed in full |
| `push_outbox` | `id` PK, `user_id` FK, `notification_id` FK (cascade), `device_id` FK (cascade), `status` (`pending`, `sent`, `dead`, `expired`), `attempts`, `next_attempt_at`, `ticket_id`, `last_error_class`, `sent_at`, `receipt_checked_at` | Sent only by the worker |

### SkillRadar Agent and extension

| Table | Key columns | Notes |
| --- | --- | --- |
| `agent_preferences` | `id` PK, `user_id` FK UQ, `enabled` (default false), `paused`, `titles`, `role_families`, `countries`, `cities`, `work_modes`, `employment_types`, `seniority`, `include_companies`, `avoid_companies`, `salary_floor`, `currency`, `needs_sponsorship`, `shortlist_size`, `timezone`, `use_ai`, `followup_days`, `profile_answers`, `last_shortlist_on` | Lists are jsonb |
| `agent_shortlist_items` | `id` PK, `user_id` FK, `job_id` FK (cascade), `run_date`, `rank`, `score`, `explanation` jsonb, `status` (default `pending`), `dismiss_reason`, `dismiss_note`, `decided_at` | UQ (`user_id`, `job_id`). Only the user's approval creates a tracked application |
| `agent_apply_packs` | `id` PK, `item_id` FK UQ (cascade), `user_id` FK, `resume_document_id` FK (set null), `cover_letter` jsonb, `recruiter_email` jsonb, `screening_answers` jsonb, `interview_link`, `guardrail` jsonb, `mode`, `edited_at` | One pack per shortlist item |
| `agent_activity` | `id` PK, `user_id` FK, `kind`, `item_id` FK (set null), `detail` jsonb | Audit trail. Detail holds job id, title and company, never CV text |
| `extension_pairings` | `id` PK, `user_id` FK, `code_hash` UQ, `expires_at`, `used_at` | Only the SHA-256 of the one-time code is stored |
| `extension_tokens` | `id` PK, `user_id` FK, `token_hash` UQ, `name`, `last_used_at`, `expires_at`, `revoked_at` | Only the SHA-256 is stored |

### Company reviews and recruiter searches

| Table | Key columns | Notes |
| --- | --- | --- |
| `company_reviews` | `id` PK, `company_id` FK, `user_id` FK, `source` (default `first_party`), `external_ref`, `relationship`, `period_year`, five ratings (`rating_culture`, `rating_work_life`, `rating_pay_benefits`, `rating_management`, `rating_growth`), `interview_rating`, `pros`, `cons`, `interview_notes`, `status` (`visible`, `hidden`, `pending`, `deleted`), `report_count`, `moderation_cleared_at` | UQ (`company_id`, `user_id`, `period_year`). Check constraints on ratings (1 to 5), relationship, status, and a user for first-party reviews. `user_id` is never serialised. A deleted review keeps a minimal marker (ratings and relationship become nullable) |
| `company_review_reports` | `id` PK, `review_id` FK (cascade), `reporter_user_id` FK, `reason` | UQ (`review_id`, `reporter_user_id`) |
| `saved_searches` | `id` PK, `user_id` FK, `name`, `request` jsonb | UQ (`user_id`, `name`). A recruiter's saved candidate search |

## Job lifecycle

A job has a `status` (default `open`). The freshness columns record how it closes. `missed_runs` counts consecutive complete fetches of its board that did not include it. `closed_at` and `closed_reason` are set when it closes. `ingestion_runs.jobs_reopened` and `ingestion_batches.jobs_reopened` count jobs that came back after closing. `make reindex-jobs` indexes open jobs only (`status = open`). The exact thresholds come from settings (`JOB_CLOSE_AFTER_MISSES`, `JOB_CLOSE_GRACE_HOURS`, `JOB_CLOSE_MAX_FRACTION`, `JOB_CLOSE_MIN_FETCH_FRACTION`, `JOB_STALE_AFTER_DAYS`) and are described, with the state diagram, in [`architecture.md`](architecture.md).

## Elasticsearch

| Index | Purpose | Key fields |
| --- | --- | --- |
| `jobs-v2` (read through the alias `jobs`) | Job search | `title` (text with a keyword sub-field), `description` (text), `company`, `city`, `country`, `country_code`, `region`, `work_mode`, `remote_policy`, `employment_type`, `role_family`, `skills` (keyword), `salary_min_annual`, `salary_max_annual`, `skillradar_score`, `posted_date`, and `embedding` |
| `candidate-profiles-v1` (alias `candidate-profiles`) | Recruiter people search | Defined in `app/services/people_search.py` |

`embedding` is a `dense_vector` with `index: true` and cosine similarity. Its dimension is `SEARCH_EMBEDDING_DIM` (default 384), produced by the local `BAAI/bge-small-en-v1.5` model. The vector is excluded from returned documents. Only the vector is stored, never the text it was computed from.

Keyword (BM25) and vector (kNN) search are two separate Elasticsearch queries, fused in the API by `services/api/app/services/hybrid_search.py`, because the RRF retriever is not in the Elasticsearch Basic tier. `make reindex-jobs` builds `jobs-v2` with embeddings and swaps the `jobs` alias. PostgreSQL remains the system of record, and Elasticsearch can be rebuilt from it.

## Migration history

All files are in `services/api/alembic/versions`. The revision id of `0009` is `0009_app_documents_interview`. Every other revision id equals its file name without `.py`.

| Revision | Adds |
| --- | --- |
| `0001_initial_schema` | `companies`, `skills`, `jobs`, `resume_profiles`, `ingestion_runs`, `job_skills`, `job_recommendations` |
| `0002_job_sources` | `job_sources` |
| `0003_users_and_roles` | `users`; `resume_profiles.owner_user_id`, `years_experience`, `education`, `titles`, `parser` |
| `0004_job_seeker_flow` | `job_applications`, `application_events`, `job_alerts`, `notifications` |
| `0005_saved_searches` | `saved_searches` |
| `0006_market_jobs` | Region, work mode and annual salary columns and `dedup_key`, `duplicate_sources` on `jobs`; `company_boards` |
| `0007_skill_development` | `learning_resources`, `study_plans` |
| `0008_resume_tools` | `resume_documents`, `rewrite_suggestions` |
| `0009_app_documents_interview` | `application_documents`, `interview_preps`, `interview_attempts` |
| `0010_agent_core` | `agent_preferences`, `agent_shortlist_items`, `agent_apply_packs`, `agent_activity` |
| `0011_notifications_push` | `notifications.dedupe_key`, `notifications.link`; `notification_settings`, `push_devices`, `push_outbox` |
| `0012_extension_auth` | `extension_pairings`, `extension_tokens` |
| `0013_companies_reviews` | `companies.normalized_name`, `origin`, `facts`; `company_reviews`, `company_review_reports` |
| `0014_schema_baseline_alignment` | Aligns migration-built databases with the models: missing indexes, NOT NULL columns, unique indexes |
| `0015_review_tombstone` | Review status `deleted` and `moderation_cleared_at` |
| `0016_review_tombstone_marker` | Ratings and relationship on `company_reviews` become nullable, so a deleted review keeps a minimal marker |
| `0017_company_logos` | `companies.logo_*` columns; `company_logos` |
| `0018_career_role_preferences` | `career_role_preferences` |
| `0019_job_freshness` | `jobs.closed_at`, `closed_reason`, `missed_runs`, `board_key`; `ingestion_runs` board and reconcile columns; `company_boards.last_complete_at`, `origin`, `review_status`; `ingestion_batches` |
| `0020_web_discovery` | `web_discovery_settings`, `web_discovery_log` |
| `0021_job_fit_feedback` | `job_fit_feedback` |
| `0022_resume_management` | `resume_profiles.label`, `is_primary`, `updated_at`, `file_checks`; the newest resume of each user becomes primary |

Run migrations with `make db-migrate`. How the runner treats old `create_all` databases is in [`build-guide.md`](build-guide.md#migrations).
