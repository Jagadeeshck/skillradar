import { clampPercent } from "@skillradar/shared";
import { cn } from "@/lib/utils";

export type RankBarItem = {
  label: string;
  value: number;
  /** Text shown at the right of the row, for example "12.5% (+1.2 pp)". */
  detail: string;
  /** Optional leading element such as a LogoBadge. */
  icon?: React.ReactNode;
};

/** Horizontal ranked bars. Bar length is the value relative to scaleMax (or the largest value), always 0 to 100 percent of the track. */
export function RankBars({ items, label, valueLabel = "Value", className, scaleMax }: { items: RankBarItem[]; label: string; valueLabel?: string; className?: string; scaleMax?: number }) {
  // scaleMax fixes the full-track value (100 for percent shares) so bar length matches the printed number; otherwise the largest value fills the track.
  const max = scaleMax ?? Math.max(...items.map((item) => (Number.isFinite(item.value) ? item.value : 0)), 0);
  const rows = items.map((item) => ({ ...item, width: max > 0 ? clampPercent((Math.max(item.value, 0) / max) * 100) : 0 }));
  return (
    <div className={className}>
      <div role="img" aria-label={`${label}: ${rows.map((row) => `${row.label} ${row.detail}`).join(", ") || "no data"}`} className="space-y-3">
        {rows.map((row, index) => (
          <div key={row.label}>
            <div className="flex items-center justify-between gap-3 text-sm">
              <span className="flex min-w-0 items-center gap-2">
                {row.icon}
                <span className="truncate font-medium">{row.label}</span>
              </span>
              <span className="tabular shrink-0 text-muted-foreground">{row.detail}</span>
            </div>
            <svg viewBox="0 0 100 8" preserveAspectRatio="none" className="mt-1.5 h-2 w-full" focusable="false">
              <rect x="0" y="0" width="100" height="8" rx="4" fill="var(--muted)" />
              {row.width > 0 ? (
                <rect x="0" y="0" width={Math.max(row.width, 3)} height="8" rx="4" fill={`var(--chart-${(index % 2) + 1})`} className={cn(index === 0 && "drop-shadow-[0_0_4px_var(--chart-1)]")} />
              ) : null}
            </svg>
          </div>
        ))}
      </div>
      <table className="sr-only-table">
        <caption>{label}</caption>
        <thead>
          <tr>
            <th scope="col">Name</th>
            <th scope="col">{valueLabel}</th>
            <th scope="col">Bar length percent</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row">{row.label}</th>
              <td>{row.detail}</td>
              <td>{row.width}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
