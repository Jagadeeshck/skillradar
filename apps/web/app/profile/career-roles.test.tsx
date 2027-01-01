// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { CareerRoleItem, CareerRolesResponse } from "@/lib/api";
import * as api from "@/lib/api";
import { CareerRoles, CareerRolesView } from "./career-roles";
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("@/lib/api", () => ({ getCareerRoles: vi.fn(), setCareerRolePreference: vi.fn() }));
afterEach(cleanup);
function item(over: Partial<CareerRoleItem>): CareerRoleItem {
  return {
    id: "search-engineer", label: "Search engineer", summary: "Builds search.", tier: "strong", score: 95, pinned: false, hidden: false,
    why: "Your latest title, Senior Elasticsearch Engineer, matches this role.", confidence_note: "Strong match: your resume has direct evidence.",
    evidence: { titles: ["Senior Elasticsearch Engineer"], skills: ["Elasticsearch"], achievements: [] },
    gaps: [{ term: "Solr", jobs_asking: 3, resources: [] }], open_jobs: 2,
    salary: { status: "insufficient_data", sample_size: 1, currency: null, p25: null, median: null, p75: null }, ...over,
  };
}
function response(over: Partial<CareerRolesResponse>): CareerRolesResponse {
  return { needs_resume: false, steps: [], taxonomy_version: 1, mode: "rules", open_jobs_total: 10, items: [], explore: [], hidden: [], not_enough_evidence: [], ...over };
}
describe("CareerRolesView", () => {
  it("shows tier, an integer score within 0..100, evidence and gaps", () => {
    render(<CareerRolesView data={response({ items: [item({ score: 140 }), item({ id: "x", label: "Observability engineer", tier: "stretch", score: 50 })] })} busy={false} onChange={vi.fn()} />);
    expect(screen.getByText("Strong match")).toBeTruthy();
    expect(screen.getByText("Stretch role")).toBeTruthy();
    expect(screen.getByText("100% evidence score")).toBeTruthy();
    expect(screen.queryByText("140% evidence score")).toBeNull();
    expect(screen.getAllByText("Senior Elasticsearch Engineer").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/asked for in 3 open roles/).length).toBeGreaterThan(0);
  });
  it("guides a user without a resume and lets them pin a role", () => {
    const onChange = vi.fn();
    render(<CareerRolesView data={response({ needs_resume: true, steps: [{ id: "resume", label: "Upload your resume", href: "/resume" }], explore: [item({ tier: "explore", score: null })] })} busy={false} onChange={onChange} />);
    expect(screen.getByText("Upload your resume").closest("a")?.getAttribute("href")).toBe("/resume");
    fireEvent.click(screen.getByText("Pin"));
    expect(onChange).toHaveBeenCalledWith("search-engineer", "pinned");
  });
  it("hides a role and offers Undo for hidden ones", () => {
    const onChange = vi.fn();
    render(<CareerRolesView data={response({ items: [item({})], hidden: [item({ id: "siem-engineer", label: "SIEM engineer", hidden: true })] })} busy={false} onChange={onChange} />);
    fireEvent.click(screen.getByText("Hide"));
    expect(onChange).toHaveBeenCalledWith("search-engineer", "hidden");
    fireEvent.click(screen.getByText("Undo"));
    expect(onChange).toHaveBeenCalledWith("siem-engineer", "none");
  });
  it("shows an error with Retry instead of an endless skeleton when the roles cannot be loaded", async () => {
    vi.mocked(api.getCareerRoles).mockRejectedValueOnce(new Error("timed out")).mockResolvedValueOnce(response({ items: [item({})] }));
    render(<CareerRoles />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/could not be loaded/);
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Strong match")).toBeTruthy();
  });
});
