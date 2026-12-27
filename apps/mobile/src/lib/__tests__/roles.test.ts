import { isTabVisible, signupRoles, visibleTabs } from "../roles";

describe("role tabs", () => {
  it("hides job seeker tabs from recruiters", () => {
    expect(visibleTabs("recruiter")).toEqual(["market", "jobs", "search", "profile"]);
    expect(isTabVisible("recruiter", "resume")).toBe(false);
    expect(isTabVisible("recruiter", "applications")).toBe(false);
    expect(isTabVisible("recruiter", "agent")).toBe(false);
    expect(isTabVisible("recruiter", "alerts")).toBe(false);
    expect(isTabVisible("recruiter", "search")).toBe(true);
  });

  it("shows the agent tab to job seekers only", () => {
    expect(isTabVisible("job_seeker", "agent")).toBe(true);
    expect(isTabVisible("recruiter", "agent")).toBe(false);
    expect(isTabVisible("admin", "agent")).toBe(false);
    expect(isTabVisible(null, "agent")).toBe(true);
  });
  it("hides the search tab from job seekers and admins", () => {
    expect(isTabVisible("job_seeker", "search")).toBe(false);
    expect(isTabVisible("admin", "search")).toBe(false);
  });

  it("shows every tab to job seekers", () => {
    expect(visibleTabs("job_seeker")).toEqual(["market", "jobs", "skills", "resume", "applications", "agent", "alerts", "profile"]);
  });

  it("shows admins jobs and profile only", () => {
    expect(visibleTabs("admin")).toEqual(["market", "jobs", "profile"]);
  });
  it("shows the market tab to every role and skills to job seekers only", () => {
    expect(isTabVisible("job_seeker", "market")).toBe(true);
    expect(isTabVisible("recruiter", "market")).toBe(true);
    expect(isTabVisible("admin", "market")).toBe(true);
    expect(isTabVisible("job_seeker", "skills")).toBe(true);
    expect(isTabVisible("recruiter", "skills")).toBe(false);
    expect(isTabVisible("admin", "skills")).toBe(false);
  });
  it("offers recruiter signup only when allowed", () => {
    expect(signupRoles(false)).toEqual(["job_seeker"]);
    expect(signupRoles(true)).toEqual(["job_seeker", "recruiter"]);
  });
});
