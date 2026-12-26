import { isTabVisible, signupRoles, visibleTabs } from "../roles";

describe("role tabs", () => {
  it("hides job seeker tabs from recruiters", () => {
    expect(visibleTabs("recruiter")).toEqual(["jobs", "search", "profile"]);
    expect(isTabVisible("recruiter", "resume")).toBe(false);
    expect(isTabVisible("recruiter", "applications")).toBe(false);
    expect(isTabVisible("recruiter", "alerts")).toBe(false);
    expect(isTabVisible("recruiter", "search")).toBe(true);
  });

  it("hides the search tab from job seekers and admins", () => {
    expect(isTabVisible("job_seeker", "search")).toBe(false);
    expect(isTabVisible("admin", "search")).toBe(false);
  });

  it("shows every tab to job seekers", () => {
    expect(visibleTabs("job_seeker")).toEqual(["jobs", "resume", "applications", "alerts", "profile"]);
  });

  it("shows admins jobs and profile only", () => {
    expect(visibleTabs("admin")).toEqual(["jobs", "profile"]);
  });
  it("offers recruiter signup only when allowed", () => {
    expect(signupRoles(false)).toEqual(["job_seeker"]);
    expect(signupRoles(true)).toEqual(["job_seeker", "recruiter"]);
  });
});
