"use client";

import {
  addFacetFilter,
  buildCandidateSearchRequest,
  FILTER_FIELDS,
  RANGE_FIELDS,
  stateFromRequest,
  type FilterField,
  type FilterMode,
  type PeopleSearchState,
  type RangeField,
} from "@skillradar/shared";
import { useEffect, useState } from "react";
import { CandidateCard } from "@/components/recruiter/candidate-card";
import { FacetsPanel } from "@/components/recruiter/facets-panel";
import { FilterGroupEditor } from "@/components/recruiter/filter-group-editor";
import { SavedSearchesPanel } from "@/components/recruiter/saved-searches-panel";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";
import {
  createSavedSearch,
  deleteSavedSearch,
  listSavedSearches,
  searchCandidates,
  type CandidateSearchResponse,
  type SavedSearchRead,
} from "@/lib/api";

const RANGE_LABELS: Record<RangeField, string> = {
  total_years_experience: "Total years of experience",
  years_at_current_company: "Years at current company",
  years_in_industry: "Years in industry",
  years_in_current_role: "Years in current role",
};

function label(field: string): string {
  const text = field.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function statusOf(err: unknown): number | undefined {
  return typeof err === "object" && err !== null && "status" in err ? Number((err as { status: unknown }).status) : undefined;
}

function searchError(err: unknown): string {
  return statusOf(err) === 503 ? "Search service unavailable" : "Could not run the search.";
}

function savedError(err: unknown, fallback: string): string {
  const detail = (err as { body?: { detail?: unknown } } | null)?.body?.detail;
  if (detail === "saved_search_limit_reached") return "You can save at most 25 searches. Delete one first.";
  if (detail === "saved_search_name_taken") return "A saved search with that name already exists.";
  return fallback;
}

export function SearchView() {
  const [state, setState] = useState<PeopleSearchState>({ query: "", page_size: 25 });
  // cursors[i] is the search_after used to load page i; page 0 has none.
  const [cursors, setCursors] = useState<(unknown[] | null)[]>([null]);
  const [result, setResult] = useState<CandidateSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<SavedSearchRead[]>([]);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  useEffect(() => {
    listSavedSearches().then(setSaved, () => setSavedMessage("Could not load saved searches."));
  }, []);

  async function run(nextState: PeopleSearchState, nextCursors: (unknown[] | null)[]) {
    setLoading(true);
    setError(null);
    try {
      const cursor = nextCursors[nextCursors.length - 1];
      const response = await searchCandidates(buildCandidateSearchRequest({ ...nextState, search_after: cursor }));
      setResult(response);
      setCursors(nextCursors);
    } catch (err) {
      setError(searchError(err));
    } finally {
      setLoading(false);
    }
  }

  function search(nextState: PeopleSearchState = state) {
    return run(nextState, [null]);
  }

  function pickFacet(field: FilterField, key: string, mode: FilterMode) {
    const next = addFacetFilter(state, field, key, mode);
    setState(next);
    void search(next);
  }

  function setRange(field: RangeField, bound: "min" | "max", value: string) {
    setState({ ...state, ranges: { ...state.ranges, [field]: { ...state.ranges?.[field], [bound]: value } } });
  }

  function setGeo(key: "latitude" | "longitude" | "radius_miles", value: string) {
    setState({ ...state, geo: { ...state.geo, [key]: value } });
  }

  async function save(name: string) {
    setSavedMessage(null);
    try {
      const created = await createSavedSearch(name, buildCandidateSearchRequest(state));
      setSaved((current) => [...current, created].sort((a, b) => a.name.localeCompare(b.name)));
    } catch (err) {
      setSavedMessage(savedError(err, "Could not save the search."));
    }
  }

  async function remove(item: SavedSearchRead) {
    setSavedMessage(null);
    try {
      await deleteSavedSearch(item.id);
      setSaved((current) => current.filter((row) => row.id !== item.id));
    } catch {
      setSavedMessage("Could not delete the saved search.");
    }
  }

  function load(item: SavedSearchRead) {
    const next = stateFromRequest(item.request);
    setState(next);
    void search(next);
  }

  const page = cursors.length;
  const nextCursor = result?.next_search_after ?? null;

  return (
    <div className="space-y-6">
      <PageHeader title="Candidate search" description="Search synthetic candidate profiles with include and exclude filters. No real candidate data is used." />
      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <div className="space-y-4">
          <Card className="space-y-3 p-4">
            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                void search();
              }}
            >
              <label className="block text-sm font-medium">
                Keywords
                <input
                  className="mt-1 block w-full rounded-md border px-2 py-1 text-sm"
                  maxLength={500}
                  value={state.query ?? ""}
                  onChange={(event) => setState({ ...state, query: event.target.value })}
                />
              </label>
              <label className="block text-sm font-medium">
                Page size
                <input
                  type="number"
                  min={1}
                  max={100}
                  className="mt-1 block w-24 rounded-md border px-2 py-1 text-sm"
                  value={state.page_size ?? 25}
                  onChange={(event) => setState({ ...state, page_size: Number(event.target.value) || 25 })}
                />
              </label>
              <fieldset className="space-y-2 rounded-lg border p-3">
                <legend className="px-1 text-sm font-semibold">Experience</legend>
                {RANGE_FIELDS.map((field) => (
                  <div key={field} className="flex items-center gap-2 text-xs">
                    <span className="w-32">{RANGE_LABELS[field]}</span>
                    <input
                      type="number"
                      min={0}
                      aria-label={`${RANGE_LABELS[field]} minimum`}
                      placeholder="min"
                      className="w-16 rounded-md border px-1 py-0.5"
                      value={state.ranges?.[field]?.min ?? ""}
                      onChange={(event) => setRange(field, "min", event.target.value)}
                    />
                    <input
                      type="number"
                      min={0}
                      aria-label={`${RANGE_LABELS[field]} maximum`}
                      placeholder="max"
                      className="w-16 rounded-md border px-1 py-0.5"
                      value={state.ranges?.[field]?.max ?? ""}
                      onChange={(event) => setRange(field, "max", event.target.value)}
                    />
                  </div>
                ))}
              </fieldset>
              <fieldset className="space-y-2 rounded-lg border p-3">
                <legend className="px-1 text-sm font-semibold">Geo radius</legend>
                <div className="flex gap-2 text-xs">
                  <input type="number" step="any" aria-label="Latitude" placeholder="latitude" className="w-24 rounded-md border px-1 py-0.5" value={state.geo?.latitude ?? ""} onChange={(event) => setGeo("latitude", event.target.value)} />
                  <input type="number" step="any" aria-label="Longitude" placeholder="longitude" className="w-24 rounded-md border px-1 py-0.5" value={state.geo?.longitude ?? ""} onChange={(event) => setGeo("longitude", event.target.value)} />
                  <input type="number" min={1} max={100} aria-label="Radius in miles" placeholder="miles" className="w-16 rounded-md border px-1 py-0.5" value={state.geo?.radius_miles ?? ""} onChange={(event) => setGeo("radius_miles", event.target.value)} />
                </div>
                <p className="text-xs text-muted-foreground">Radius 1 to 100 miles.</p>
              </fieldset>
              {FILTER_FIELDS.map((field) => (
                <FilterGroupEditor
                  key={field}
                  label={label(field)}
                  group={state.filters?.[field]}
                  onChange={(next) => setState({ ...state, filters: { ...state.filters, [field]: next } })}
                />
              ))}
              <button type="submit" disabled={loading} className="w-full rounded-md bg-primary px-3 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50">
                {loading ? "Searching…" : "Search"}
              </button>
            </form>
          </Card>
          <SavedSearchesPanel items={saved} error={savedMessage} onLoad={load} onSave={save} onDelete={remove} />
        </div>
        <div className="space-y-4">
          {error ? <p role="alert" className="text-sm font-medium text-danger">{error}</p> : null}
          {result ? (
            <p className="text-sm text-muted-foreground">
              {result.total_relation === "gte" ? "At least " : ""}
              {result.total} candidates · page {page} · {result.took_ms} ms{result.timed_out ? " · partial results (timed out)" : ""}
            </p>
          ) : (
            <EmptyState title="Run a search to see candidates" description="Add filters on the left, then choose Search." />
          )}
          <div className="grid gap-6 xl:grid-cols-[1fr_260px]">
            <div className="space-y-3">
              {result && (result.hits ?? []).length === 0 ? <EmptyState title="No candidates match these filters" description="Remove a filter or switch an include to a wider match." /> : null}
              {(result?.hits ?? []).map((hit) => <CandidateCard key={hit.candidate_id} hit={hit} />)}
              {result ? (
                <div className="flex gap-2">
                  <button type="button" disabled={loading || page <= 1} className="rounded-md border px-3 py-1 text-sm disabled:opacity-50" onClick={() => void run(state, cursors.slice(0, -1))}>
                    Previous
                  </button>
                  <button type="button" disabled={loading || !nextCursor} className="rounded-md border px-3 py-1 text-sm disabled:opacity-50" onClick={() => void run(state, [...cursors, nextCursor])}>
                    Next
                  </button>
                </div>
              ) : null}
            </div>
            <FacetsPanel facets={result?.facets} onPick={pickFacet} />
          </div>
        </div>
      </div>
    </div>
  );
}
