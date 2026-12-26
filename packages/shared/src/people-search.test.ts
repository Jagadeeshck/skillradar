import { describe, expect, it } from "vitest";
import { addFacetFilter, stateFromRequest, buildCandidateSearchRequest, emptyFilterGroup, normalizeTerms } from "./people-search";

describe("buildCandidateSearchRequest", () => {
  it("returns only the page size for empty state", () => {
    expect(buildCandidateSearchRequest({})).toEqual({ page_size: 25 });
    expect(
      buildCandidateSearchRequest({ query: "   ", filters: { skills: emptyFilterGroup() }, ranges: { total_years_experience: { min: "", max: null } } }),
    ).toEqual({ page_size: 25 });
  });

  it("trims, dedupes and keeps operator and match mode", () => {
    const request = buildCandidateSearchRequest({
      query: "  elasticsearch  ",
      filters: { skills: { include: [" Python ", "python", "", "Go  Lang"], exclude: ["Java"], operator: "and", match_mode: "prefix" } },
    });
    expect(request.query).toBe("elasticsearch");
    expect(request.skills).toEqual({ include: ["Python", "Go Lang"], exclude: ["Java"], operator: "and", match_mode: "prefix" });
  });

  it("clamps and orders ranges", () => {
    const request = buildCandidateSearchRequest({
      ranges: { total_years_experience: { min: "12", max: 4 }, years_in_industry: { min: -3 }, years_in_current_role: { max: "abc" } },
    });
    expect(request.total_years_experience).toEqual({ minimum: 4, maximum: 12 });
    expect(request.years_in_industry).toEqual({ minimum: 0 });
    expect(request.years_in_current_role).toBeUndefined();
  });

  it("clamps geo radius and drops incomplete geo", () => {
    expect(buildCandidateSearchRequest({ geo: { latitude: 95, longitude: "-200", radius_miles: 500 } }).geo_radius).toEqual({
      latitude: 90,
      longitude: -180,
      radius_miles: 100,
    });
    expect(buildCandidateSearchRequest({ geo: { latitude: 10, longitude: 20, radius_miles: 0 } }).geo_radius?.radius_miles).toBe(1);
    expect(buildCandidateSearchRequest({ geo: { latitude: 10, longitude: "" } }).geo_radius).toBeUndefined();
  });

  it("clamps page size and passes a full cursor only", () => {
    expect(buildCandidateSearchRequest({ page_size: 500 }).page_size).toBe(100);
    expect(buildCandidateSearchRequest({ page_size: 0 }).page_size).toBe(1);
    expect(buildCandidateSearchRequest({ search_after: [1, "a", "b"] }).search_after).toEqual([1, "a", "b"]);
    expect(buildCandidateSearchRequest({ search_after: [1] }).search_after).toBeUndefined();
  });
});

describe("addFacetFilter", () => {
  it("adds includes and excludes without mutating the input", () => {
    const state = {};
    const included = addFacetFilter(state, "skills", "Python", "include");
    expect(state).toEqual({});
    expect(included.filters?.skills?.include).toEqual(["Python"]);
    expect(addFacetFilter(included, "skills", "python", "include").filters?.skills?.include).toEqual(["Python"]);
    const excluded = addFacetFilter(included, "skills", "PYTHON", "exclude");
    expect(excluded.filters?.skills).toMatchObject({ include: [], exclude: ["PYTHON"] });
  });

  it("ignores blank keys", () => {
    const state = {};
    expect(addFacetFilter(state, "countries", "  ", "include")).toBe(state);
  });
});

describe("normalizeTerms", () => {
  it("handles undefined", () => {
    expect(normalizeTerms(undefined)).toEqual([]);
  });
});

describe("stateFromRequest", () => {
  it("round-trips through the builder", () => {
    const request = buildCandidateSearchRequest({
      query: "q",
      filters: { skills: { include: ["Python"], exclude: ["Java"], operator: "and", match_mode: "fuzzy" } },
      ranges: { total_years_experience: { min: 2, max: 9 } },
      geo: { latitude: 40, longitude: -70, radius_miles: 30 },
      page_size: 10,
    });
    expect(buildCandidateSearchRequest(stateFromRequest(request))).toEqual(request);
  });
});
