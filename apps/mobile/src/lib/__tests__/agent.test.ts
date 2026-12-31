import type { AgentItemRead, AgentPreferencesRead } from "@skillradar/shared";
import {
  awaitingApproval,
  changedAnswers,
  evidenceLines,
  formatList,
  guardrailFlags,
  itemSubtitle,
  letterText,
  missingLine,
  normaliseTime,
  openAnswerKeys,
  parseList,
  percent,
  preferencesPatch,
  queueSummary,
  runErrorMessage,
  safeHttpUrl,
  whyPicked,
} from "../agent";

function item(overrides: Partial<AgentItemRead> = {}): AgentItemRead {
  return {
    id: 1,
    rank: 1,
    score: 71.5,
    status: "pending",
    run_date: "2026-01-05",
    application_id: null,
    decided_at: null,
    dismiss_note: null,
    dismiss_reason: null,
    ats: { ats: "greenhouse", route: "extension" },
    explanation: { why: "Matches Python and SQL." },
    job: { id: 9, title: "Data Engineer", company_name: "Acme Test Ltd", city: "London", country: "GB", work_mode: "hybrid", apply_url: "https://example.test/apply", is_open: true },
    pack: {
      resume_document_id: 3,
      cover_letter: { subject: "Application", body: "Dear team" },
      recruiter_email: {},
      screening_answers: [
        { key: "notice_period", label: "Notice period", answer: null, needs_input: true, edited: false, source: "profile", guardrail: {} },
        { key: "current_title", label: "Current title", answer: "Engineer", needs_input: false, edited: false, source: "cv", guardrail: {} },
      ],
      interview_link: "/interview?job_id=9",
      guardrail: {},
      needs_input: ["notice_period"],
      mode: "rules",
      edited_at: null,
    },
    ...overrides,
  } as AgentItemRead;
}

describe("agent helpers", () => {
  it("only opens http and https links", () => {
    expect(safeHttpUrl("https://example.test/apply?a=1")).toBe("https://example.test/apply?a=1");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpUrl("data:text/html,x")).toBeNull();
    expect(safeHttpUrl("not a url")).toBeNull();
    expect(safeHttpUrl(null)).toBeNull();
  });

  it("parses and formats comma lists", () => {
    expect(parseList(" GB, ie ,\n, DE ")).toEqual(["GB", "ie", "DE"]);
    expect(formatList(["a", "b"])).toBe("a, b");
  });

  it("builds copy text with the subject first", () => {
    expect(letterText({ subject: "Hello", body: "Body" })).toBe("Hello\n\nBody");
    expect(letterText({ body: "Body only" })).toBe("Body only");
    expect(letterText(undefined)).toBe("");
  });

  it("sends only screening answers that were changed and not empty", () => {
    const base = item();
    expect(changedAnswers(base, {})).toEqual([]);
    expect(changedAnswers(base, { notice_period: "  ", current_title: "Engineer" })).toEqual([]);
    expect(changedAnswers(base, { notice_period: "1 month", current_title: "Senior Engineer" })).toEqual([
      { key: "notice_period", answer: "1 month" },
      { key: "current_title", answer: "Senior Engineer" },
    ]);
  });

  it("lists answers that still need the user", () => {
    expect(openAnswerKeys(item(), {})).toEqual(["notice_period"]);
    expect(openAnswerKeys(item(), { notice_period: "1 month" })).toEqual([]);
  });

  it("reads guardrail flags and the why sentence", () => {
    expect(guardrailFlags({ ok: false, violations: [{ kind: "employer", value: "Acme" }, { kind: "skill" }] })).toEqual(["employer (Acme)", "skill"]);
    expect(guardrailFlags({})).toEqual([]);
    expect(guardrailFlags(undefined)).toEqual([]);
    expect(whyPicked(item())).toBe("Matches Python and SQL.");
    expect(whyPicked(item({ explanation: {} }))).toBeNull();
  });

  it("describes items, queue counts, rates and run errors", () => {
    expect(itemSubtitle(item())).toBe("Acme Test Ltd · London · hybrid");
    expect(queueSummary({ pending: 3, approved: 1, applied: 0, dismissed: 5 })).toBe("3 waiting, 1 approved, 0 applied");
    expect(percent(null)).toBe("not enough data");
    expect(percent(0.256)).toBe("26%");
    expect(runErrorMessage(409)).toMatch(/paused/);
    expect(runErrorMessage(429)).toMatch(/manual runs/);
    expect(runErrorMessage(500)).toBe("Could not run the shortlist.");
  });

  it("validates quiet-hours times", () => {
    expect(normaliseTime("")).toBeNull();
    expect(normaliseTime("22:30")).toBe("22:30");
    expect(normaliseTime("7:05:00")).toBe("07:05");
    expect(normaliseTime("25:00")).toBe("invalid");
    expect(normaliseTime("late")).toBe("invalid");
  });

  it("builds the phone preferences patch with clamped size and a clearable salary floor", () => {
    const prefs = { enabled: true, shortlist_size: 5 } as AgentPreferencesRead;
    expect(preferencesPatch(prefs, { titles: "Data Engineer, SRE", countries: "gb, ie", salaryFloor: "", shortlistSize: "50" })).toEqual({
      enabled: true,
      titles: ["Data Engineer", "SRE"],
      countries: ["GB", "IE"],
      salary_floor: null,
      shortlist_size: 10,
    });
    expect(preferencesPatch(prefs, { titles: "", countries: "", salaryFloor: "60000", shortlistSize: "x" }).shortlist_size).toBe(5);
  });
  it("treats a suggested, unapproved answer as awaiting approval", () => {
    expect(awaitingApproval({ suggested: true, approved: false })).toBe(true);
    expect(awaitingApproval({ suggested: true, approved: true })).toBe(false);
    expect(awaitingApproval({ suggested: false, approved: false })).toBe(false);
    expect(awaitingApproval({})).toBe(false);
  });
  it("lists evidence with text and the skills missing from the CV", () => {
    expect(evidenceLines({ evidence: [{ kind: "employer", text: "Acme Test Ltd" }, { kind: "skill", text: " " }, { text: "SQL" }] })).toEqual(["employer: Acme Test Ltd", "cv: SQL"]);
    expect(evidenceLines({})).toEqual([]);
    expect(missingLine({ missing: ["Kafka", "Go"] })).toBe("Asked for but not on your CV: Kafka, Go");
    expect(missingLine({ missing: [] })).toBeNull();
    expect(missingLine({})).toBeNull();
  });
});
