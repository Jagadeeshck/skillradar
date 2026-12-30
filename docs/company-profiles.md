# Company profiles and reviews

## Where the company list comes from
`GET /companies` is derived from jobs. A company appears when it has at least one open job from a live source (`app/services/job_origin.py`: greenhouse, lever, ashby, smartrecruiters, workable, adzuna, remoteok). Demo and mock companies are hidden by default; an admin can pass `origin=all`. The earlier Companies page showed a hard-coded array of six names and never called the API.

The response keeps the old `CompanyRead` fields and adds `open_jobs`, `remote_share`, `role_mix` (top 3), `top_skills` (top 5), `cities` (top 3), `countries`, `salary` and `reviews`. `X-Total-Count` carries the total for paging. Filters: `q`, `country`, `work_mode`, `role_family`, `skill`, `min_salary`; `sort` is `open_jobs`, `name` or `remote_share`; `limit` is at most 100. Counts reflect the jobs that match the filters. Salary appears only when at least `MIN_SALARY_SAMPLE` jobs of one currency disclose pay.

Related routes: `GET /companies/graph` (up to 300 companies, top 6 skills each, city groups with coordinates from `app/data/cities.json`; jobs in cities missing from that table are counted in `unmapped_jobs`), `GET /companies/{id}/profile`, and `GET /companies/recommended` (job seekers only).

## Company identity
Both company get-or-create helpers used `ilike` on the raw name, so `Elastic` and `Elastic N.V.` became two rows and `%` or `_` acted as wildcards. They now share `app/services/companies.py`: names are normalized (case, punctuation, trailing ltd, limited, gmbh, n.v., b.v., plc, inc, sa, ag, llc) and compared with `=`. `companies.origin` upgrades from demo to live when a live-source job is attached. `normalized_name` is indexed but not unique, so duplicates can be reported before they are merged.

Backfill after migration 0013 (dry-run by default, writes nothing):
```bash
make backfill-companies                    # report
make backfill-companies ARGS=--apply       # fill normalized_name and origin, set hq_country, merge duplicates
```
Merging moves jobs and reviews to the lowest company id and deletes the emptied duplicate.

## Sourcing decision
- Glassdoor, Indeed and LinkedIn are not scraped. Their terms forbid it, and the project rule is no scraping of those sites.
- Reviews are first-party: written by SkillRadar users.
- Benefits come from the company's own job descriptions (`app/services/benefits.py`): a closed taxonomy of pension, leave, remote policy, equity, learning budget, parental leave, health, flexible hours and bonus. A benefit is shown only when at least 2 of the company's open jobs, or at least 20% of them, mention it, with one short evidence snippet (contact details redacted).
- UK gender pay gap data: offline CSV import (`python -m app.scripts.import_pay_gap CSV [--apply]`, dry-run by default) into `companies.facts['gender_pay_gap']`, matched by normalized name, latest reporting year kept. The data is published under the Open Government Licence v3.0. The column names in the importer (`EmployerName`, `DiffMeanHourlyPercent`, `DiffMedianHourlyPercent`, `DiffMeanBonusPercent`, `DiffMedianBonusPercent`, `MaleBonusPercent`, `FemaleBonusPercent`, `DueDate`, `DateSubmitted`) match the header of the live file at `https://gender-pay-gap.service.gov.uk/viewing/download-data/<year>`, checked on 2026-12-29 against the 2025 file (27 columns, also `EmployerId`, `CompanyNumber`, `CurrentName`). Dates in that file are `YYYY/MM/DD HH:MM:SS`, which the importer parses. Matching is by normalized name only; `CompanyNumber` is not used yet. Check the header row of your download before the first `--apply`.
- Companies House (optional): `COMPANIES_HOUSE_API_KEY` is empty by default and the client returns nothing without it. With a key it reads company status, incorporation date and SIC codes into `facts['companies_house']`. The free API terms and rate limits were not checked for the same reason; read them at developer.company-information.service.gov.uk before enabling it.

## Reviews and privacy
Routes: `POST /companies/{id}/reviews` (job seeker or admin), `GET /companies/{id}/reviews`, `GET` and `DELETE /companies/{id}/reviews/mine` (soft delete), `POST /company-reviews/{id}/report` (any signed-in user), and admin `GET /admin/company-reviews?status=pending|hidden|visible`, `POST /admin/company-reviews/{id}/hide` and `/unhide`.

- `user_id` is stored for the daily limits and the one-review rule only. No response contains it, and public items show relationship, year, ratings and text, nothing finer than the year.
- Logs carry the review id hashed with `stable_hash`, never text, user ids or emails.
- Free text (pros, cons, interview notes, at most 1000 characters each) is rejected with 422 when it contains an email, phone number, URL or `@handle`.
- One review per user per company per calendar year (409). The year is set by the server. At most `REVIEW_MAX_PER_DAY` (5) reviews and `REVIEW_MAX_REPORTS_PER_DAY` (20) reports per user per 24 hours (429), counted in the database because Redis is optional.
- Thresholds: with fewer than `REVIEW_MIN_COUNT` (5) visible reviews only `{count, thin: true}` is returned and no text. Interview ratings need 5 interview ratings of their own.
- Moderation: each user can report a review once. Only reports from qualified reporters count toward auto-hide: distinct accounts at least `REVIEW_REPORTER_MIN_AGE_DAYS` (7) old. Reports from newer accounts are stored but never move a review. At 3 distinct qualified reporters a visible review becomes `pending` (never `hidden`) and drops out of aggregates until an admin hides or unhides it in `GET /admin/company-reviews?status=pending`. An admin unhide sets `moderation_cleared_at`, and later reports never auto-hide that review again. Hidden and deleted reviews cannot be reported.
- Deleting your reviews is a soft delete (migrations `0015_review_tombstone` and `0016_review_tombstone_marker`). The row stays as a minimal marker: `user_id`, `company_id`, `period_year`, `created_at` and status `deleted`. All ratings, the relationship, pros, cons and interview notes are set to null. The marker keeps the one-review-per-company-per-year rule (posting again the same year returns 409 `already_reviewed_this_year`) and the 24-hour cap, so delete and repost cannot dodge either. It is excluded from aggregates, `/mine`, the moderation queue and every public list, so it is never shown. The marker must be removed when the account is deleted: SkillRadar has no account-deletion route yet, so whatever deletes a user must also delete that user's `company_reviews` rows. The downgrade removes markers and their reports.

## Import-ready model, no importer
`company_reviews.source` (default `first_party`) and `external_ref` exist so licensed or user-provided data could be added later. `user_id` is nullable, but a CHECK requires it when `source='first_party'`, and aggregates count only `first_party` rows. No importer, endpoint or UI exists. Importing third-party review data stays out of scope until a licence for it exists.

## Recommended for you
`GET /companies/recommended?limit=` ranks companies with live open jobs for the caller. Up to 300 recent live jobs are scored against the latest resume with `matching.explain_match`. Per company: 70% of the mean top-3 fit, up to 10 points for benefits seen in those jobs, up to 10 for the employee rating (only when the review threshold is met, otherwise 0 and `review_data` is `thin`), and 10 when the company has jobs in a preferred country or work mode from the agent preferences. A user without a resume gets an empty list and `needs_resume: true`.

## Web and mobile UI

`/companies` is a server page that reads its filters from the URL (`q`, `country`, `work_mode`, `role_family`, `skill`, `min_salary`, `view`, `page`) and calls `GET /companies` and `GET /companies/graph`. A filter change is a navigation, so every state is linkable. Three views share the same data:

- **Map**: a dark MapLibre GL map on OpenFreeMap / OpenMapTiles vector tiles (`https://tiles.openfreemap.org/styles/dark`, no API key). Each company is a round logo badge with a thin ring, a green "hiring" dot and its name beside it. The three busiest companies in a city get larger badges and a callout pill such as "Mistral AI · 29 roles". Zoomed out, nearby cities cluster into one bubble (largest city's top hirer, role count, "London +2"); at zoom 8 and above each city opens into its company badges on concentric rings, so clusters separate as you zoom in. A floating card shows the selected city (or all cities): companies hiring, open roles and a ratio to the next busiest city ("London has 4.3x the roles of Berlin"), all computed from our own jobs. Click a bubble to zoom in and list its companies. Browsers without WebGL get the earlier SVG bubble map (d3-geo over bundled Natural Earth data, works offline).
- **Network**: Cytoscape (cose layout, deterministic start positions) with round logo badges, linking up to 300 companies to their top 6 skills. Labels show for the top 15 companies, all skills, and the hovered neighbourhood. Clicking a company opens its profile.
- **Table**: logo badge beside each name; the accessible alternative, always rendered under the map and the network, 50 rows per page.

Signed-in job seekers also see "Recommended for you" (`GET /companies/recommended`) with reasons, a "review data is thin" label, and a link to `/resume` when no resume exists. `/companies/[id]` shows facts, role mix, skills, locations, contract mix, a 12-week hiring chart, benefits with evidence, HR facts (only when stored, with source and licence), open roles, and reviews. Below 5 reviews it shows "Not enough reviews yet (n of 5)" and no text. Job seekers can write or delete reviews and any signed-in user can report one. Public review items now include the review `id` (not the author) so they can be reported.

Mobile has a searchable list with a country chip (`apps/mobile/app/companies.tsx`, opened from the Market tab) and a read-only profile. The map and network are web only.

See also: [`semantic-search.md`](semantic-search.md) for hybrid job search and the resume fit used by recommended companies, and [`job-seeker-flow.md`](job-seeker-flow.md) for the generated profile.

## Company logos
Logos make the map, network and table easier to scan. Owner decision: they come only from each company's own website and are cached in our own storage. There is no third-party logo API (Clearbit is shut down; Logo.dev and the Google favicon service are not used) and the browser never loads an image from a company's site.

- **Fetch** (`app/services/logo_fetch.py`): reads the company's `website`, honours its `robots.txt` for the home page and for every icon URL (each origin's own robots.txt, including another host or a redirect target), and looks for `apple-touch-icon`, `<link rel="icon">` (with `sizes`) and `og:image`, then `/favicon.ico`. If robots.txt disallows the site, nothing is fetched and the attempt is marked failed. Up to four candidates are downloaded and the best is kept: the highest resolution among roughly square images. A wide `og:image` is used only when nothing squarer exists.
- **Politeness**: User-Agent `SkillRadar-logo-fetch/1.0`, 8 second timeout, 512 KB page limit (a larger page is read up to that point, since icons are in the head), 1 MB image limit, at least 1.5 seconds between requests to one host, two retries with 1 s and 2 s backoff on timeouts, 429 and 5xx. A robots.txt that answers 5xx or 429 means the page is not crawled; a missing one (404) allows it.
- **Safety**: only http(s) on ports 80 and 443, no credentials in URLs. Every host (and every redirect, up to 3) is resolved first and refused if any address is private, loopback, link-local, multicast, reserved or otherwise not global. Images are decoded with Pillow (PNG, JPEG, WebP, GIF, ICO, BMP only), centred on a transparent square, scaled to at most 128 px and re-encoded as PNG with no metadata. SVG is rejected, so no script can reach a browser. Known limit: the HTTP client resolves the name again when it connects, so a DNS answer that changes between the check and the connection is not caught.
- **Storage and serving**: the PNG is stored in `company_logos` (migration `0017_company_logos`) and served by `GET /companies/{id}/logo` with `Cache-Control: public, max-age=86400`, `nosniff` and a locked-down CSP. `companies.logo_url` holds our own path with a short content hash (`/companies/12/logo?v=ab12cd34`), so a changed logo busts the cache. `logo_status` is `none`, `ok`, `failed` or `skipped` (no website), with `logo_attempts` and `logo_attempted_at`. The list, graph and profile responses carry `logo_url`.
- **No hammering**: a failed company is retried after 1, 2, 4... days (at most 30). A good logo is refreshed after 90 days. If a refresh fails, the existing logo stays.
- **Backfill**: `make backfill-logos` (`ARGS="--limit 25 --force"`; `--queue` sends it to the worker). The Celery task `skillradar.backfill_company_logos` also runs once a day from beat for companies that are due, so new companies get a logo without a manual step. Apply the migration first (`make db-migrate`, or it runs at API start unless `DB_AUTO_MIGRATE=false`).
- **Fallback**: a company with no logo, or whose image fails to load, shows a coloured initials badge in the brand gradient (indigo `#6366F1` to cyan `#06B6D4`). It is never an empty circle.

### Trademarks and takedown
Company logos are trademarks of their owners. SkillRadar shows them only to identify companies that are hiring, and does not imply endorsement. A company that wants its logo removed (or replaced by the initials badge) can ask KJC InfoTech Limited through the contact channels listed in the repository; we remove it on request. An owner can clear one with `UPDATE companies SET logo_url = NULL, logo_status = 'skipped'` plus `DELETE FROM company_logos WHERE company_id = ...`.

### Map tiles and attribution
Tiles come from the public OpenFreeMap service (`tiles.openfreemap.org`). Its terms (as read when this was written; check them again before a public launch) allow use without an API key, with attribution; the demo uses ordinary map viewing, not bulk or offline downloads. The map shows "© OpenFreeMap © OpenMapTiles © OpenStreetMap contributors" with links in its bottom-right corner, and that line must stay visible. OpenFreeMap is a free service with no uptime promise: if tiles fail the map shows the company badges on a plain dark background with a notice. The viewer's browser contacts `tiles.openfreemap.org`, which sees the request IP and referrer. Self-hosting tiles is the alternative if that becomes a concern.

### Screenshots to capture
For the demo evidence folder: the dark map zoomed out (clusters, header card), the same map zoomed to London (badges, name labels, callout pills), a company with no logo showing the gradient initials badge, the network view with badges, and the table with badges. Use synthetic or already public demo data only.
