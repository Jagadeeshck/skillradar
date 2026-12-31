// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({ putJobFitFeedback: vi.fn(), deleteJobFitFeedback: vi.fn(), getJobFit: vi.fn(), getJobFitFeedback: vi.fn() }));
vi.mock("@/lib/api", () => api);
vi.mock("@/components/auth/seeker-only", () => ({ SeekerOnly: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
import { FitFeedback } from "@/components/jobs/fit-feedback";
import { FitJobs } from "@/components/jobs/fit-jobs";
afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());
const job = (id: number, title: string) => ({ id, title, company: { id: 1, name: "Acme" }, city: "London", country: "United Kingdom" });
const item = (over: Record<string, unknown>) => ({ job: job(1, "Search Engineer"), fit: 0.91, why: ["6 yrs Elasticsearch, last used in your current role"], why_not: [], components: {}, level: "strong", missing: [], is_adjacent: false, adjacent_to: null, match_type: "keyword", salary_status: "not_stated", locations: [], ...over });
describe("FitFeedback", () => {
  it("saves Good fit at once and undoes it", async () => {
    api.putJobFitFeedback.mockResolvedValue({});
    api.deleteJobFitFeedback.mockResolvedValue(undefined);
    render(<FitFeedback jobId={7} />);
    fireEvent.click(screen.getByRole("button", { name: "Good fit" }));
    expect(screen.getByText("Marked good fit")).toBeTruthy();
    expect(api.putJobFitFeedback).toHaveBeenCalledWith(7, { verdict: "good", reason: null });
    await waitFor(() => expect((screen.getByRole("button", { name: "Undo" }) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(api.deleteJobFitFeedback).toHaveBeenCalledWith(7);
    await waitFor(() => expect(screen.getByRole("button", { name: "Good fit" })).toBeTruthy());
  });
  it("asks for a reason before saving Not a fit", async () => {
    api.putJobFitFeedback.mockResolvedValue({});
    render(<FitFeedback jobId={7} />);
    const toggle = screen.getByRole("button", { name: "Not a fit" });
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(api.putJobFitFeedback).not.toHaveBeenCalled();
    for (const label of ["Wrong seniority", "Wrong domain", "Wrong skills", "Wrong location", "Other"]) expect(screen.getByRole("button", { name: label })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Wrong seniority" }));
    expect(api.putJobFitFeedback).toHaveBeenCalledWith(7, { verdict: "bad", reason: "wrong_seniority" });
    expect(screen.getByText("Marked not a fit: wrong seniority")).toBeTruthy();
  });
  it("rolls back and says so when saving fails", async () => {
    api.putJobFitFeedback.mockRejectedValue(new Error("down"));
    render(<FitFeedback jobId={7} />);
    fireEvent.click(screen.getByRole("button", { name: "Good fit" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Could not save"));
    expect(screen.getByRole("button", { name: "Good fit" })).toBeTruthy();
  });
  it("starts from an earlier vote", () => {
    render(<FitFeedback jobId={7} initial={{ verdict: "bad", reason: "wrong_domain" }} />);
    expect(screen.getByText("Marked not a fit: wrong domain")).toBeTruthy();
  });
});
describe("FitJobs", () => {
  it("shows integer fit never above 100, level badge, why and why not", async () => {
    api.getJobFit.mockResolvedValue({ mode: "keyword", needs_resume: false, strong_count: 5, message: null, reranked: false, items: [
      item({ fit: 1 }),
      item({ job: job(2, "Platform Engineer"), fit: 0.6449, level: "stretch", why: [], why_not: ["Missing must-have: Terraform", "You marked 2 similar jobs as wrong seniority"] }),
      item({ job: job(3, "Bad Data"), fit: 91.3 }),
    ] });
    api.getJobFitFeedback.mockResolvedValue({ items: [{ job_id: 2, verdict: "good", reason: null }] });
    render(<FitJobs />);
    await waitFor(() => expect(screen.getAllByTestId("fit-job")).toHaveLength(3));
    expect(screen.getAllByText("100% fit")).toHaveLength(2);
    expect(screen.getByText("64% fit")).toBeTruthy();
    expect(screen.queryByText(/9130%/)).toBeNull();
    expect(screen.getByText("Stretch")).toBeTruthy();
    expect(screen.getByText("You marked 2 similar jobs as wrong seniority")).toBeTruthy();
    expect(screen.getAllByText("Why this fits").length).toBeGreaterThan(0);
    await waitFor(() => expect(screen.getByText("Marked good fit")).toBeTruthy());
    expect(screen.queryByTestId("few-strong")).toBeNull();
  });
  it("shows the few strong matches banner when the API sends a message", async () => {
    api.getJobFit.mockResolvedValue({ mode: "keyword", needs_resume: false, strong_count: 1, message: "Few strong matches: only 1 job fits your experience well right now", reranked: false, items: [item({})] });
    api.getJobFitFeedback.mockResolvedValue({ items: [] });
    render(<FitJobs />);
    await waitFor(() => expect(screen.getByTestId("few-strong").textContent).toContain("Few strong matches: only 1 job fits"));
    expect(screen.getAllByTestId("fit-job")).toHaveLength(1);
  });
  it("asks for a resume when there is none", async () => {
    api.getJobFit.mockResolvedValue({ mode: "keyword", needs_resume: true, strong_count: 0, message: null, reranked: false, items: [] });
    api.getJobFitFeedback.mockResolvedValue({ items: [] });
    render(<FitJobs />);
    await waitFor(() => expect(screen.getByText(/Add a resume/)).toBeTruthy());
  });
});
