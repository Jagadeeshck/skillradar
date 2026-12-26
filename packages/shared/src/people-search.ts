import type { CandidateSearchRequest } from "./types";

/** Selection filters the recruiter UI edits. Names match both the request fields and the response facet keys. */
export const FILTER_FIELDS = [
  "skills",
  "current_titles",
  "current_companies",
  "previous_companies",
  "countries",
  "states",
  "cities",
  "industries",
  "seniority",
  "work_modes",
  "languages",
  "certifications",
  "schools",
  "degrees",
] as const;
export type FilterField = (typeof FILTER_FIELDS)[number];

export const RANGE_FIELDS = [
  "total_years_experience",
  "years_at_current_company",
  "years_in_industry",
  "years_in_current_role",
] as const;
export type RangeField = (typeof RANGE_FIELDS)[number];

export type MatchMode = "exact" | "phrase" | "prefix" | "fuzzy";
export type FilterOperator = "and" | "or";
export type FilterMode = "include" | "exclude";

export type FilterGroupState = {
  include: string[];
  exclude: string[];
  operator: FilterOperator;
  match_mode: MatchMode;
};
export type RangeState = { min?: number | string | null; max?: number | string | null };
export type GeoState = { latitude?: number | string | null; longitude?: number | string | null; radius_miles?: number | string | null };

export type PeopleSearchState = {
  query?: string;
  filters?: Partial<Record<FilterField, Partial<FilterGroupState>>>;
  ranges?: Partial<Record<RangeField, RangeState>>;
  geo?: GeoState | null;
  page_size?: number;
  /** Cursor from the previous response; omitted for the first page. */
  search_after?: unknown[] | null;
};

export const DEFAULT_PAGE_SIZE = 25;
export const MAX_QUERY_LENGTH = 500;
export const MAX_TERMS_PER_LIST = 100;

export function emptyFilterGroup(): FilterGroupState {
  return { include: [], exclude: [], operator: "or", match_mode: "exact" };
}

/** Trim terms, drop blanks and case-insensitive duplicates (first spelling wins). */
export function normalizeTerms(terms: readonly string[] | undefined): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const term of terms ?? []) {
    const value = term.trim().replace(/\s+/g, " ");
    const key = value.toLowerCase();
    if (!value || seen.has(key)) continue;
    seen.add(key);
    result.push(value);
    if (result.length >= MAX_TERMS_PER_LIST) break;
  }
  return result;
}

function toNumber(value: number | string | null | undefined): number | undefined {
  if (value === null || value === undefined || value === "") return undefined;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : undefined;
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, value));
}

/** Years cannot be negative; a reversed range is swapped so minimum <= maximum. */
function buildRange(range: RangeState | undefined): { minimum?: number; maximum?: number } | undefined {
  let minimum = toNumber(range?.min);
  let maximum = toNumber(range?.max);
  if (minimum !== undefined) minimum = Math.max(0, minimum);
  if (maximum !== undefined) maximum = Math.max(0, maximum);
  if (minimum !== undefined && maximum !== undefined && minimum > maximum) [minimum, maximum] = [maximum, minimum];
  if (minimum === undefined && maximum === undefined) return undefined;
  return { ...(minimum !== undefined ? { minimum } : {}), ...(maximum !== undefined ? { maximum } : {}) };
}

/** Convert UI state into an API request: empty groups and ranges are dropped, values are normalized and clamped. */
export function buildCandidateSearchRequest(state: PeopleSearchState): CandidateSearchRequest {
  const request: Record<string, unknown> = {};

  const query = (state.query ?? "").trim().slice(0, MAX_QUERY_LENGTH);
  if (query) request.query = query;

  for (const field of FILTER_FIELDS) {
    const group = state.filters?.[field];
    if (!group) continue;
    const include = normalizeTerms(group.include);
    const exclude = normalizeTerms(group.exclude);
    if (include.length === 0 && exclude.length === 0) continue;
    request[field] = {
      include,
      exclude,
      operator: group.operator ?? "or",
      match_mode: group.match_mode ?? "exact",
    };
  }

  for (const field of RANGE_FIELDS) {
    const range = buildRange(state.ranges?.[field]);
    if (range) request[field] = range;
  }

  const latitude = toNumber(state.geo?.latitude);
  const longitude = toNumber(state.geo?.longitude);
  if (latitude !== undefined && longitude !== undefined) {
    request.geo_radius = {
      latitude: clamp(latitude, -90, 90),
      longitude: clamp(longitude, -180, 180),
      radius_miles: clamp(toNumber(state.geo?.radius_miles) ?? 25, 1, 100),
    };
  }

  request.page_size = clamp(Math.trunc(state.page_size ?? DEFAULT_PAGE_SIZE), 1, 100);
  if (state.search_after && state.search_after.length === 3) request.search_after = state.search_after;

  return request as CandidateSearchRequest;
}

/** Return a new state with `key` added to the include or exclude list of `field` (no-op when already present). */
export function addFacetFilter(state: PeopleSearchState, field: FilterField, key: string, mode: FilterMode): PeopleSearchState {
  const current = { ...emptyFilterGroup(), ...state.filters?.[field] };
  const other: FilterMode = mode === "include" ? "exclude" : "include";
  const value = key.trim();
  if (!value) return state;
  const lowered = value.toLowerCase();
  // A term cannot be both included and excluded: moving it replaces the opposite entry.
  const opposite = current[other].filter((term) => term.trim().toLowerCase() !== lowered);
  const same = normalizeTerms([...current[mode], value]);
  return { ...state, filters: { ...state.filters, [field]: { ...current, [mode]: same, [other]: opposite } } };
}

/** Inverse of buildCandidateSearchRequest, used to load a saved search into the editor. */
export function stateFromRequest(request: CandidateSearchRequest): PeopleSearchState {
  const filters: PeopleSearchState["filters"] = {};
  for (const field of FILTER_FIELDS) {
    const group = request[field];
    if (!group) continue;
    filters[field] = {
      include: [...(group.include ?? [])],
      exclude: [...(group.exclude ?? [])],
      operator: group.operator ?? "or",
      match_mode: group.match_mode ?? "exact",
    };
  }
  const ranges: PeopleSearchState["ranges"] = {};
  for (const field of RANGE_FIELDS) {
    const range = request[field];
    if (range) ranges[field] = { min: range.minimum ?? null, max: range.maximum ?? null };
  }
  const geo = request.geo_radius
    ? { latitude: request.geo_radius.latitude, longitude: request.geo_radius.longitude, radius_miles: request.geo_radius.radius_miles ?? 25 }
    : null;
  return { query: request.query ?? "", filters, ranges, geo, page_size: request.page_size ?? DEFAULT_PAGE_SIZE };
}
