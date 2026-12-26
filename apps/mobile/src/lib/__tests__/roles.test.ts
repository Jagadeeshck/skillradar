import { isTabVisible, signupRoles, visibleTabs } from "../roles";

describe("role tabs", () => {
  it("hides job seeker tabs from recruiters", () => {
    expect(visibleTabs("recruiter")).toEqual(["jobs", "profile"]);
    expect(isTabVisible("recruiter", "resume")).toBe(false);
    expect(isTabVisible("recruiter", "applications")).toBe(false);
    expect(isTabVisible("recruiter", "alerts")).toBe(false);
  });

  it("shows every tab to job seekers", () => {
    expect(visibleTabs("job_seeker")).toEqual(["jobs", "resume", "applications", "alerts", "profile"]);
  });

  it("treats admins like recruiters", () => {
    expect(visibleTabs("admin")).toEqual(["jobs", "profile"]);
  });
  it("offers recruiter signup only when allowed", () => {
    expect(signupRoles(false)).toEqual(["job_seeker"]);
    expect(signupRoles(true)).toEqual(["job_seeker", "recruiter"]);
  });
});
