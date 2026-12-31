// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({
  getIngestionHealth: vi.fn(),
  listDiscoveredBoards: vi.fn(),
  approveDiscoveredBoard: vi.fn(),
  rejectDiscoveredBoard: vi.fn(),
}));
vi.mock("@/lib/api", () => api);
import { DiscoveredBoardsSection, IngestionHealthSection } from "@/components/ingestion/health-section";
afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());
const now = new Date("2026-03-01T12:00:00Z");
const health = {
  batches: [{ id: 1, started_at: "2026-03-01T06:00:00Z", trigger: "scheduled", status: "completed", boards_ok: 2, boards_total: 3, jobs_closed: 4, jobs_reopened: 1 }],
  boards: [
    { id: 1, company_name: "Acme", provider: "greenhouse", enabled: true, consecutive_failures: 0, last_complete_at: "2026-03-01T06:00:00Z", last_job_count: 10, last_status: "completed" },
    { id: 2, company_name: "Globex", provider: "lever", enabled: true, consecutive_failures: 3, last_complete_at: null, last_job_count: 0, last_status: "failed" },
    { id: 3, company_name: "Initech", provider: "ashby", enabled: true, consecutive_failures: 0, last_complete_at: "2026-02-20T06:00:00Z", last_job_count: 5, last_status: "completed" },
  ],
  jobs: { open: 120, closed: 30, closed_24h: 2, closed_7d: 9 },
  index: { elasticsearch_open: 118, postgres_open: 120 },
  catchup: { schedule_enabled: true, threshold_hours: 24, needed: true, last_finished_at: "2026-02-28T06:00:00Z" },
};
describe("IngestionHealthSection", () => {
  it("shows counts, board states, mismatch warning and catch-up", async () => {
    api.getIngestionHealth.mockResolvedValue(health);
    render(<IngestionHealthSection now={now} />);
    await waitFor(() => expect(screen.getByTestId("board-table")).toBeTruthy());
    expect(screen.getByText("120")).toBeTruthy();
    const rows = screen.getByTestId("board-table").querySelectorAll("tbody tr");
    expect(rows[0].textContent).toContain("ok");
    expect(rows[1].textContent).toContain("failing");
    expect(rows[1].textContent).toContain("3 failures in a row");
    expect(rows[2].textContent).toContain("stale");
    expect(screen.getByTestId("index-mismatch").textContent).toContain("118");
    expect(screen.getByTestId("catchup").textContent).toContain("catch-up run is due");
  });
  it("shows no mismatch when counts agree", async () => {
    api.getIngestionHealth.mockResolvedValue({ ...health, index: { elasticsearch_open: 120, postgres_open: 120 } });
    render(<IngestionHealthSection now={now} />);
    await waitFor(() => expect(screen.getByTestId("board-table")).toBeTruthy());
    expect(screen.queryByTestId("index-mismatch")).toBeNull();
  });
});
describe("DiscoveredBoardsSection", () => {
  it("approves a board and removes it from the list", async () => {
    api.listDiscoveredBoards.mockResolvedValue([{ id: 7, company_name: "Newco", provider: "lever", board_id: "newco", enabled: false, origin: "discovered", review_status: "pending" }]);
    api.approveDiscoveredBoard.mockResolvedValue({});
    render(<DiscoveredBoardsSection />);
    await waitFor(() => expect(screen.getByText("Newco")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(screen.getByText("No boards waiting for review.")).toBeTruthy());
    expect(api.approveDiscoveredBoard).toHaveBeenCalledWith(7);
  });
  it("shows the error when approval is refused", async () => {
    api.listDiscoveredBoards.mockResolvedValue([{ id: 7, company_name: "Newco", provider: "lever", board_id: "newco", enabled: false, origin: "discovered", review_status: "pending" }]);
    api.rejectDiscoveredBoard.mockRejectedValue(new Error("API request failed: 409"));
    render(<DiscoveredBoardsSection />);
    await waitFor(() => expect(screen.getByText("Newco")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("409"));
    expect(screen.getByText("Newco")).toBeTruthy();
  });
});
