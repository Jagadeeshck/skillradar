/** Fit and match percentages are always shown on a 0 to 100 scale, whole numbers, never above 100. */
export function clampPercent(value: number | null | undefined): number {
  if (typeof value !== "number" || !Number.isFinite(value)) return 0;
  return Math.round(Math.min(100, Math.max(0, value)));
}

/** For API scores on a 0 to 1 scale (job match, job fit, graph scores). */
export function fractionToPercent(value: number | null | undefined): number {
  if (typeof value !== "number" || !Number.isFinite(value)) return 0;
  return clampPercent(value * 100);
}
/** Clamps a value already on a 0 to 100 scale (API shares, pct) without rounding. Non-numbers become 0. */
export function boundedPercent(value: number | null | undefined): number {
  if (typeof value !== "number" || !Number.isFinite(value)) return 0;
  return Math.min(100, Math.max(0, value));
}
/** Text for a value on a 0 to 100 scale: clamped, one decimal by default ("17.8%"). */
export function formatPercent(value: number | null | undefined, digits = 1): string {
  return `${boundedPercent(value).toFixed(digits)}%`;
}
/** Text for a 0 to 1 share, such as remote_share: clamped, whole percent by default ("26%"). */
export function formatFractionPercent(fraction: number | null | undefined, digits = 0): string {
  return formatPercent(boundedPercent(typeof fraction === "number" && Number.isFinite(fraction) ? fraction * 100 : 0), digits);
}
/** Signed change in percentage points ("+16.0 pp"). Values are limited to -100..100; non-numbers become 0. */
export function formatPointChange(pp: number | null | undefined, digits = 1): string {
  const value = typeof pp === "number" && Number.isFinite(pp) ? Math.min(100, Math.max(-100, pp)) : 0;
  const rounded = Number(value.toFixed(digits));
  const text = (rounded === 0 ? 0 : rounded).toFixed(digits);
  return `${rounded > 0 ? "+" : ""}${text} pp`;
}
