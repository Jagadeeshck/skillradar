import { isTabVisible, visibleTabs } from "../roles";

describe("role tabs", () => {
  it("hides the resume tab from recruiters", () => {
    expect(visibleTabs("recruiter")).toEqual(["jobs", "profile"]);
    expect(isTabVisible("recruiter", "resume")).toBe(false);
  });

  it("shows every tab to job seekers", () => {
    expect(visibleTabs("job_seeker")).toEqual(["jobs", "resume", "profile"]);
  });
});
