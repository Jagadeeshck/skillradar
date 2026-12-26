import { buildCandidateSearchRequest, type CandidateSearchHit, type CandidateSearchRequest } from "@skillradar/shared";

export type SearchForm = { keyword: string; skills: string; country: string };

export const EMPTY_SEARCH_FORM: SearchForm = { keyword: "", skills: "", country: "" };
export const MOBILE_PAGE_SIZE = 10;

export function splitTerms(value: string): string[] {
  return value.split(",");
}

/** Read-only mobile search: keyword plus include filters for skills and country. */
export function toSearchRequest(form: SearchForm, searchAfter?: unknown[] | null): CandidateSearchRequest {
  return buildCandidateSearchRequest({
    query: form.keyword,
    filters: {
      skills: { include: splitTerms(form.skills), operator: "and" },
      countries: { include: splitTerms(form.country) },
    },
    page_size: MOBILE_PAGE_SIZE,
    search_after: searchAfter ?? null,
  });
}

export function hitSubtitle(hit: CandidateSearchHit): string {
  const role = [hit.current_title, hit.current_company].filter(Boolean).join(" at ");
  const place = [hit.city, hit.state, hit.country].filter(Boolean).join(", ");
  return [role, place].filter(Boolean).join(" · ");
}

export function describeSearchError(status: number | undefined): string {
  return status === 503 ? "Search service unavailable" : "Could not run the search.";
}
