import { formatFractionPercent, type AgentApplyRoute, AgentDismissReason, AgentItemRead, AgentPreferencesRead, type AgentScreeningAnswer } from "@skillradar/shared";

export const DISMISS_REASONS: { value: AgentDismissReason; label: string }[] = [
  { value: "not_interested", label: "Not interested" },
  { value: "wrong_location", label: "Wrong location" },
  { value: "salary_too_low", label: "Salary too low" },
  { value: "wrong_seniority", label: "Wrong seniority" },
  { value: "company", label: "Company" },
  { value: "visa", label: "Visa" },
  { value: "other", label: "Other" },
];

export const ROUTE_LABELS: Record<AgentApplyRoute, string> = {
  extension: "Apply on a computer with the browser extension",
  open_apply_page: "Open the apply page",
  copy_paste: "Copy and paste (no apply link)",
};

/** Only http(s) links are opened. javascript:, data: and anything unparsable return null. */
export function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.toString() : null;
  } catch {
    return null;
  }
}

export function parseList(value: string): string[] {
  return value
    .split(/[,\n]/)
    .map((part) => part.trim())
    .filter(Boolean);
}

export function formatList(values: string[]): string {
  return values.join(", ");
}

type Letter = Record<string, unknown> | undefined;

export function letterFields(letter: Letter): { subject: string; body: string } {
  return { subject: typeof letter?.subject === "string" ? letter.subject : "", body: typeof letter?.body === "string" ? letter.body : "" };
}

/** Subject, blank line, body: the text the copy buttons put on the clipboard. */
export function letterText(letter: Letter): string {
  const { subject, body } = letterFields(letter);
  return subject ? `${subject}\n\n${body}` : body;
}

/** Screening answers the user changed and filled in. Empty edits are not sent. */
export function changedAnswers(item: AgentItemRead, edits: Record<string, string>): { key: string; answer: string }[] {
  return (item.pack?.screening_answers ?? [])
    .filter((a) => {
      const value = edits[a.key];
      return value !== undefined && value.trim() !== "" && value !== (a.answer ?? "");
    })
    .map((a) => ({ key: a.key, answer: edits[a.key] }));
}

/** Answers that still need the user: flagged needs_input and not filled in on screen. */
export function openAnswerKeys(item: AgentItemRead, edits: Record<string, string>): string[] {
  return (item.pack?.screening_answers ?? []).filter((a) => a.needs_input && (edits[a.key] ?? a.answer ?? "").trim() === "").map((a) => a.key);
}

/** A drafted answer the user has not approved yet. It is never offered for copying. */
export function awaitingApproval(answer: Partial<Pick<AgentScreeningAnswer, "suggested" | "approved">>): boolean {
  return answer.suggested === true && answer.approved !== true;
}
/** The CV facts an answer was built from, as "kind: text". Entries without text are dropped. */
export function evidenceLines(answer: Pick<AgentScreeningAnswer, "evidence">): string[] {
  return (answer.evidence ?? [])
    .filter((e) => typeof e?.text === "string" && e.text.trim() !== "")
    .map((e) => `${e.kind ?? "cv"}: ${e.text}`);
}
export function missingLine(answer: Pick<AgentScreeningAnswer, "missing">): string | null {
  const missing = (answer.missing ?? []).filter((m) => typeof m === "string" && m.trim() !== "");
  return missing.length ? `Asked for but not on your CV: ${missing.join(", ")}` : null;
}
export function guardrailFlags(guardrail: unknown): string[] {
  const list = (guardrail as { violations?: unknown } | undefined)?.violations;
  if (!Array.isArray(list)) return [];
  return list.map((v: { kind?: string; value?: string }) => `${v.kind ?? "issue"}${v.value ? ` (${v.value})` : ""}`);
}

export function whyPicked(item: AgentItemRead): string | null {
  const why = item.explanation.why;
  return typeof why === "string" && why ? why : null;
}

export function itemSubtitle(item: AgentItemRead): string {
  const { company_name, city, work_mode } = item.job;
  return [company_name ?? "Unknown company", city, work_mode].filter(Boolean).join(" · ");
}

/** "3 waiting, 1 approved" style summary of the queue counts. */
export function queueSummary(queue: Record<string, unknown>): string {
  const count = (key: string) => (typeof queue[key] === "number" ? (queue[key] as number) : 0);
  return `${count("pending")} waiting, ${count("approved")} approved, ${count("applied")} applied`;
}

/** A readable message for the two expected run errors, 409 agent_paused and 429 manual_run_limit_reached. */
export function runErrorMessage(status: number | undefined): string {
  if (status === 409) return "The agent is paused. Resume it to run the shortlist.";
  if (status === 429) return "You have used today's manual runs.";
  return "Could not run the shortlist.";
}

export function percent(rate: number | null): string {
  return rate === null ? "not enough data" : formatFractionPercent(rate);
}

export const NOTIFICATION_KIND_LABELS: Record<string, string> = {
  agent_shortlist_ready: "Daily shortlist is ready",
  followup: "Follow-up reminders",
  interview_prep: "Interview preparation reminders",
  near_miss: "Weekly skill suggestions",
  job_alert_match: "Job alert matches",
};

/** "HH:MM" or "HH:MM:SS" to "HH:MM"; anything else is rejected so the API never sees a malformed time. */
export function normaliseTime(value: string): string | null | "invalid" {
  const trimmed = value.trim();
  if (trimmed === "") return null;
  const match = /^([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?$/.exec(trimmed);
  return match ? `${match[1].padStart(2, "0")}:${match[2]}` : "invalid";
}

/** The preferences a phone can change. Everything else is left to the web settings. */
export function preferencesPatch(prefs: AgentPreferencesRead, edits: { titles: string; countries: string; salaryFloor: string; shortlistSize: string }) {
  const size = Number(edits.shortlistSize);
  return {
    enabled: prefs.enabled,
    titles: parseList(edits.titles),
    countries: parseList(edits.countries).map((c) => c.toUpperCase()),
    salary_floor: edits.salaryFloor.trim() === "" ? null : Number(edits.salaryFloor),
    shortlist_size: Number.isInteger(size) ? Math.min(10, Math.max(1, size)) : prefs.shortlist_size,
  };
}
