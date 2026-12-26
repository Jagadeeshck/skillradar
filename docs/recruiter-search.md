# Recruiter search
Recruiters search candidates through `/recruiter/search` on the web and a read-only Search tab on mobile. The API is `POST /people-search/query` (see [`people-search-platform.md`](people-search-platform.md)). All data is synthetic.
## Synthetic data only
Only synthetic candidate records may be indexed and searched in this repository (`make people-search-poc` loads four). Do not load real resumes or profiles unless the data is authorised for the environment and the retention and security controls in the README are in place.
## Getting the recruiter role locally
Self-signup is off by default. Sign up as a job seeker, copy the user id (Supabase Studio at <http://localhost:54323>, or `GET /me`), then:
```bash
make grant-role USER_ID=<uuid> ROLE=recruiter
```
Sign out and in again. Alternatively set `ALLOW_RECRUITER_SELF_SIGNUP=true`, `NEXT_PUBLIC_ALLOW_RECRUITER_SIGNUP=true` and `EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP=true` to see the recruiter option on signup. Admins get 403 on people-search routes.
## Web walkthrough
1. Open `/recruiter/search` (nav item shown to recruiters).
2. Enter a free-text query and add filters per field: companies, titles, skills, countries, states, cities, schools, degrees, industries, certifications, security clearances, employment types, languages and work authorizations (14 filter fields), plus year ranges and a geo radius.
3. Run the search. Results show highlights and skill facets. Selecting a facet value adds it to Include; moving it between Include and Exclude is case-insensitive.
4. Page with Next and Previous.
5. Save the search with a name; load or delete saved searches from the saved list.
## Filter semantics
- Each field has `include`, `exclude`, an `operator` (`or` default, or `and`) and a `match_mode` (`exact` default, `phrase`, `prefix`, `fuzzy`). Include terms combine with the operator; any exclude term removes the candidate.
- Range fields (`total_years_experience`, `years_at_current_company`, `years_in_industry`, `years_in_current_role`) take `minimum` and `maximum`. The API rejects minimum above maximum; the web builder swaps a reversed range and clamps negative years to 0.
- `geo_radius`: latitude, longitude, radius 1 to 100 miles.
- Up to 100 include and 100 exclude terms per field, query up to 500 characters.
## Pagination
`page_size` 1 to 100 (default 25) with `search_after` cursors (3-element sort values). The web client keeps a stack of cursors; Previous re-runs the query with the stored cursor and does not cache pages.
## Saved searches
| Route | Behaviour |
|---|---|
| `GET /people-search/saved`, `POST /people-search/saved` | List, create |
| `GET`, `PUT`, `DELETE /people-search/saved/{id}` | Read, replace, delete |
Schema: `name` (1 to 120 characters, trimmed, unique per user) and `request` (a candidate search request). The stored request omits `search_after` and `semantic_query_vector`. Limit: 25 per user. Errors: 409 `saved_search_limit_reached`, 409 `saved_search_name_taken`, 404 for another user's id, 403 for non-recruiters. The web UI saves, loads and deletes; replace (`PUT`) exists in the API and client only.
Saved searches are user data, owned by the recruiter. Do not put candidate PII in names.
## Mobile scope
The mobile Search tab (recruiter only) is read-only and simpler than the web: keyword, skills (all required) and country, results with a Next page button. It has no facets, saved searches, or export.
## Limits
This is the Phase 0/2 foundation: no tenant isolation, audit log or rate limiting, and semantic relevance is unproven. Elasticsearch-backed search was not exercised by the automated tests, which mock the search service.
