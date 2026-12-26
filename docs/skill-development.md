# Skill development

Job seekers can see which skills the market asks for, compare them with their resume, and get a week by week study plan built from a checked catalog of learning resources.

## Skill demand (`GET /skills/demand`, job seeker only)

- Uses the user's latest resume profile. Without one the API returns 404 "Resume profile not found".
- Candidates are the 300 most recent open, real-source jobs (optionally `region=uk|eu|all`) that share a skill or role family with the resume. Each is scored with the existing `explain_match`. The top `top_n` (default 50, max 100) are the matching jobs.
- Per skill the response gives `count`, `pct`, `required_count`, `core_count`, `user_has` (case-insensitive match against resume skills) and `gap_score`. `gap` lists skills the user lacks, ordered by `gap_score = count * mean skill weight`.

## Learning resource catalog

- Table `learning_resources`: `skill_name` (a `SKILL_CATALOG` key), title, `url`, provider, type (docs, course, certification, practice, video, tutorial, book), level, `is_free`, language, `est_hours`, `is_active`, `link_ok`, `link_checked_at`. `(skill_name, url)` is unique.
- Seed file: `services/api/app/data/learning_resources.json`. It has at least 2 free resources for each of the 25 taxonomy skills. Paid items are allowed (at most 1 per skill) and flagged `is_free=false`. Load it with `make seed-resources` (idempotent upsert by skill and URL).
- Admin API (role `admin`): `GET/POST /admin/learning-resources`, `PATCH/DELETE /admin/learning-resources/{id}`, `POST /admin/learning-resources/seed`. Signed-in users read the active catalog with `GET /learning-resources` (filters `skill`, `is_free`, `type`, `level`, `language`).
- Link checks: `python -m app.scripts.verify_resource_urls [--no-db]` sends HEAD, then GET on 403, 405 or 501, with the ingestion User-Agent, following redirects, 1 s between requests. It stores `link_ok` when the database is reachable. A weekly GitHub workflow (`link-check.yml`) repeats the check. An offline pytest validates the seed file (https only, known skills, minimum free count, no duplicate pairs).
- No resource is invented. Plans only use catalog rows or clearly marked suggestions.

## Study plans (`/study-plans`, job seeker only)

`POST /study-plans` inputs: `target_job_ids` (max 5) or `target_role` (a known role family, never both), `weeks` 2 to 12 (default 6), `hours_per_week` 1 to 40 (default 5), `free_only` (default true), `use_ai` (default true). With neither target, the plan uses the user's overall gap. A resume is required. Plans are stored per user (another user's plan returns 404). `GET /study-plans`, `GET /study-plans/{id}` and `DELETE /study-plans/{id}` complete the set.

**Rules planner (always runs first, and is the fallback).** Gap skills (at most 12) are ordered by priority. Each skill gets its first two catalog resources, ordered by type (docs, course, practice, certification, tutorial, video, book), then level, then id. A skill's hours come from the first resource's `est_hours` (default 6 h). Skills fill weeks in sequence at `hours_per_week`. Skills that do not fit go to `deferred_skills`. Skills with no catalog resource go to `uncovered_skills`.

**AI layer.** With `use_ai` the local model (Ollama, via `get_llm_provider()`) is asked first, then the cloud fallback if configured. The prompt holds skill names and lines of `id/skill/title` for up to 4 catalog resources per gap skill, passed through `redact_text`. No resume text is sent. Validation is strict: every `resource_id` must be in the offered set or it is dropped. Free-form items are accepted only as suggestions with `url=null` and `is_suggestion=true`, shown with a "Suggestion, no verified link" tag. An accepted AI plan must contain at least one catalog resource. Any provider error, invalid JSON or empty result falls back to the rules plan. The response `mode` is `"ai"` or `"rules"`.

## Where it appears

Web: `/skills` (demand and gap) and `/study-plans` (create, list, view with week cards and free or paid badges). Mobile: the Skills tab. Both are visible to job seekers only.

## Not verified

The AI path against a real Ollama or cloud model (tests use fake providers), plan quality on real ingested data, and long-term stability of the seeded URLs (checked once, and sites may treat bots differently from browsers).
