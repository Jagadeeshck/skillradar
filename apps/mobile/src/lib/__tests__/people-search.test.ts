import { describeSearchError, hitSubtitle, toSearchRequest } from "../people-search";

describe("toSearchRequest", () => {
  it("builds include filters and drops blanks", () => {
    const request = toSearchRequest({ keyword: " search ", skills: "Python, python, Go", country: "" });
    expect(request.query).toBe("search");
    expect(request.skills).toEqual({ include: ["Python", "Go"], exclude: [], operator: "and", match_mode: "exact" });
    expect(request.countries).toBeUndefined();
    expect(request.page_size).toBe(10);
    expect(request.search_after).toBeUndefined();
  });

  it("passes the pagination cursor", () => {
    expect(toSearchRequest({ keyword: "", skills: "", country: "US" }, [1, "a", "b"]).search_after).toEqual([1, "a", "b"]);
  });
});

describe("display helpers", () => {
  it("formats the hit subtitle", () => {
    expect(hitSubtitle({ candidate_id: "1", current_title: "Engineer", current_company: "Example Co", city: "Austin", country: "US" })).toBe(
      "Engineer at Example Co · Austin, US",
    );
    expect(hitSubtitle({ candidate_id: "1" })).toBe("");
  });

  it("maps 503 to the unavailable message", () => {
    expect(describeSearchError(503)).toBe("Search service unavailable");
    expect(describeSearchError(undefined)).toBe("Could not run the search.");
  });
});
