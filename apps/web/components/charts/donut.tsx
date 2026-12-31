import { clampPercent } from "@skillradar/shared";

export type DonutSegment = { label: string; value: number };

/** Donut of parts of a whole. Segment shares are clamped percentages of the total; a zero total draws an empty ring. */
export function Donut({ segments, label, centre, size = 140 }: { segments: DonutSegment[]; label: string; centre?: { value: string; caption: string }; size?: number }) {
  const clean = segments.map((segment) => ({ ...segment, value: Number.isFinite(segment.value) && segment.value > 0 ? segment.value : 0 }));
  const total = clean.reduce((sum, segment) => sum + segment.value, 0);
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const lengths = clean.map((segment) => (total > 0 ? (segment.value / total) * circumference : 0));
  const arcs = clean.map((segment, index) => ({
    ...segment,
    percent: total > 0 ? clampPercent((segment.value / total) * 100) : 0,
    length: lengths[index],
    offset: lengths.slice(0, index).reduce((sum, length) => sum + length, 0),
    colour: `var(--chart-${index + 1})`,
  }));
  return (
    <div className="flex flex-wrap items-center gap-6">
      <div className="relative" style={{ width: size, height: size }}>
        <svg role="img" aria-label={`${label}: ${arcs.map((arc) => `${arc.label} ${arc.percent}%`).join(", ") || "no data"}`} viewBox="0 0 100 100" width={size} height={size}>
          <circle cx="50" cy="50" r={radius} fill="none" stroke="var(--muted)" strokeWidth="12" />
          <g transform="rotate(-90 50 50)">
            {arcs.map((arc) =>
              arc.length > 0 ? (
                <circle key={arc.label} cx="50" cy="50" r={radius} fill="none" stroke={arc.colour} strokeWidth="12" strokeDasharray={`${Math.max(arc.length - 1, 0.5)} ${circumference}`} strokeDashoffset={-arc.offset} />
              ) : null,
            )}
          </g>
        </svg>
        {centre ? (
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 grid place-items-center text-center">
            <div>
              <div className="tabular text-xl font-bold leading-none">{centre.value}</div>
              <div className="mt-1 text-xs text-muted-foreground">{centre.caption}</div>
            </div>
          </div>
        ) : null}
      </div>
      <ul className="space-y-2 text-sm" aria-hidden="true">
        {arcs.map((arc) => (
          <li key={arc.label} className="flex items-center gap-2">
            <span className="h-3 w-3 rounded-sm" style={{ background: arc.colour }} />
            <span className="font-medium">{arc.label}</span>
            <span className="tabular text-muted-foreground">{arc.value.toLocaleString("en-GB")} ({arc.percent}%)</span>
          </li>
        ))}
      </ul>
      <table className="sr-only-table">
        <caption>{label}</caption>
        <thead>
          <tr>
            <th scope="col">Segment</th>
            <th scope="col">Count</th>
            <th scope="col">Share percent</th>
          </tr>
        </thead>
        <tbody>
          {arcs.map((arc) => (
            <tr key={arc.label}>
              <th scope="row">{arc.label}</th>
              <td>{arc.value}</td>
              <td>{arc.percent}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
