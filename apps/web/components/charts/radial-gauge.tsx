import { fractionToPercent } from "@skillradar/shared";

/** Circular gauge for a 0 to 1 score (fit, match). The number shown is always a whole percentage from 0 to 100. */
export function RadialGauge({ fraction, label, size = 88 }: { fraction: number | null | undefined; label: string; size?: number }) {
  const percent = fractionToPercent(fraction);
  const radius = 40;
  const circumference = 2 * Math.PI * radius;
  return (
    <div className="relative inline-block" style={{ width: size, height: size }}>
      <svg role="img" aria-label={`${label}: ${percent}%`} viewBox="0 0 100 100" width={size} height={size}>
        <defs>
          <linearGradient id="gauge-grad" x1="0" y1="1" x2="1" y2="0">
            <stop offset="0" stopColor="var(--chart-1)" />
            <stop offset="1" stopColor="var(--chart-2)" />
          </linearGradient>
        </defs>
        <circle cx="50" cy="50" r={radius} fill="none" stroke="var(--muted)" strokeWidth="9" />
        <circle cx="50" cy="50" r={radius} fill="none" stroke="url(#gauge-grad)" strokeWidth="9" strokeLinecap="round" strokeDasharray={`${(percent / 100) * circumference} ${circumference}`} transform="rotate(-90 50 50)" />
      </svg>
      <div aria-hidden="true" className="tabular absolute inset-0 grid place-items-center text-lg font-bold">{percent}%</div>
      <table className="sr-only-table">
        <caption>{label}</caption>
        <tbody>
          <tr>
            <th scope="row">Fit percent</th>
            <td>{percent}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
