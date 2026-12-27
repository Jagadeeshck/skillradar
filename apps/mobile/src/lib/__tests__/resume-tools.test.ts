import type { RewriteSuggestionRead } from "@skillradar/shared";
import { canDecide, canUseCareerTools, pendingCount, scoreBandLabel, spellingSummary } from "../resume-tools";
import { visibleTabs } from "../roles";

describe("resume tools helpers", () => {
  it("labels score bands at the boundaries", () => {
    expect(scoreBandLabel(80)).toBe("Good");
    expect(scoreBandLabel(79)).toBe("Needs work");
    expect(scoreBandLabel(60)).toBe("Needs work");
    expect(scoreBandLabel(59)).toBe("At risk");
  });

  it("summarises spelling issues by count only", () => {
    expect(spellingSummary({ issue_count: 0, counts: {} })).toBe("No spelling or grammar issues found.");
    expect(spellingSummary({ issue_count: 1, counts: { spelling: 1, grammar: 0 } })).toBe("1 issue: 1 spelling");
    expect(spellingSummary({ issue_count: 5, counts: { spelling: 3, grammar: 2 } })).toBe("5 issues: 2 grammar, 3 spelling");
  });

  it("only lets pending suggestions be decided", () => {
    const rows = [{ status: "pending" }, { status: "blocked" }, { status: "accepted" }, { status: "pending" }] as RewriteSuggestionRead[];
    expect(rows.map(canDecide)).toEqual([true, false, false, true]);
    expect(pendingCount(rows)).toBe(2);
  });

  it("limits the career tools to job seekers", () => {
    expect(canUseCareerTools("job_seeker")).toBe(true);
    expect(canUseCareerTools("recruiter")).toBe(false);
    expect(canUseCareerTools("admin")).toBe(false);
    expect(canUseCareerTools(null)).toBe(false);
    expect(visibleTabs("job_seeker")).toContain("resume");
  });
});
