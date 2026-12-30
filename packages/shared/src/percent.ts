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
