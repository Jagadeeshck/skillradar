// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import type { SalaryItem } from "@skillradar/shared";
import { afterEach, describe, expect, it } from "vitest";
import { Donut } from "@/components/charts/donut";
import { RadialGauge } from "@/components/charts/radial-gauge";
import { RankBars } from "@/components/charts/rank-bars";
import { SalaryRangePlot } from "@/components/charts/salary-range";
import { SkillHeat } from "@/components/charts/skill-heat";
import { Sparkline } from "@/components/charts/sparkline";

afterEach(cleanup);

function widthsOf(container: HTMLElement): number[] {
  return Array.from(container.querySelectorAll("tbody tr td:last-child")).map((cell) => Number(cell.textContent));
}

describe("RankBars", () => {
  it("labels the chart, ships a hidden table and keeps bar lengths in 0..100", () => {
    const { container } = render(<RankBars label="Top skills" items={[{ label: "Python", value: 40, detail: "40%" }, { label: "SQL", value: 10, detail: "10%" }, { label: "Odd", value: Number.NaN, detail: "?" }]} />);
    expect(container.querySelector('[role="img"]')?.getAttribute("aria-label")).toContain("Python 40%");
    expect(container.querySelector("table.sr-only-table")).not.toBeNull();
    expect(widthsOf(container)).toEqual([100, 25, 0]);
  });

  it("handles empty input", () => {
    const { container } = render(<RankBars label="Nothing" items={[]} />);
    expect(container.querySelector('[role="img"]')?.getAttribute("aria-label")).toBe("Nothing: no data");
  });
});

describe("Donut", () => {
  it("reports whole percentages that sum to a sane total", () => {
    const { container } = render(<Donut label="Remote" segments={[{ label: "Remote", value: 30 }, { label: "Not remote", value: 70 }]} />);
    expect(container.querySelector("svg")?.getAttribute("aria-label")).toBe("Remote: Remote 30%, Not remote 70%");
    expect(widthsOf(container)).toEqual([30, 70]);
  });

  it("copes with a zero total and NaN", () => {
    const { container } = render(<Donut label="Empty" segments={[{ label: "A", value: 0 }, { label: "B", value: Number.NaN }]} />);
    expect(widthsOf(container)).toEqual([0, 0]);
    expect(container.querySelectorAll("circle").length).toBe(1);
  });
});

describe("RadialGauge", () => {
  it.each([
    [0.91, 91],
    [1.4, 100],
    [-0.2, 0],
    [Number.NaN, 0],
    [null, 0],
  ])("fraction %s shows %s%%", (fraction, expected) => {
    const { container, getByRole } = render(<RadialGauge fraction={fraction} label="Fit" />);
    expect(getByRole("img").getAttribute("aria-label")).toBe(`Fit: ${expected}%`);
    expect(container.querySelector("table")?.textContent).toContain(String(expected));
  });
});

describe("Sparkline", () => {
  it("draws a line for two points and drops NaN", () => {
    const { container } = render(<Sparkline label="Python share" values={[0.2, Number.NaN, 0.3]} />);
    expect(container.querySelector("path")).not.toBeNull();
    expect(container.querySelectorAll("tbody tr").length).toBe(2);
  });

  it("renders no path for empty input and still has a label", () => {
    const { container, getByRole } = render(<Sparkline label="Empty" values={[]} />);
    expect(container.querySelector("path")).toBeNull();
    expect(getByRole("img").getAttribute("aria-label")).toBe("Empty: no data");
  });
});

describe("SkillHeat", () => {
  it("shows clamped percentages and a table", () => {
    const { container } = render(<SkillHeat label="Skills" items={[{ name: "Go", share: 0.456 }, { name: "Rust", share: 0.034 }, { name: "Bad", share: 3 }]} />);
    expect(widthsOf(container)).toEqual([46, 3, 100]);
    expect(container.textContent).toContain("3.4%");
  });
});

describe("SalaryRangePlot", () => {
  const items: SalaryItem[] = [
    { group: "Data Engineer", currency: "GBP", p25: 50000, median: 60000, p75: 70000, sample_size: 12, status: "ok" },
    { group: "Platform", currency: "GBP", p25: null, median: null, p75: null, sample_size: 2, status: "insufficient_data" },
  ];

  it("plots ok groups and marks thin groups as not enough adverts", () => {
    const { container, getByRole } = render(<SalaryRangePlot items={items} minSample={5} />);
    expect(getByRole("img").getAttribute("aria-label")).toContain("Platform not enough adverts");
    expect(container.textContent).toContain("Not enough adverts (2 of 5)");
    expect(container.querySelectorAll("table tbody tr").length).toBe(2);
    for (const rect of Array.from(container.querySelectorAll("svg rect"))) {
      const x = Number(rect.getAttribute("x"));
      expect(x).toBeGreaterThanOrEqual(0);
      expect(x).toBeLessThanOrEqual(100);
    }
  });

  it("renders empty input", () => {
    const { getByRole } = render(<SalaryRangePlot items={[]} minSample={5} />);
    expect(getByRole("img").getAttribute("aria-label")).toBe("Salary ranges by role: no data");
  });
});
