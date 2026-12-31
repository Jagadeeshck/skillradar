import { formatFractionPercent, type CompanyListItem, CompanyReviewSummary } from "@skillradar/shared";
export const COUNTRY_CHIPS = [
  { value: "", label: "All" },
  { value: "GB", label: "UK" },
  { value: "IE", label: "Ireland" },
  { value: "DE", label: "Germany" },
  { value: "NL", label: "Netherlands" },
  { value: "FR", label: "France" },
  { value: "ES", label: "Spain" },
] as const;
/** Query for the list call. Empty values are dropped so the URL stays short. */
export function companyListQuery(search: string, country: string, offset = 0): { q?: string; country?: string; limit: number; offset: number } {
  const q = search.trim().slice(0, 100);
  return { ...(q ? { q } : {}), ...(country ? { country } : {}), limit: 30, offset };
}
export function remoteText(share: number): string {
  return `${formatFractionPercent(share)} remote`;
}
export function companySubtitle(company: Pick<CompanyListItem, "open_jobs" | "remote_share" | "countries">): string {
  const jobs = `${company.open_jobs} open ${company.open_jobs === 1 ? "job" : "jobs"}`;
  return [jobs, remoteText(company.remote_share), company.countries.join(", ")].filter(Boolean).join(" · ");
}
/** Reviews are only summarised once the API reports enough of them; below that the count is shown instead. */
export function reviewText(summary: Pick<CompanyReviewSummary, "count" | "thin" | "overall"> | null | undefined, minCount = 5): string {
  if (!summary) return `Not enough reviews yet (0 of ${minCount})`;
  if (summary.thin || summary.overall == null) return `Not enough reviews yet (${summary.count} of ${minCount})`;
  return `${summary.overall.toFixed(1)} of 5 from ${summary.count} reviews`;
}
export function appendUnique(current: CompanyListItem[], next: CompanyListItem[]): CompanyListItem[] {
  const seen = new Set(current.map((company) => company.id));
  return [...current, ...next.filter((company) => !seen.has(company.id))];
}
