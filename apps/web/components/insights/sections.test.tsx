// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import type { InsightsOverview, TrendResponse } from "@skillradar/shared";
import { afterEach, describe, expect, it } from "vitest";
import { BarRow } from "@/components/insights/bars";
import { OverviewCards, TrendCard } from "@/components/insights/sections";

afterEach(cleanup);

const status = { real_jobs_count: 3846, last_ingested_at: null, attribution: [] };
function overview(patch: Partial<InsightsOverview> = {}): InsightsOverview {
  return {
    region: "all", country: null, open_jobs: 3846, new_last_7_days: 10, remote_jobs: 994, remote_share: 25.8, contract_jobs: 39, contract_share: 1.0,
    companies_hiring: 39, salary_disclosed_jobs: 685, salary_disclosed_share: 17.8, top_skills: [], top_roles: [], data_status: status, ...patch,
  } as InsightsOverview;
}
function trend(items: Array<[string, number, number | null]>, available = true): TrendResponse {
  return {
    trend_available: available, label: "Rising", window_days: 30, region: "all", country: null, current_jobs_total: 100, previous_jobs_total: 100, data_status: status,
    items: items.map(([name, current_share, change_pp]) => ({ name, current_jobs: 1, previous_jobs: 1, current_share, previous_share: 0, change_pp, relative_growth: null })),
  } as TrendResponse;
}

describe("OverviewCards", () => {
  it("shows salary share on a 0..100 scale and separate remote and contract cards", () => {
    render(<OverviewCards overview={overview()} />);
    expect(screen.getByText("17.8%")).toBeTruthy();
    expect(screen.getByText("994")).toBeTruthy();
    expect(screen.getByText("25.8% of open jobs")).toBeTruthy();
    expect(screen.getByText("39", { selector: "div" })).toBeTruthy();
    expect(screen.getByText("1.0% of open jobs")).toBeTruthy();
    expect(screen.queryByText(/1780%/)).toBeNull();
  });
  it.each([[0, "0.0%"], [1, "1.0%"], [50, "50.0%"], [100, "100.0%"], [1780, "100.0%"], [-5, "0.0%"]])("renders salary share %s as %s", (share, text) => {
    render(<OverviewCards overview={overview({ salary_disclosed_share: share })} />);
    expect(screen.getByText(text)).toBeTruthy();
  });
});

describe("TrendCard", () => {
  it.each([[0, "0.0%"], [1, "1.0%"], [50, "50.0%"], [100, "100.0%"], [1727, "100.0%"]])("renders share %s as %s with a proportional bar", (share, text) => {
    const { container } = render(<TrendCard title="Skills" trend={trend([["GCP", share, null]], false)} />);
    expect(screen.getByText(text)).toBeTruthy();
    const bar = container.querySelector(".bg-primary") as HTMLElement | null;
    const expected = Math.min(100, Math.max(0, share));
    expect(bar?.style.width ?? "0%").toBe(expected === 0 ? "0%" : `${Math.max(2, Math.round(expected))}%`);
  });
  it("shows deltas on the same scale as the share", () => {
    render(<TrendCard title="Skills" trend={trend([["GCP", 17.27, 16], ["AI/ML", 18.78, -5.46]])} />);
    expect(screen.getByText("17.3% (+16.0 pp)")).toBeTruthy();
    expect(screen.getByText("18.8% (-5.5 pp)")).toBeTruthy();
  });
});

describe("BarRow", () => {
  it("never exceeds 100% or goes below 0%", () => {
    const { container } = render(<><BarRow label="a" value={250} max={100} detail="x" /><BarRow label="b" value={-4} max={100} detail="y" /><BarRow label="c" value={5} max={0} detail="z" /></>);
    const widths = Array.from(container.querySelectorAll<HTMLElement>(".bg-primary")).map((el) => el.style.width);
    expect(widths).toEqual(["100%", "0%", "0%"]);
  });
});
