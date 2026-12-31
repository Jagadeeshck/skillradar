import { cn } from "@/lib/utils";

/**
 * Tiny line chart. Pass a real series, or two points (previous, current) when that is all the API gives.
 * Non-finite values are dropped. Fewer than two usable points renders a single dot or nothing.
 */
export function Sparkline({ values, label, className, width = 96, height = 28 }: { values: number[]; label: string; className?: string; width?: number; height?: number }) {
  const points = values.filter((value) => Number.isFinite(value));
  const pad = 3;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const span = max - min;
  const x = (index: number) => (points.length === 1 ? width / 2 : pad + (index / (points.length - 1)) * (width - pad * 2));
  const y = (value: number) => (span === 0 ? height / 2 : height - pad - ((value - min) / span) * (height - pad * 2));
  const path = points.map((value, index) => `${index === 0 ? "M" : "L"}${x(index).toFixed(1)} ${y(value).toFixed(1)}`).join(" ");
  const last = points.length - 1;
  const summary = points.length === 0 ? `${label}: no data` : `${label}: ${points.map((value) => String(Math.round(value * 10) / 10)).join(" to ")}`;
  return (
    <div className={cn("inline-block", className)}>
      <svg role="img" aria-label={summary} viewBox={`0 0 ${width} ${height}`} width={width} height={height} className="overflow-visible">
        {points.length >= 2 ? <path d={path} fill="none" stroke="var(--chart-1)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /> : null}
        {points.length >= 1 ? <circle cx={x(last)} cy={y(points[last])} r="3" fill="var(--chart-2)" /> : null}
      </svg>
      <table className="sr-only-table">
        <caption>{label}</caption>
        <tbody>
          {points.map((value, index) => (
            <tr key={index}>
              <th scope="row">Point {index + 1}</th>
              <td>{Math.round(value * 10) / 10}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
