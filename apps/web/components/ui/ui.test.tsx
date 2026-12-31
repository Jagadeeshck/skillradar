// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MetricCard } from "@/components/dashboard/metric-card";
import { EmptyState } from "@/components/ui/empty-state";
import { StatCard } from "@/components/ui/stat-card";
import { TrendChip } from "@/components/ui/trend-chip";

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));

afterEach(cleanup);

describe("StatCard", () => {
  it("shows title, value, detail and trend", () => {
    render(<StatCard title="Open jobs" value="1,204" detail="42 new" trend={<TrendChip changePp={1.234} label="Open jobs" />} />);
    expect(screen.getByText("Open jobs")).toBeTruthy();
    expect(screen.getByText("1,204")).toBeTruthy();
    expect(screen.getByText("42 new")).toBeTruthy();
    expect(screen.getByText("+1.2 pp")).toBeTruthy();
  });

  it("MetricCard delegates to StatCard", () => {
    render(<MetricCard title="Total jobs" value="7" detail="stored" />);
    expect(screen.getByRole("heading", { name: "Total jobs" })).toBeTruthy();
    expect(screen.getByText("7")).toBeTruthy();
  });
});

describe("TrendChip", () => {
  it("encodes direction in the label, not only colour", () => {
    const { container } = render(<TrendChip changePp={-2} label="Rust" />);
    expect(container.querySelector("[data-direction]")?.getAttribute("data-direction")).toBe("down");
    expect(screen.getByLabelText("Rust -2.0 pp")).toBeTruthy();
  });

  it("renders nothing without a finite value", () => {
    const { container } = render(<TrendChip changePp={Number.NaN} />);
    expect(container.firstChild).toBeNull();
  });
});

describe("EmptyState", () => {
  it("renders title, description and action", () => {
    render(<EmptyState title="Nothing yet" description="Load some jobs." action={<a href="/x">Go</a>} />);
    expect(screen.getByText("Nothing yet")).toBeTruthy();
    expect(screen.getByText("Load some jobs.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Go" })).toBeTruthy();
  });
});
