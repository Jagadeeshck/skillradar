import type { SalaryItem } from "@skillradar/shared";
import { clampPercent } from "@skillradar/shared";
import { formatMoney } from "@/lib/insights";

function position(value: number, max: number): number {
  return max > 0 ? clampPercent((value / max) * 100) : 0;
}

/**
 * One row per group showing the p25 to p75 band and the median tick. The scale is shared within a currency (amounts are
 * never converted between currencies). Groups below the minimum sample show "not enough adverts".
 */
export function SalaryRangePlot({ items, minSample, label = "Salary ranges by role" }: { items: SalaryItem[]; minSample: number; label?: string }) {
  const maxByCurrency = new Map<string, number>();
  for (const item of items) {
    if (item.status === "ok" && item.p75 != null && Number.isFinite(item.p75)) {
      maxByCurrency.set(item.currency, Math.max(maxByCurrency.get(item.currency) ?? 0, item.p75));
    }
  }
  const rows = items.map((item) => {
    const ok = item.status === "ok" && item.p25 != null && item.p75 != null && item.median != null && [item.p25, item.p75, item.median].every(Number.isFinite);
    const max = maxByCurrency.get(item.currency) ?? 0;
    const low = ok ? position(item.p25 as number, max) : 0;
    const high = ok ? position(item.p75 as number, max) : 0;
    const mid = ok ? position(item.median as number, max) : 0;
    return { item, ok, low, high, mid };
  });
  const summary = rows
    .map(({ item, ok }) => (ok ? `${item.group} median ${formatMoney(item.median, item.currency)}, ${formatMoney(item.p25, item.currency)} to ${formatMoney(item.p75, item.currency)}` : `${item.group} not enough adverts`))
    .join("; ");
  return (
    <div>
      <div role="img" aria-label={`${label}: ${summary || "no data"}`} className="space-y-4">
        {rows.map(({ item, ok, low, high, mid }) => (
          <div key={`${item.group}-${item.currency}`}>
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <span className="font-medium">
                {item.group} <span className="text-xs text-muted-foreground">({item.currency}, n={item.sample_size})</span>
              </span>
              <span className="tabular text-muted-foreground">
                {ok ? `${formatMoney(item.median, item.currency)} median` : `Not enough adverts (${item.sample_size} of ${minSample})`}
              </span>
            </div>
            <svg viewBox="0 0 100 10" preserveAspectRatio="none" className="mt-1.5 h-3 w-full" focusable="false">
              <defs>
                <pattern id={`hatch-${item.group.replace(/\W/g, "")}-${item.currency}`} width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                  <line x1="0" y1="0" x2="0" y2="3" stroke="var(--muted-foreground)" strokeWidth="0.8" strokeOpacity="0.5" />
                </pattern>
              </defs>
              <rect x="0" y="2" width="100" height="6" rx="3" fill="var(--muted)" />
              {ok ? (
                <>
                  <rect x={low} y="2" width={Math.max(high - low, 1.5)} height="6" rx="3" fill="var(--chart-1)" />
                  <rect x={Math.max(mid - 0.5, 0)} y="0" width="1.2" height="10" fill="var(--chart-2)" />
                </>
              ) : (
                <rect x="0" y="2" width="100" height="6" rx="3" fill={`url(#hatch-${item.group.replace(/\W/g, "")}-${item.currency})`} />
              )}
            </svg>
            {ok ? (
              <div className="tabular mt-0.5 flex justify-between text-xs text-muted-foreground">
                <span>{formatMoney(item.p25, item.currency)}</span>
                <span>{formatMoney(item.p75, item.currency)}</span>
              </div>
            ) : null}
          </div>
        ))}
      </div>
      <table className="sr-only-table">
        <caption>{label}</caption>
        <thead>
          <tr>
            <th scope="col">Group</th>
            <th scope="col">Currency</th>
            <th scope="col">Adverts</th>
            <th scope="col">25th percentile</th>
            <th scope="col">Median</th>
            <th scope="col">75th percentile</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ item, ok }) => (
            <tr key={`${item.group}-${item.currency}`}>
              <th scope="row">{item.group}</th>
              <td>{item.currency}</td>
              <td>{item.sample_size}</td>
              <td>{ok ? formatMoney(item.p25, item.currency) : "not enough adverts"}</td>
              <td>{ok ? formatMoney(item.median, item.currency) : "not enough adverts"}</td>
              <td>{ok ? formatMoney(item.p75, item.currency) : "not enough adverts"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
