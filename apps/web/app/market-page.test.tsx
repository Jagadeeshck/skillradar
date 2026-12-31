// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const data = vi.hoisted(() => ({ value: null as unknown }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("@/lib/api", () => ({ getMarketInsights: async () => data.value, getJobFreshness: async () => null }));

import Home from "@/app/page";

afterEach(cleanup);

const status = { real_jobs_count: 120, last_ingested_at: "2026-01-05T10:00:00Z", attribution: [] };
const trend = (label: string) => ({
  label,
  window_days: 30,
  trend_available: true,
  current_jobs_total: 100,
  previous_jobs_total: 90,
  region: "all",
  data_status: status,
  items: [
    { name: "Python", current_jobs: 40, previous_jobs: 30, current_share: 40, previous_share: 33, change_pp: 7, relative_growth: 0.2 },
    { name: "Go", current_jobs: 5, previous_jobs: 6, current_share: 5, previous_share: 7, change_pp: -2, relative_growth: -0.1 },
  ],
});
const job = { id: 1, title: "Synthetic Data Engineer", company: "Acme Synthetic", city: "London", country_code: "GB", work_mode: "remote", employment_type: "full_time", hot_score: 0.874, salary_min_annual: 50000, salary_max_annual: 60000, currency: "GBP", source: "demo", posted_date: "2026-01-04", skills: [] };
const list = { region: "all", data_status: status, items: [job] };

async function renderHome() {
  render(await Home({ searchParams: Promise.resolve({}) }));
}

describe("Market home", () => {
  it("renders every section from synthetic data", async () => {
    data.value = {
      overview: { open_jobs: 100, companies_hiring: 20, new_last_7_days: 9, remote_jobs: 30, remote_share: 30, contract_jobs: 10, contract_share: 10, salary_disclosed_jobs: 50, salary_disclosed_share: 50, top_roles: [], top_skills: [], region: "all", data_status: status },
      skillTrends: trend("Skills"),
      roleTrends: trend("Roles"),
      hotJobs: list,
      remoteJobs: list,
      contractJobs: { ...list, items: [] },
      salaries: { region: "all", data_status: status, group_by: "role", employment_type: "permanent", min_sample: 5, items: [{ group: "Data Engineer", currency: "GBP", p25: 50000, median: 60000, p75: 70000, sample_size: 9, status: "ok" }, { group: "Thin", currency: "GBP", p25: null, median: null, p75: null, sample_size: 1, status: "insufficient_data" }] },
      topCompanies: { region: "all", data_status: status, items: [{ company: "Acme Synthetic", open_jobs: 12, remote_jobs: 3 }] },
    };
    await renderHome();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain("hiring");
    for (const title of ["Skills in demand", "Role trends", "Skill heat", "Remote and contract mix", "Hot jobs", "Salary ranges by role", "Top hiring companies"]) {
      expect(screen.getByRole("heading", { name: title })).toBeTruthy();
    }
    expect(screen.getAllByText("Python").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Hot score 87").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Not enough adverts \(1 of 5\)/).length).toBeGreaterThan(0);
    expect(screen.getByText("No contract jobs for this filter.")).toBeTruthy();
    // shares are percentages on a 0..100 scale with one decimal
    expect(screen.getAllByText(/40\.0%/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("50.0%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("30.0% of open jobs").length).toBeGreaterThan(0);
    expect(screen.getAllByText("10.0% of open jobs").length).toBeGreaterThan(0);
    expect(document.body.textContent).not.toMatch(/\b(?:1\d\d|[2-9]\d\d)%/);
  });

  it("shows the unavailable state when every request failed", async () => {
    data.value = { overview: null, skillTrends: null, roleTrends: null, hotJobs: null, remoteJobs: null, contractJobs: null, salaries: null, topCompanies: null };
    await renderHome();
    expect(screen.getByText("Market data is unavailable right now.")).toBeTruthy();
  });

  it("shows the no-jobs state", async () => {
    data.value = { overview: { open_jobs: 0, companies_hiring: 0, new_last_7_days: 0, remote_jobs: 0, remote_share: 0, contract_jobs: 0, contract_share: 0, salary_disclosed_jobs: 0, salary_disclosed_share: 0, top_roles: [], top_skills: [], region: "all", data_status: { ...status, real_jobs_count: 0 } }, skillTrends: null, roleTrends: null, hotJobs: null, remoteJobs: null, contractJobs: null, salaries: null, topCompanies: null };
    await renderHome();
    expect(screen.getByText("There are no real jobs for this filter yet.")).toBeTruthy();
  });

  it("marks a failed section as unavailable while the rest renders", async () => {
    data.value = { overview: null, skillTrends: trend("Skills"), roleTrends: null, hotJobs: list, remoteJobs: null, contractJobs: null, salaries: null, topCompanies: null };
    await renderHome();
    expect(screen.getAllByText("This section is unavailable").length).toBeGreaterThan(0);
  });
});
