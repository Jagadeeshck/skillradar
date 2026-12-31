import { clampPercent, fractionToPercent, type InsightJob, type SalaryItem } from "@skillradar/shared";

export const REGION_OPTIONS = [
  { value: "all", label: "UK and Europe" },
  { value: "uk", label: "United Kingdom" },
  { value: "eu", label: "Europe (EU/EEA/CH)" },
] as const;

export const COUNTRY_OPTIONS = [
  { value: "", label: "Any country" },
  { value: "GB", label: "United Kingdom" },
  { value: "DE", label: "Germany" },
  { value: "NL", label: "Netherlands" },
  { value: "IE", label: "Ireland" },
  { value: "FR", label: "France" },
  { value: "ES", label: "Spain" },
  { value: "PL", label: "Poland" },
  { value: "CH", label: "Switzerland" },
  { value: "SE", label: "Sweden" },
] as const;

const REGION_VALUES = new Set<string>(REGION_OPTIONS.map((option) => option.value));
const COUNTRY_VALUES = new Set<string>(COUNTRY_OPTIONS.map((option) => option.value).filter(Boolean));

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

/** Reads region and country from searchParams, dropping anything the API would reject. */
export function parseInsightFilters(searchParams: Record<string, string | string[] | undefined>): { region: string; country: string } {
  const region = first(searchParams.region)?.toLowerCase() ?? "all";
  const country = first(searchParams.country)?.toUpperCase() ?? "";
  return { region: REGION_VALUES.has(region) ? region : "all", country: COUNTRY_VALUES.has(country) ? country : "" };
}

export function formatMoney(amount: number | null | undefined, currency: string | null | undefined): string {
  if (amount === null || amount === undefined) return "n/a";
  try {
    return new Intl.NumberFormat("en-GB", { style: "currency", currency: currency || "GBP", maximumFractionDigits: 0 }).format(amount);
  } catch {
    return `${Math.round(amount).toLocaleString("en-GB")} ${currency ?? ""}`.trim();
  }
}

export function salaryRangeText(job: Pick<InsightJob, "salary_min_annual" | "salary_max_annual" | "currency">): string | null {
  const { salary_min_annual: min, salary_max_annual: max, currency } = job;
  if (min == null && max == null) return null;
  if (min != null && max != null && min !== max) return `${formatMoney(min, currency)} to ${formatMoney(max, currency)} a year`;
  return `${formatMoney(min ?? max, currency)} a year`;
}

/** Text for a salary group: either the p25 to p75 band or the insufficient data state. */
export function salaryItemText(item: SalaryItem, minSample: number): string {
  if (item.status !== "ok") return `Not enough data (${item.sample_size} of ${minSample})`;
  return `${formatMoney(item.median, item.currency)} median (${formatMoney(item.p25, item.currency)} to ${formatMoney(item.p75, item.currency)})`;
}

/** A 0 to 1 share as a percentage: whole numbers from 10%, one decimal below, always within 0 to 100. */
export function percent(share: number): string {
  if (share >= 0.1) return `${fractionToPercent(share)}%`;
  return `${(clampPercent(Math.max(share, 0) * 1000) / 10).toFixed(1)}%`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "unknown";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "unknown" : date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function titleCase(value: string | null | undefined): string {
  return (value ?? "").replace(/_/g, " ").replace(/^\w/, (char) => char.toUpperCase());
}
