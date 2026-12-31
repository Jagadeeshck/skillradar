import { clampPercent } from "@skillradar/shared";

// Single bar row kept for pages that render rows in their own loops (skills, company profile). New code should use charts/RankBars.
export function BarRow({ label, value, max, detail }: { label: string; value: number; max: number; detail: string }) {
  const width = max > 0 && Number.isFinite(value) ? Math.max(2, clampPercent((value / max) * 100)) : 0;
  return (
    <div>
      <div className="flex justify-between gap-3 text-sm">
        <span className="truncate font-medium">{label}</span>
        <span className="tabular shrink-0 text-muted-foreground">{detail}</span>
      </div>
      <svg viewBox="0 0 100 8" preserveAspectRatio="none" className="mt-1.5 h-2 w-full" aria-hidden="true" focusable="false">
        <rect x="0" y="0" width="100" height="8" rx="4" fill="var(--muted)" />
        {width > 0 ? <rect x="0" y="0" width={width} height="8" rx="4" fill="var(--chart-1)" /> : null}
      </svg>
    </div>
  );
}
