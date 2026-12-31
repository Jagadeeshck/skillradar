// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({
  getWebDiscoverySettings: vi.fn(),
  setWebDiscoveryEnabled: vi.fn(),
  searchWebDiscovery: vi.fn(),
}));
vi.mock("@/lib/api", () => api);
vi.mock("@/components/auth/seeker-only", () => ({ SeekerOnly: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
import { WebDiscoveryPanel } from "@/components/jobs/web-discovery-panel";
afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());
const base = { enabled: true, provider_configured: true, queries: [], items: [], cached: false, budget: null, reason: null };
describe("WebDiscoveryPanel", () => {
  it("is off by default and makes no search call", async () => {
    api.getWebDiscoverySettings.mockResolvedValue({ enabled: false, provider_configured: true });
    render(<WebDiscoveryPanel />);
    await waitFor(() => expect((screen.getByRole("checkbox") as HTMLInputElement).disabled).toBe(false));
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
    expect(screen.getByText(/never sent/)).toBeTruthy();
    expect(api.searchWebDiscovery).not.toHaveBeenCalled();
  });
  it("shows the queries and labelled results after opting in", async () => {
    api.getWebDiscoverySettings.mockResolvedValue({ enabled: false, provider_configured: true });
    api.setWebDiscoveryEnabled.mockResolvedValue({ enabled: true, provider_configured: true });
    api.searchWebDiscovery.mockResolvedValue({ ...base, queries: ["search engineer london"], items: [{ title: "Search Engineer at Acme", url: "https://example.com/j", domain: "example.com", snippet: "Remote", kind: "link", label: "From the wider web" }], budget: { user_used: 1, user_limit: 5, global_limit: 100 } });
    render(<WebDiscoveryPanel />);
    await waitFor(() => expect((screen.getByRole("checkbox") as HTMLInputElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("checkbox"));
    await waitFor(() => expect(screen.getByText("search engineer london")).toBeTruthy());
    expect(screen.getByText("We searched for:")).toBeTruthy();
    expect(screen.getByText("Not verified by SkillRadar, no fit score")).toBeTruthy();
    const link = screen.getByRole("link", { name: /Search Engineer at Acme/ });
    expect(link.getAttribute("rel")).toBe("noopener noreferrer nofollow");
    expect(screen.getByText("example.com")).toBeTruthy();
  });
  it.each([
    ["not_configured", /Web discovery is not set up yet: add a search API key in \.env/],
    ["budget_exhausted", /budget is used up/],
    ["monthly_budget_exhausted", /monthly web search budget/],
    ["provider_backoff", /asked us to slow down/],
    ["no_profile", /Upload a resume/],
  ])("explains %s", async (reason, text) => {
    api.getWebDiscoverySettings.mockResolvedValue({ enabled: true, provider_configured: true });
    api.searchWebDiscovery.mockResolvedValue({ ...base, reason });
    render(<WebDiscoveryPanel />);
    await waitFor(() => expect(screen.getByText(text)).toBeTruthy());
  });
});
