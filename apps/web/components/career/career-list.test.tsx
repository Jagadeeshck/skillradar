// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
vi.mock("@/lib/api", () => ({ putJobFitFeedback: vi.fn(async () => ({})), deleteJobFitFeedback: vi.fn() }));
import { CareerList } from "@/components/career/career-list";
import type { CareerGraphNode } from "@/lib/api";

afterEach(cleanup);
const row = (over: Partial<CareerGraphNode>): CareerGraphNode => ({ id: "1", kind: "company", label: "Acme", fit: 80, open_jobs: 4, tier: null, flags: [], href: null, detail: null, why: null, missing: [], ...over });

describe("CareerList", () => {
  it("shows whole-number fits, never above 100, and flags thin companies", () => {
    render(<CareerList rows={[row({ fit: 100 }), row({ id: "2", label: "Beta", fit: 64, open_jobs: 1, flags: ["Few open roles"] })]} canChoose onChoose={() => undefined} />);
    expect(screen.getByText("100% fit")).toBeTruthy();
    expect(screen.getByText("64% fit")).toBeTruthy();
    expect(screen.getByText("Few open roles")).toBeTruthy();
  });
  it("says there is no fit instead of 0% when there is no resume", () => {
    render(<CareerList rows={[row({ fit: null })]} canChoose onChoose={() => undefined} />);
    expect(screen.getByText("No fit yet")).toBeTruthy();
    expect(screen.queryByText(/0% fit/)).toBeNull();
  });
  it("chooses a row, and links jobs to their page", () => {
    const onChoose = vi.fn();
    const { rerender } = render(<CareerList rows={[row({})]} canChoose onChoose={onChoose} />);
    fireEvent.click(screen.getByRole("button", { name: "Explore Acme" }));
    expect(onChoose).toHaveBeenCalledOnce();
    rerender(<CareerList rows={[row({ kind: "job", id: "9", label: "Search Engineer", href: "/jobs/9" })]} canChoose={false} onChoose={onChoose} />);
    expect(screen.getByRole("link", { name: "Open job" }).getAttribute("href")).toBe("/jobs/9");
  });
  it("shows fit feedback controls on job rows with a fit, starting from an earlier vote", () => {
    render(<CareerList rows={[row({ kind: "job", id: "9", label: "Search Engineer", href: "/jobs/9" }), row({ kind: "job", id: "10", label: "Data Engineer", fit: 55 })]} canChoose={false} onChoose={() => undefined} feedback={{ "10": { job_id: 10, verdict: "good", reason: null } }} />);
    expect(screen.getByRole("button", { name: "Not a fit" })).toBeTruthy();
    expect(screen.getByText("Marked good fit")).toBeTruthy();
  });
});
