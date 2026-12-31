// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RecommendedCompaniesPanel } from "@/components/companies/recommended-companies";

const getRecommendedCompanies = vi.fn();
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("@/components/auth/auth-provider", () => ({ useAuth: () => ({ loading: false, role: "job_seeker" }) }));
vi.mock("@/lib/api", () => ({ getRecommendedCompanies: () => getRecommendedCompanies() }));
afterEach(() => {
  cleanup();
  getRecommendedCompanies.mockReset();
});

function item(id: number, name: string, fit: number) {
  return { id, name, open_jobs: 3, fit_score: fit, score: 50, benefits_count: 0, review_data: "none", review_rating: null, reasons: [`Your resume fits its top open roles at about ${Math.round(Math.min(100, Math.max(0, fit)))}%.`] };
}

describe("RecommendedCompaniesPanel fit headline", () => {
  it("shows the 0-100 score as is and agrees with the sentence", async () => {
    getRecommendedCompanies.mockResolvedValue({ needs_resume: false, items: [item(1, "Cohere", 91), item(2, "Zero", 0), item(3, "Half", 50), item(4, "Full", 100)] });
    render(<RecommendedCompaniesPanel />);
    expect(await screen.findByText("91% fit")).toBeTruthy();
    expect(screen.getByText("0% fit")).toBeTruthy();
    expect(screen.getByText("50% fit")).toBeTruthy();
    expect(screen.getByText("100% fit")).toBeTruthy();
    expect(screen.getByText("Your resume fits its top open roles at about 91%.")).toBeTruthy();
    expect(screen.queryByText("9100% fit")).toBeNull();
    expect(screen.getAllByTestId("fit-bar").map((bar) => (bar as HTMLElement).style.width)).toEqual(["91%", "0%", "50%", "100%"]);
  });
  it("clamps out-of-range values to 0..100", async () => {
    getRecommendedCompanies.mockResolvedValue({ needs_resume: false, items: [item(1, "Over", 9130), item(2, "Under", -20)] });
    render(<RecommendedCompaniesPanel />);
    expect(await screen.findByText("100% fit")).toBeTruthy();
    expect(screen.getByText("0% fit")).toBeTruthy();
    expect(screen.getAllByTestId("fit-bar").map((bar) => (bar as HTMLElement).style.width)).toEqual(["100%", "0%"]);
  });
  it("shows an empty state when nothing matches", async () => {
    getRecommendedCompanies.mockResolvedValue({ needs_resume: false, items: [] });
    render(<RecommendedCompaniesPanel />);
    expect(await screen.findByText("No companies match your resume yet")).toBeTruthy();
  });
});
