// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ResumeList, ResumeSummary } from "@/lib/api";
import * as api from "@/lib/api";
import { ResumesPanel } from "./resumes-panel";

vi.mock("@/lib/api", () => ({
  listResumes: vi.fn(),
  deleteResume: vi.fn(),
  updateResume: vi.fn(),
  uploadResume: vi.fn(),
  replaceResumeFile: vi.fn(),
  reparseResume: vi.fn(),
}));
afterEach(cleanup);
beforeEach(() => vi.clearAllMocks());

function resume(over: Partial<ResumeSummary>): ResumeSummary {
  return {
    id: 1, display_name: "Sample resume", label: null, original_filename: "sample.pdf", created_at: "2026-03-02T10:00:00Z", updated_at: "2026-03-02T10:00:00Z",
    is_primary: false, skill_count: 4, top_titles: ["Search engineer"], parser: "rules", seniority: null, years_experience: null, file_checks: null, scores: null, ...over,
  } as ResumeSummary;
}
const list = (items: ResumeSummary[], max = 5): ResumeList => ({ items, max_resumes: max });

describe("ResumesPanel", () => {
  it("lists resumes with the parsed role, skills summary and a Primary pill", async () => {
    vi.mocked(api.listResumes).mockResolvedValue(list([resume({ id: 1, is_primary: true }), resume({ id: 2, display_name: "Second resume", skill_count: 1 })]));
    render(<ResumesPanel />);
    expect(await screen.findByText("Sample resume")).toBeTruthy();
    expect(screen.getAllByText("Primary")).toHaveLength(1);
    expect(screen.getAllByText(/Parsed role: Search engineer/).length).toBe(2);
    expect(screen.getByText(/1 skill found/)).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "Set as primary" })).toHaveLength(1);
  });

  it("calls DELETE only after the user confirms", async () => {
    vi.mocked(api.listResumes).mockResolvedValue(list([resume({ id: 7 })]));
    vi.mocked(api.deleteResume).mockResolvedValue(undefined);
    const onChanged = vi.fn();
    render(<ResumesPanel onChanged={onChanged} />);
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    const dialog = screen.getByRole("alertdialog");
    expect(dialog.textContent).toMatch(/resume text, extracted skills and versions made from it are permanently removed/);
    expect(api.deleteResume).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(api.deleteResume).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    await waitFor(() => expect(api.deleteResume).toHaveBeenCalledWith(7));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
  });

  it("sets primary and renames inline", async () => {
    vi.mocked(api.listResumes).mockResolvedValue(list([resume({ id: 3 })]));
    vi.mocked(api.updateResume).mockResolvedValue({} as never);
    render(<ResumesPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Set as primary" }));
    await waitFor(() => expect(api.updateResume).toHaveBeenCalledWith(3, { is_primary: true }));
    fireEvent.click(await screen.findByRole("button", { name: "Rename" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Backend CV" } });
    fireEvent.click(screen.getByRole("button", { name: "Save name" }));
    await waitFor(() => expect(api.updateResume).toHaveBeenCalledWith(3, { label: "Backend CV" }));
  });

  it("disables upload at the cap and says why", async () => {
    vi.mocked(api.listResumes).mockResolvedValue(list([resume({ id: 1 }), resume({ id: 2 })], 2));
    render(<ResumesPanel />);
    expect(await screen.findByText(/reached the limit of 2 resumes/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Upload a resume" }) as HTMLButtonElement).disabled).toBe(true);
  });
  it("shows an error with Retry when the list cannot be loaded, never an endless spinner", async () => {
    vi.mocked(api.listResumes).mockRejectedValueOnce(new Error("API request timed out")).mockResolvedValueOnce(list([resume({ id: 3, is_primary: true })]));
    render(<ResumesPanel />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/could not be loaded/);
    expect(screen.queryByText(/Loading your resumes/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Sample resume")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(api.listResumes).toHaveBeenCalledTimes(2);
  });
  it("shows the empty state when the list loads with no resumes", async () => {
    vi.mocked(api.listResumes).mockResolvedValue(list([]));
    render(<ResumesPanel />);
    expect(await screen.findByText(/No resumes yet/)).toBeTruthy();
    expect(screen.queryByText(/Loading your resumes/)).toBeNull();
  });
});
