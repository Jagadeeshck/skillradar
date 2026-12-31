import type { ProfileOverview } from "@skillradar/shared";
import { agentText, applicationsText, completenessText, fitPercent, pathText, resumeScoresText, resumeTitle, salaryText, scoreText } from "../profile";
type Salary = NonNullable<ProfileOverview["salary"]>;
const salary = (extra: Partial<Salary> = {}): Salary => ({ status: "ok", role_family: "Platform Engineering", currency: "GBP", market_median: 85000, sample_size: 6, ...extra }) as Salary;
describe("profile helpers", () => {
  it("clamps and rounds the fit percentage", () => {
    expect(fitPercent(0.834)).toBe("83% fit");
    expect(fitPercent(1.4)).toBe("100% fit");
    expect(fitPercent(-1)).toBe("0% fit");
  });
  it("summarises completeness", () => {
    const checklist = [{ done: true }, { done: false }, { done: true }, { done: false }] as ProfileOverview["checklist"];
    expect(completenessText({ completeness: 50, checklist })).toBe("50% complete (2 of 4 steps)");
  });
  it("describes application activity", () => {
    expect(applicationsText({ total: 0, by_status: {}, last_30_days: 0, applied_last_30_days: 0 })).toBe("No applications tracked yet");
    expect(applicationsText({ total: 3, by_status: { saved: 2, applied: 1 }, last_30_days: 3, applied_last_30_days: 1 })).toBe("2 saved, 1 applied. 1 applied in the last 30 days.");
  });
  it("shows salary only when the API sent it", () => {
    expect(salaryText(null)).toBeNull();
    expect(salaryText(salary())).toBe("Market median for Platform Engineering: GBP 85,000 (6 listings)");
    expect(salaryText(salary({ your_floor: 70000, your_currency: "GBP" }))).toContain("Your minimum: GBP 70,000");
    expect(salaryText(salary({ scope: "all_countries" }))).toContain("6 listings, all countries");
    expect(salaryText(salary({ status: "insufficient_data", reason: "Not enough live listings.", market_median: null }))).toBe("Not enough live listings.");
  });
  it("labels the agent and career paths", () => {
    expect(agentText({ configured: false, enabled: false, paused: false })).toBe("Not set up");
    expect(agentText({ configured: true, enabled: true, paused: true })).toBe("On, paused");
    expect(agentText({ configured: true, enabled: false, paused: false })).toBe("Off");
    expect(pathText({ name: "data", example_roles: [], open_jobs: 4, share: 0.256, is_current: true })).toBe("data (your area): 4 open, 26% of live jobs");
  });
});
describe("fitPercent scale", () => {
  it("maps 0, 0.5 and 1 to 0, 50 and 100", () => {
    expect([0, 0.5, 1].map(fitPercent)).toEqual(["0% fit", "50% fit", "100% fit"]);
  });
  it("clamps resume and ATS scores to 0..100", () => {
    expect(scoreText(72)).toBe("72 / 100");
    expect(scoreText(140)).toBe("100 / 100");
    expect(scoreText(-5)).toBe("0 / 100");
    expect(scoreText(null)).toBe("0 / 100");
    expect(resumeScoresText(null)).toBeNull();
    const scores = { resume_score: 81, ats_score: 250, bands: { resume: "good", ats: "good" } };
    expect(resumeScoresText(scores)).toContain("Resume score 81 / 100. ATS readiness 100 / 100.");
  });
  it("titles a resume by its label, else its display name", () => {
    expect(resumeTitle({ label: " Platform CV ", display_name: "cv.pdf" })).toBe("Platform CV");
    expect(resumeTitle({ label: null, display_name: "cv.pdf" })).toBe("cv.pdf");
  });
});
