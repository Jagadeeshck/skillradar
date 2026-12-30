// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApplicationKit } from "@/components/jobs/application-kit";
const getCareerJobBrief = vi.fn();
const updateApplication = vi.fn();
const createApplication = vi.fn();
vi.mock("@/components/auth/seeker-only", () => ({ SeekerOnly: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock("@/components/jobs/application-documents", () => ({ ApplicationDocuments: () => <div>letter editor</div> }));
vi.mock("@/lib/telemetry", () => ({ trackEvent: () => Promise.resolve() }));
vi.mock("@/lib/api", () => ({
  getCareerJobBrief: () => getCareerJobBrief(),
  updateApplication: (...args: unknown[]) => updateApplication(...args),
  createApplication: (...args: unknown[]) => createApplication(...args),
  createResumeDocument: vi.fn(),
  tailorResumeDocument: vi.fn(),
}));
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});
function brief(over: Record<string, unknown> = {}) {
  return {
    needs_resume: false,
    job: { id: 7, title: "Search Engineer", location: "London", apply_url: "https://example.test/apply" },
    fit: 82, why: ["Elasticsearch"], missing: ["Kafka"], revise: ["Kafka"], roles: [],
    company: { id: 3, name: "Acme", href: "/companies/3", open_jobs: 4, benefits: [], reviews: { count: 0, thin: true }, note: "Review data is thin, so this summary relies on job data." },
    artefacts: { application_id: 11, application_status: "saved", interview_prep_id: null, base_resume_document_id: null, tailored_resume_document_id: null, cover_letter_id: null },
    ...over,
  };
}
describe("ApplicationKit", () => {
  it("shows the fit and only marks applied when the user clicks", async () => {
    getCareerJobBrief.mockResolvedValue(brief());
    updateApplication.mockResolvedValue({});
    render(<ApplicationKit jobId={7} />);
    expect(await screen.findByText("82% fit")).toBeTruthy();
    expect(screen.getByText("Review data is thin, so this summary relies on job data.")).toBeTruthy();
    expect(updateApplication).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "I applied" }));
    await waitFor(() => expect(updateApplication).toHaveBeenCalledWith(11, { status: "applied" }));
    expect((screen.getByRole("link", { name: "Open employer page" }) as HTMLAnchorElement).href).toBe("https://example.test/apply");
  });
  it("asks for a resume instead of showing 0% fit", async () => {
    getCareerJobBrief.mockResolvedValue(brief({ needs_resume: true, fit: null, why: [], missing: [] }));
    render(<ApplicationKit jobId={7} />);
    expect(await screen.findByText(/Add a resume to see how well you fit/)).toBeTruthy();
    expect(screen.queryByText(/% fit/)).toBeNull();
  });
});
