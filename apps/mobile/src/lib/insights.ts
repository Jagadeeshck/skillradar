import type { InsightJob, SalaryItem } from "@skillradar/shared";

export const REGION_OPTIONS = [
  { value: "all", label: "UK and Europe" },
  { value: "uk", label: "UK" },
  { value: "eu", label: "Europe" },
] as const;

export type RegionValue = (typeof REGION_OPTIONS)[number]["value"];

export function formatSalary(amount: number | null | undefined, currency: string | null | undefined): string {
  if (amount === null || amount === undefined) return "n/a";
  const rounded = Math.round(amount);
  const grouped = rounded.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const symbols: Record<string, string> = { GBP: "£", EUR: "€", USD: "$" };
  const symbol = currency ? symbols[currency] : undefined;
  if (symbol) return `${symbol}${grouped}`;
  return currency ? `${grouped} ${currency}` : grouped;
}

export function jobSalaryText(job: Pick<InsightJob, "salary_min_annual" | "salary_max_annual" | "currency">): string | null {
  const min = job.salary_min_annual ?? null;
  const max = job.salary_max_annual ?? null;
  if (min === null && max === null) return null;
  if (min !== null && max !== null && min !== max) return `${formatSalary(min, job.currency)} to ${formatSalary(max, job.currency)} a year`;
  return `${formatSalary(min ?? max, job.currency)} a year`;
}

/** Text for a salary group: the median band, or the insufficient data state with the sample count. */
export function salaryItemText(item: SalaryItem, minSample: number): string {
  if (item.status !== "ok") return `Not enough data (${item.sample_size} of ${minSample})`;
  return `${formatSalary(item.median, item.currency)} median (${formatSalary(item.p25, item.currency)} to ${formatSalary(item.p75, item.currency)})`;
}

export function percentText(share: number): string {
  return `${(share * 100).toFixed(share >= 0.1 ? 0 : 1)}%`;
}

export function regionLabel(value: string): string {
  return REGION_OPTIONS.find((option) => option.value === value)?.label ?? "UK and Europe";
}

export function isMockOrigin(origin: string | null | undefined): boolean {
  return origin === "mock";
}
