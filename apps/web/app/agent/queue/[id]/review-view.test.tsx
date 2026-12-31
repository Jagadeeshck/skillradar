// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as api from "@/lib/api";
import { ReviewView } from "./review-view";

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("@/lib/api", () => ({ approveAgentItem: vi.fn(), dismissAgentItem: vi.fn(), downloadBlob: vi.fn(), getAgentItem: vi.fn(), markAgentItemApplied: vi.fn(), updateAgentPack: vi.fn() }));
afterEach(cleanup);

function item() {
  return {
    id: 5, status: "pending", score: 80, ats: { route: "extension" }, dismiss_reason: null,
    job: { id: 9, title: "Search engineer", company_name: "Example Co", city: null, work_mode: null, is_open: true, apply_url: null },
    explanation: { why: "Good fit.", matched_skills: ["Elasticsearch"], missing_skills: ["Solr"] },
    pack: {
      resume_document_id: null, cover_letter: { subject: "s", body: "b" }, recruiter_email: { subject: "s", body: "b" }, needs_input: ["screening:why_this_role"],
      screening_answers: [
        { key: "current_employer", label: "Current employer", source: "cv", answer: "Example Co", needs_input: false, suggested: false, approved: false, evidence: [{ kind: "employer", text: "Example Co" }], missing: [] },
        { key: "why_this_role", label: "Why this role", source: "job", answer: "I work with Elasticsearch at Example Co.", needs_input: false, suggested: true, approved: false, evidence: [{ kind: "skill", text: "Elasticsearch" }], missing: ["Solr"] },
      ],
    },
  };
}

describe("ReviewView suggestions", () => {
  it("shows evidence, missing skills and the suggestion state, and approving sends approve", async () => {
    vi.mocked(api.getAgentItem).mockResolvedValue(item() as never);
    vi.mocked(api.updateAgentPack).mockResolvedValue(item() as never);
    render(<ReviewView id={5} />);
    expect(await screen.findByText("Suggestion: edit or approve")).toBeTruthy();
    expect(screen.getAllByText("Suggestion: edit or approve")).toHaveLength(1);
    expect(screen.getAllByText("Employer:").length).toBe(1);
    expect(screen.getAllByText(/Elasticsearch/).length).toBeGreaterThan(0);
    expect(screen.getByText("Solr · not on your CV")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Copy: Why this role" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Approve this answer" }));
    await waitFor(() => expect(api.updateAgentPack).toHaveBeenCalledWith(5, { screening_answers: [{ key: "why_this_role", approve: true }] }));
  });
});
