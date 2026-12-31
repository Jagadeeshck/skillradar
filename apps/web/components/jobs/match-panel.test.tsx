// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MatchPanel } from "@/components/jobs/match-panel";
const getJobMatch = vi.fn();
vi.mock("@/components/auth/seeker-only", () => ({ SeekerOnly: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock("@/lib/api", () => ({ getJobMatch: () => getJobMatch() }));
afterEach(() => {
  cleanup();
  getJobMatch.mockReset();
});
function match(score: number) {
  const c = { score, detail: "" };
  return { score, summary: "s", low_confidence: false, components: { skills: c, role: c, seniority: c, location: c }, skills: [], action_plan: [] };
}
describe("MatchPanel percent", () => {
  it.each([[0, "0%"], [0.5, "50%"], [1, "100%"], [1.4, "100%"], [-0.2, "0%"]])("renders %s as %s", async (score, text) => {
    getJobMatch.mockResolvedValue(match(score));
    const { container } = render(<MatchPanel jobId={1} />);
    expect((await screen.findAllByText(text)).length).toBeGreaterThan(0);
    const bar = container.querySelector(".bg-primary") as HTMLElement;
    expect(bar.style.width).toBe(text);
    expect(screen.getByRole("img", { name: `Your match: ${text}` })).toBeTruthy();
  });
});
