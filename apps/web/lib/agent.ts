import type { AgentActivityRead, AgentItemRead } from "@/lib/api";

export const DISMISS_REASONS = [
  { value: "not_interested", label: "Not interested" },
  { value: "wrong_location", label: "Wrong location" },
  { value: "salary_too_low", label: "Salary too low" },
  { value: "wrong_seniority", label: "Wrong seniority" },
  { value: "company", label: "Company" },
  { value: "visa", label: "Visa" },
  { value: "other", label: "Other" },
] as const;

export const ROUTE_LABELS: Record<AgentItemRead["ats"]["route"], string> = {
  extension: "Apply with the browser extension",
  open_apply_page: "Open the apply page",
  copy_paste: "Copy and paste (no apply link)",
};

/** Only http(s) links are opened. Anything else (javascript:, data:) is ignored. */
export function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.toString() : null;
  } catch {
    return null;
  }
}

export function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

function text(value: unknown): string | null {
  return typeof value === "string" && value ? value : null;
}

export function activityText(row: AgentActivityRead): string {
  const detail = row.detail ?? {};
  const job = [text(detail.title), text(detail.company)].filter(Boolean).join(" at ");
  const labels: Record<string, string> = {
    shortlisted: "Shortlisted",
    approved: "You approved",
    dismissed: "You dismissed",
    applied: "You marked as applied",
    pack_edited: "You edited the pack for",
    pack_regenerated: "Pack regenerated for",
    pack_failed: "Pack could not be built for",
    agent_paused: "Agent paused",
    agent_resumed: "Agent resumed",
    shortlist_run: "Daily shortlist ran",
    shortlist_manual_run: "Shortlist run by you",
  };
  const label = labels[row.kind] ?? row.kind.replace(/_/g, " ");
  if (row.kind.startsWith("shortlist_run") || row.kind === "shortlist_manual_run") {
    const created = typeof detail.created === "number" ? detail.created : 0;
    return `${label}: ${created} new`;
  }
  return job ? `${label} ${job}` : label;
}

/** Plain-text copy pack for one item, used by the copy buttons. */
export function packLetterText(letter: Record<string, unknown> | undefined): string {
  const subject = text(letter?.subject);
  const body = text(letter?.body) ?? "";
  return subject ? `${subject}\n\n${body}` : body;
}
