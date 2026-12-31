// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { JobsTable } from "@/components/jobs/jobs-table";
import type { Job } from "@/lib/api";
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("@/lib/telemetry", () => ({ trackEvent: vi.fn() }));
afterEach(cleanup);
function job(score: number): Job {
  return { id: 1, title: "Search Engineer", skillradar_score: score, skills: [{ id: 1, skill: { name: "Elasticsearch" } }], company: { id: 2, name: "Acme Synthetic Ltd" }, country: "GB", city: "London" } as unknown as Job;
}
describe("JobsTable", () => {
  it("shows an empty state with a way back when nothing matches", () => {
    render(<JobsTable jobs={[]} searchParams={{ skill: "cobol" }} />);
    expect(screen.getByText("No jobs match those filters")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Clear filters" }).getAttribute("href")).toBe("/jobs");
  });
  it("shows the active filters as chips", () => {
    render(<JobsTable jobs={[]} searchParams={{ skill: "Kubernetes", city: "Berlin" }} />);
    const chips = screen.getByTestId("filter-chips");
    expect(chips.textContent).toContain("Skill: Kubernetes");
    expect(chips.textContent).toContain("City: Berlin");
  });
  it.each([[85, "85%"], [250, "100%"], [-5, "0%"]])("keeps the score of %s inside 0 to 100", (score, text) => {
    render(<JobsTable jobs={[job(score)]} searchParams={{}} />);
    expect(screen.getByText(text)).toBeTruthy();
    expect(screen.getByText("Elasticsearch")).toBeTruthy();
  });
});
