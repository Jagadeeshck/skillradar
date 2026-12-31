// @vitest-environment jsdom
import { ApiError } from "@skillradar/shared";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SkillsView } from "./skills-view";

const { getSkillDemand } = vi.hoisted(() => ({ getSkillDemand: vi.fn() }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("@/lib/api", () => ({ getSkillDemand }));

afterEach(cleanup);

describe("SkillsView empty states", () => {
  it("asks for a resume when none exists", async () => {
    getSkillDemand.mockRejectedValue(new ApiError(404, "no resume"));
    render(<SkillsView />);
    expect(await screen.findByText("Upload a resume first")).toBeTruthy();
    expect(screen.getByText("Go to resume").closest("a")?.getAttribute("href")).toBe("/resume");
  });

  it("explains when no jobs match the region", async () => {
    getSkillDemand.mockResolvedValue({ matched_jobs_count: 0, skills: [], gap: [] });
    render(<SkillsView />);
    expect(await screen.findByText("No matching jobs yet for this region")).toBeTruthy();
  });

  it("shows ranked demand and an empty gap state", async () => {
    getSkillDemand.mockResolvedValue({ matched_jobs_count: 4, skills: [{ skill: "Python", count: 4, pct: 100, user_has: true }], gap: [] });
    render(<SkillsView />);
    expect(await screen.findByText("No gaps found")).toBeTruthy();
    expect(screen.getAllByText(/Python \(you have this\)/).length).toBeGreaterThan(0);
  });
});
