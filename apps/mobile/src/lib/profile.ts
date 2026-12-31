import type { ProfileOverview } from "@skillradar/shared";
import { formatFractionPercent, fractionToPercent } from "@skillradar/shared";
export function fitPercent(fit: number): string {
  return `${fractionToPercent(fit)}% fit`;
}
export function completenessText(overview: Pick<ProfileOverview, "completeness" | "checklist">): string {
  const done = overview.checklist.filter((item) => item.done).length;
  return `${overview.completeness}% complete (${done} of ${overview.checklist.length} steps)`;
}
/** One line per application status, in the order the API returns them. */
export function applicationsText(applications: ProfileOverview["applications"]): string {
  if (applications.total === 0) return "No applications tracked yet";
  const parts = Object.entries(applications.by_status).map(([status, count]) => `${count} ${status}`);
  return `${parts.join(", ")}. ${applications.applied_last_30_days} applied in the last 30 days.`;
}
export function salaryText(salary: ProfileOverview["salary"]): string | null {
  if (!salary) return null;
  if (salary.status !== "ok" || salary.market_median == null || !salary.currency) return salary.reason ?? "Not enough salary data yet.";
  const money = (value: number, currency: string) => `${currency} ${Math.round(value).toLocaleString("en-GB")}`;
  const market = `Market median for ${salary.role_family}: ${money(salary.market_median, salary.currency)} (${salary.sample_size} listings${salary.scope === "all_countries" ? ", all countries" : ""})`;
  return salary.your_floor ? `${market}. Your minimum: ${money(salary.your_floor, salary.your_currency ?? salary.currency)}` : market;
}
export function agentText(agent: ProfileOverview["agent"]): string {
  if (!agent.configured) return "Not set up";
  return agent.enabled ? (agent.paused ? "On, paused" : "On") : "Off";
}
export function pathText(path: ProfileOverview["career_paths"][number]): string {
  return `${path.name}${path.is_current ? " (your area)" : ""}: ${path.open_jobs} open, ${formatFractionPercent(path.share)} of live jobs`;
}
