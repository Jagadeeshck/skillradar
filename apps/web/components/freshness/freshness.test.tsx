// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { ClosedChip } from "@/components/freshness/closed-chip";
import { FreshnessBadge } from "@/components/freshness/freshness-badge";
afterEach(cleanup);
const now = new Date("2026-03-01T12:00:00Z");
describe("FreshnessBadge", () => {
  it("shows the relative time with a per-provider tooltip", () => {
    render(<FreshnessBadge now={now} freshness={{ last_successful_ingestion_at: "2026-03-01T09:00:00Z", open_jobs: 10, providers: [{ provider: "greenhouse", state: "fresh", boards: 2 }, { provider: "lever", state: "failing", boards: 1 }] }} />);
    expect(screen.getByText("Updated 3 h ago")).toBeTruthy();
    expect(screen.getByTestId("freshness-badge").getAttribute("title")).toBe("greenhouse: fresh, lever: failing");
  });
  it("renders nothing when freshness is unknown", () => {
    const { container } = render(<FreshnessBadge freshness={null} />);
    expect(container.textContent).toBe("");
  });
});
describe("ClosedChip", () => {
  it("shows the closed date", () => {
    render(<ClosedChip closedAt="2026-02-20T10:00:00Z" />);
    expect(screen.getByTestId("closed-chip").textContent).toBe("Closed 20/02/2026");
  });
  it("falls back to plain Closed", () => {
    render(<ClosedChip />);
    expect(screen.getByTestId("closed-chip").textContent).toBe("Closed");
  });
});
