import { fractionToPercent } from "@skillradar/shared";
import { percent } from "@/lib/insights";

export type SkillHeatItem = { name: string; /** Share of jobs, 0 to 1. */ share: number };

/** Tiles sized and tinted by share of jobs. Intensity is relative to the strongest item; the number is always printed. */
export function SkillHeat({ items, label }: { items: SkillHeatItem[]; label: string }) {
  const rows = items.map((item) => ({ ...item, percent: fractionToPercent(item.share), exact: Number.isFinite(item.share) ? Math.max(item.share, 0) : 0 }));
  const max = Math.max(...rows.map((row) => row.exact), 0);
  return (
    <div>
      <div role="img" aria-label={`${label}: ${rows.map((row) => `${row.name} ${percent(row.exact)}`).join(", ") || "no data"}`} className="flex flex-wrap gap-2">
        {rows.map((row) => {
          const intensity = max > 0 ? row.exact / max : 0;
          return (
            <span
              key={row.name}
              className="inline-flex items-baseline gap-1.5 rounded-lg border px-3 py-1.5 text-foreground"
              style={{ backgroundColor: `color-mix(in srgb, var(--chart-1) ${Math.round(8 + intensity * 30)}%, transparent)`, fontSize: `${0.8 + intensity * 0.35}rem` }}
            >
              <span className="font-semibold">{row.name}</span>
              <span className="tabular text-xs text-muted-foreground">{percent(row.exact)}</span>
            </span>
          );
        })}
      </div>
      <table className="sr-only-table">
        <caption>{label}</caption>
        <thead>
          <tr>
            <th scope="col">Skill</th>
            <th scope="col">Share of jobs percent</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.name}>
              <th scope="row">{row.name}</th>
              <td>{row.percent}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
