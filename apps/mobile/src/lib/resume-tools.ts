import type { AtsCheckItem, AtsCheckResponse, RewriteSuggestionRead, SpellcheckResponse, UserRole } from "@skillradar/shared";

export const BAND_LABELS: Record<AtsCheckResponse["band"], string> = {
  good: "Good",
  needs_work: "Needs work",
  at_risk: "At risk",
};

export const CHECK_STATUS_LABELS: Record<AtsCheckItem["status"], string> = {
  pass: "Pass",
  warn: "Warning",
  fail: "Fail",
  not_assessed: "Not assessed",
};

/** Same bands as the API: 80 and above good, 60 to 79 needs work, below 60 at risk. */
export function scoreBandLabel(score: number): string {
  if (score >= 80) return BAND_LABELS.good;
  if (score >= 60) return BAND_LABELS.needs_work;
  return BAND_LABELS.at_risk;
}

/** Resume tools (ATS check, versions, letters, interview prep, graph) are for job seekers only. */
export function canUseCareerTools(role: UserRole | null | undefined): boolean {
  return role === "job_seeker";
}

/** One line for the spelling summary. Counts only, never the words. */
export function spellingSummary(result: Pick<SpellcheckResponse, "issue_count" | "counts">): string {
  if (result.issue_count === 0) return "No spelling or grammar issues found.";
  const parts = Object.entries(result.counts)
    .filter(([, count]) => Number(count) > 0)
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .map(([kind, count]) => `${count} ${kind}`);
  return `${result.issue_count} issue${result.issue_count === 1 ? "" : "s"}: ${parts.join(", ")}`;
}

/** Only pending suggestions can be accepted or rejected. Blocked ones are shown as not acceptable. */
export function canDecide(suggestion: Pick<RewriteSuggestionRead, "status">): boolean {
  return suggestion.status === "pending";
}

export function pendingCount(suggestions: Pick<RewriteSuggestionRead, "status">[]): number {
  return suggestions.filter(canDecide).length;
}
