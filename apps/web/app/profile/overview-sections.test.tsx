// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ProfileOverview } from "@/lib/api";
import { OverviewSections } from "./overview-sections";

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("./resumes-panel", () => ({ ResumesPanel: () => <div>Resumes panel</div> }));
vi.mock("./score-cards", () => ({ ScoreCards: () => <div>Score cards</div> }));
vi.mock("./career-roles", () => ({ CareerRoles: () => <div>Career roles</div> }));
afterEach(cleanup);

const base = {
  account: { display_name: "Sample User", email: "sample@example.invalid", joined: "2026-01-01T00:00:00Z" },
  completeness: 0, checklist: [{ id: "resume", label: "Upload your resume", done: false, href: "/resume" }], next_actions: [], links: [],
  onboarding: true, resume: null, snapshot: null, recommended_jobs: [], skills_to_build: [], career_paths: [], salary: null,
  applications: { total: 0, by_status: {}, last_30_days: 0, applied_last_30_days: 0 }, agent: { configured: false }, study_plan: null, fit_mode: "hybrid",
} as unknown as ProfileOverview;

describe("OverviewSections", () => {
  it("shows the onboarding state with the resumes panel as the upload call to action when there is no resume", () => {
    render(<OverviewSections data={base} />);
    expect(screen.getByText("Build your profile from your resume")).toBeTruthy();
    expect(screen.getByText("Resumes panel")).toBeTruthy();
    expect(screen.queryByText("Score cards")).toBeNull();
    expect(screen.queryByText("Career roles")).toBeNull();
  });
});
