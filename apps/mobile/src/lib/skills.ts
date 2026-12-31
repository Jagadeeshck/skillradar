import { formatPercent, type SkillDemandItem, StudyPlanItem } from "@skillradar/shared";

/** Highest gap score first, then more jobs, then name, so the order is stable. */
export function sortGap(items: SkillDemandItem[]): SkillDemandItem[] {
  return [...items].sort((a, b) => b.gap_score - a.gap_score || b.count - a.count || a.skill.localeCompare(b.skill));
}

export function demandLabel(item: SkillDemandItem): string {
  return `${item.skill}${item.user_has ? " (you have this)" : ""}: ${item.count} jobs, ${formatPercent(item.pct)}`;
}

export function planItemLabel(item: StudyPlanItem): string {
  const tags: string[] = [];
  if (item.is_suggestion) tags.push("suggestion, no verified link");
  else if (item.is_free === true) tags.push("free");
  else if (item.is_free === false) tags.push("paid");
  if (item.est_hours) tags.push(`about ${item.est_hours} h`);
  return `${item.title} (${item.skill}${tags.length ? `, ${tags.join(", ")}` : ""})`;
}

export function clampInt(value: string, min: number, max: number, fallback: number): number {
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed)) return fallback;
  return Math.min(max, Math.max(min, parsed));
}
