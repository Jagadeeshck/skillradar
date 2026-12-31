import { formatFractionPercent, type CompanyGraphCity } from "@skillradar/shared";
export const COMPANY_VIEWS = ["map", "network", "table"] as const;
export type CompanyView = (typeof COMPANY_VIEWS)[number];
export const PAGE_SIZE = 50;
const FILTER_KEYS = ["q", "country", "work_mode", "role_family", "skill", "min_salary"] as const;
export type CompanyFilterKey = (typeof FILTER_KEYS)[number];
export type CompanyFilterValues = Record<CompanyFilterKey, string>;
const COUNTRIES = ["GB", "IE", "DE", "NL", "FR", "ES", "PT", "IT", "BE", "CH", "AT", "SE", "DK", "NO", "FI", "PL", "CZ"];
const WORK_MODES = ["remote", "hybrid", "onsite"];
export const COUNTRY_NAMES: Record<string, string> = {
  GB: "United Kingdom", IE: "Ireland", DE: "Germany", NL: "Netherlands", FR: "France", ES: "Spain", PT: "Portugal", IT: "Italy", BE: "Belgium",
  CH: "Switzerland", AT: "Austria", SE: "Sweden", DK: "Denmark", NO: "Norway", FI: "Finland", PL: "Poland", CZ: "Czechia",
};
export const COUNTRY_CHOICES = COUNTRIES.map((code) => ({ value: code, label: COUNTRY_NAMES[code] ?? code }));
function first(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value)?.trim() ?? "";
}
/** Reads filters from searchParams and drops anything the API would reject. */
export function parseCompanyParams(searchParams: Record<string, string | string[] | undefined>): { filters: CompanyFilterValues; view: CompanyView; page: number } {
  const country = first(searchParams.country).toUpperCase();
  const workMode = first(searchParams.work_mode).toLowerCase();
  const salary = Number(first(searchParams.min_salary));
  const view = first(searchParams.view) as CompanyView;
  const page = Math.floor(Number(first(searchParams.page)));
  return {
    filters: {
      q: first(searchParams.q).slice(0, 100),
      country: COUNTRIES.includes(country) ? country : "",
      work_mode: WORK_MODES.includes(workMode) ? workMode : "",
      role_family: first(searchParams.role_family).slice(0, 150),
      skill: first(searchParams.skill).slice(0, 100),
      min_salary: Number.isFinite(salary) && salary > 0 ? String(Math.round(salary)) : "",
    },
    view: COMPANY_VIEWS.includes(view) ? view : "map",
    page: Number.isFinite(page) && page > 0 ? Math.min(page, 100) : 0,
  };
}
/** Query for the API list call: one page of PAGE_SIZE companies, busiest first. */
export function listQuery(filters: CompanyFilterValues, page: number): Record<string, string | undefined> {
  return { ...filters, sort: "open_jobs", limit: String(PAGE_SIZE), offset: String(page * PAGE_SIZE) };
}
export function hrefFor(filters: CompanyFilterValues, view: CompanyView, page = 0): string {
  const params = new URLSearchParams();
  FILTER_KEYS.forEach((key) => {
    if (filters[key]) params.set(key, filters[key]);
  });
  if (view !== "map") params.set("view", view);
  if (page > 0) params.set("page", String(page));
  return params.toString() ? `/companies?${params.toString()}` : "/companies";
}
export function hasFilters(filters: CompanyFilterValues): boolean {
  return FILTER_KEYS.some((key) => Boolean(filters[key]));
}
/** Indigo for the smallest city to cyan for the largest. */
export function cityColour(jobs: number, maxJobs: number): string {
  const t = maxJobs > 0 ? Math.min(1, Math.sqrt(jobs / maxJobs)) : 0;
  return `hsl(${Math.round(245 - 60 * t)}, ${Math.round(70 + 10 * t)}%, ${Math.round(48 + 6 * t)}%)`;
}
export function cityRadius(jobs: number, maxJobs: number): number {
  return maxJobs > 0 ? 4 + 22 * Math.sqrt(jobs / maxJobs) : 4;
}
export function cityKey(city: CompanyGraphCity): string {
  return `${city.country_code}:${city.city}`;
}
export function sharePercent(share: number): string {
  return formatFractionPercent(share);
}
