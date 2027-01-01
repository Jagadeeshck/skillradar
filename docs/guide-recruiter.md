# User guide: recruiter
This guide shows how to use SkillRadar as a recruiter. It was checked against `apps/web`, `apps/mobile` and `services/api`. The recruiter feature is a proof of concept. It searches **synthetic candidate profiles only**, and anything not built is left out.
## What the recruiter role can do
| Area | Available to recruiters |
|---|---|
| Candidate search (`/recruiter/search`) | Yes. Recruiter role only. |
| Saved searches | Yes, up to 25 per recruiter. |
| Market (`/`), Jobs (`/jobs`), Companies (`/companies`) | Yes. These pages are public. |
| Profile (`/profile`) | A plain account card. The job seeker tools (resume, fit scores) are for job seekers only. |
| Resumes, agent, applications, alerts | No. These are job seeker features. |
| Ingestion and board approval | No. Administrators only (see [`guide-admin.md`](guide-admin.md)). |
The web sidebar for a recruiter shows: Market, Jobs, Companies, Profile and Candidate search. The phone app shows Market, Jobs, Search and Profile.
## Synthetic data only
- Every candidate card carries a **Synthetic data** label. The search page says "No real candidate data is used."
- The local setup loads four made-up candidates with `make people-search-poc`. Do not load real resumes or profiles unless the data is authorised for your environment and the retention and security controls in the README are in place.
- Candidate PII does not belong in saved search names.
- Job seekers' resumes are not searchable by recruiters. They are private to the job seeker.
## Getting a recruiter account
Recruiter self-signup is **off by default**, so the sign-up form offers only **Job seeker**.
- On a deployment that allows it (three matching settings are switched on, see [`auth-and-roles.md`](auth-and-roles.md)), the sign-up form shows a **Recruiter** option. The role cannot be changed afterwards.
- Otherwise an administrator grants the role to an existing account (see [`guide-admin.md`](guide-admin.md#granting-a-role)). Sign out and in again afterwards.
- On a developer's machine, `make up` also creates a local-only demo recruiter login, `demo.recruiter@example.com`. Its password is a documented default in `.env.example`. It is for local use only. Never reuse it, and never set it on a hosted deployment.
- There is no recruiter vetting in the product.
After you sign in on the web, a recruiter lands on `/dashboard`. A new recruiter who signs up lands on `/jobs`.
## Searching candidates (web)
Open **Candidate search**. The filter form is on the left, results on the right.
1. **Keywords**: free text, up to 500 characters.
2. **Page size**: 1 to 100, default 25.
3. **Experience** ranges: total years of experience, years at current company, years in industry, years in current role. A minimum above the maximum is swapped for you, and negative values become 0.
4. **Location radius**: latitude, longitude and a radius in miles (1 to 100).
5. **Filter groups**. Each group has **include** terms, **exclude** terms, an **Operator** (OR or AND) and a **Match** mode. Type a term and press Enter to add it.
6. Choose **Search**.
The groups are: companies, titles, skills, countries, states, cities, schools, degrees, industries, certifications, security clearances, employment types, languages and work authorizations.
How filters behave:
- Include terms combine with the operator. Any exclude term removes the candidate.
- Match modes are exact, phrase, prefix and fuzzy. The default is exact.
- Up to 100 include terms and 100 exclude terms per group.
Reading the results:
- The result line shows the number of candidates, the page and the time taken. "At least" appears when the count is a lower bound, and "partial results (timed out)" appears if the search timed out.
- Each card shows the name, headline, current title and company, place, years of experience, up to ten skills and up to three highlighted snippets.
- The **Facets** panel lists common values. Click a value to include it. Use the **×** button or shift-click to exclude it.
- **Previous** and **Next** page through the results.
- If the search service is down, the page shows "Search service unavailable".
## Saved searches
- In **Saved searches**, type a name under **Name this search** (up to 120 characters) and choose **Save current**.
- Click a saved name to load it. Choose **Delete** to remove it.
- You can keep 25 saved searches. Names must be unique. Otherwise the page says "You can save at most 25 searches. Delete one first." or "A saved search with that name already exists."
- Saved searches are yours only. Another user cannot read them.
- Page cursors are not stored with a saved search.
## Searching on the phone
The **Search** tab is read-only and simpler than the web page. It has **Keyword**, **Skills (comma separated, all required)** and **Country** fields, a **Search** button and **Next page**. It has no facets and no saved searches.
## Using the jobs pages as a recruiter
**Jobs**, **Companies** and **Market** show the same public job data as everyone sees. A job's source is a public company career board (Greenhouse, Lever, Ashby, SmartRecruiters or Workable). How those jobs arrive is described in [`guide-admin.md`](guide-admin.md#how-jobs-get-from-discovery-to-the-board).
## How a candidate search runs
```mermaid
sequenceDiagram
    autonumber
    actor R as Recruiter
    participant W as Web app
    participant A as SkillRadar API
    participant E as Elasticsearch<br/>(candidate-profiles)
    R->>W: Filters and keywords, choose Search
    W->>A: Search request with the recruiter's session
    A->>A: Check the role is recruiter
    A->>E: Query with include and exclude filters and facets
    E-->>A: Hits, highlights, facet counts
    A-->>W: Results page
    W-->>R: Candidate cards marked Synthetic data
```
The role check returns 403 for job seekers and for administrators. The candidate index is a separate Elasticsearch index from the jobs index. More detail: [`recruiter-search.md`](recruiter-search.md) and [`people-search-platform.md`](people-search-platform.md).
## Limits
- This is a foundation. It has no tenant isolation, audit log or rate limiting, and the relevance of semantic ranking is unproven.
- The search runs against Elasticsearch. The automated tests replace it with a stand-in, so a full run against a real index is checked by hand (see [`testing.md`](testing.md)).
