import type { ApplicationRead, ApplicationStatus } from "@skillradar/shared";
export const STATUS_ORDER: ApplicationStatus[] = ["saved", "applied", "interviewing", "offer", "rejected"];
export const STATUS_LABELS: Record<ApplicationStatus, string> = {
  saved: "Saved",
  applied: "Applied",
  interviewing: "Interviewing",
  offer: "Offer",
  rejected: "Rejected",
};
/** The next stage in the pipeline, or null when there is none (offer, rejected). */
export function nextStatus(status: ApplicationStatus): ApplicationStatus | null {
  if (status === "offer" || status === "rejected") return null;
  const index = STATUS_ORDER.indexOf(status);
  return STATUS_ORDER[index + 1] ?? null;
}
/** Groups applications by status in pipeline order, omitting empty statuses. */
export function groupByStatus(items: ApplicationRead[]): { status: ApplicationStatus; items: ApplicationRead[] }[] {
  return STATUS_ORDER.map((status) => ({ status, items: items.filter((item) => item.status === status) })).filter(
    (group) => group.items.length > 0,
  );
}
