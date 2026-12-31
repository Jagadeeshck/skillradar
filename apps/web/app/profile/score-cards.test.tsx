// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ResumeScores } from "@/lib/api";
import { ScoreCardsView } from "./score-cards";

vi.mock("@/lib/api", () => ({ getResumeScores: vi.fn() }));
afterEach(cleanup);

const report = (score: number) => ({
  score, band: "needs_work", disclaimer: "x", not_assessed: ["keyword_coverage"],
  checks: [{ id: "contact", label: "Contact details", weight: 10, credit: 0.5, status: "warn", detail: "No phone number found.", fix: "Add a phone number." }],
});

describe("ScoreCardsView", () => {
  it("clamps out-of-range scores to 0..100 and lists checks with fixes and the disclaimer", () => {
    const scores = { resume_id: 1, disclaimer: "Estimates only, not a real applicant tracking system.", resume_score: report(140), ats_score: report(-12), bands: null } as unknown as ResumeScores;
    render(<ScoreCardsView scores={scores} />);
    expect(screen.getByRole("img", { name: "Resume score: 100%" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "ATS readiness: 0%" })).toBeTruthy();
    expect(screen.queryByText(/140/)).toBeNull();
    expect(screen.getAllByText("Add a phone number.").length).toBe(2);
    expect(screen.getAllByText("weight 10").length).toBe(2);
    expect(screen.getByText(/Estimates only/)).toBeTruthy();
  });

  it("explains when a resume cannot be scored", () => {
    render(<ScoreCardsView scores={{ resume_id: 1, disclaimer: "", resume_score: null, ats_score: null } as ResumeScores} />);
    expect(screen.getByText(/no readable text yet/)).toBeTruthy();
  });
});
