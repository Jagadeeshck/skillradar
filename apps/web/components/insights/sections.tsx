import Link from "next/link";
import type { DataStatus, InsightJob, InsightJobList, InsightsOverview, SalaryResponse, TopCompaniesResponse, TrendResponse } from "@skillradar/shared";
import { Card, CardTitle } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { BarRow } from "@/components/insights/bars";
import { formatDate, percent, salaryItemText, salaryRangeText, titleCase } from "@/lib/insights";
import { attributionRel } from "@/lib/attribution";
function Unavailable() {
  return <p className="mt-4 text-sm text-muted-foreground">This section is unavailable right now. Try again in a few minutes.</p>;
}

export function OverviewCards({ overview }: { overview: InsightsOverview }) {
  return (
    <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
      <MetricCard title="Open jobs" value={overview.open_jobs.toLocaleString("en-GB")} detail={`${overview.new_last_7_days.toLocaleString("en-GB")} new in the last 7 days`} />
      <MetricCard title="Companies hiring" value={overview.companies_hiring.toLocaleString("en-GB")} detail="Employers with at least one open role" />
      <MetricCard title="Remote and contract" value={`${overview.remote_jobs.toLocaleString("en-GB")} / ${overview.contract_jobs.toLocaleString("en-GB")}`} detail="Remote jobs / contract jobs" />
      <MetricCard title="Salary disclosed" value={percent(overview.salary_disclosed_share)} detail={`${overview.salary_disclosed_jobs.toLocaleString("en-GB")} jobs state a salary`} />
    </section>
  );
}

export function TrendCard({ title, trend }: { title: string; trend: TrendResponse | null }) {
  const items = trend?.items ?? [];
  const max = Math.max(...items.map((item) => item.current_share), 0);
  return (
    <Card>
      <CardTitle>{title}</CardTitle>
      {!trend ? <Unavailable /> : (
        <>
          <p className="mt-1 text-xs text-muted-foreground">{trend.label}. Share of jobs posted in the last {trend.window_days} days.</p>
          <div className="mt-4 space-y-3">
            {items.map((item) => (
              <BarRow
                key={item.name}
                label={item.name}
                value={item.current_share}
                max={max}
                detail={trend.trend_available && item.change_pp != null ? `${percent(item.current_share)} (${item.change_pp >= 0 ? "+" : ""}${item.change_pp.toFixed(1)} pp)` : percent(item.current_share)}
              />
            ))}
            {items.length === 0 ? <p className="text-sm text-muted-foreground">No data for this filter yet.</p> : null}
          </div>
        </>
      )}
    </Card>
  );
}

function JobRow({ job }: { job: InsightJob }) {
  const salary = salaryRangeText(job);
  const place = [job.city, job.country_code].filter(Boolean).join(", ");
  return (
    <li className="rounded-lg border p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <Link href={`/jobs/${job.id}`} className="font-medium text-primary hover:underline">{job.title}</Link>
        {job.hot_score != null ? <span className="text-xs text-muted-foreground">Hot score {Math.round(job.hot_score * 100)}</span> : null}
      </div>
      <p className="text-sm text-muted-foreground">
        {[job.company, place || null, job.work_mode && job.work_mode !== "unknown" ? titleCase(job.work_mode) : null, job.employment_type && job.employment_type !== "unknown" ? titleCase(job.employment_type) : null].filter(Boolean).join(" · ")}
      </p>
      {salary ? <p className="mt-1 text-sm font-medium">{salary}</p> : null}
      {job.posted_date ? <p className="text-xs text-muted-foreground">Posted {formatDate(job.posted_date)}</p> : null}
      {job.attribution ? (
        <a href={job.attribution.url} target="_blank" rel={attributionRel(job.attribution.url)} className="text-xs text-muted-foreground hover:underline">{job.attribution.text}</a>
      ) : null}
    </li>
  );
}

export function JobListCard({ title, list, empty }: { title: string; list: InsightJobList | null; empty: string }) {
  return (
    <Card>
      <CardTitle>{title}</CardTitle>
      {!list ? <Unavailable /> : list.items.length === 0 ? <p className="mt-4 text-sm text-muted-foreground">{empty}</p> : (
        <ul className="mt-4 space-y-3">{list.items.map((job) => <JobRow key={job.id} job={job} />)}</ul>
      )}
    </Card>
  );
}

export function SalaryCard({ salaries }: { salaries: SalaryResponse | null }) {
  return (
    <Card>
      <CardTitle>Salary ranges by role</CardTitle>
      {!salaries ? <Unavailable /> : (
        <>
          <p className="mt-1 text-xs text-muted-foreground">
            Permanent roles, annual, from adverts that state a salary. Amounts are never converted between currencies. A group needs {salaries.min_sample} adverts before numbers are shown.
          </p>
          <ul className="mt-4 space-y-2">
            {salaries.items.map((item) => (
              <li key={`${item.group}-${item.currency}`} className="flex flex-wrap justify-between gap-2 rounded-lg bg-muted px-3 py-2 text-sm">
                <span className="font-medium">{item.group} <span className="text-xs text-muted-foreground">({item.currency}, n={item.sample_size})</span></span>
                <span className={item.status === "ok" ? "" : "text-muted-foreground"}>{salaryItemText(item, salaries.min_sample)}</span>
              </li>
            ))}
            {salaries.items.length === 0 ? <li className="text-sm text-muted-foreground">No salary data for this filter yet.</li> : null}
          </ul>
        </>
      )}
    </Card>
  );
}

export function CompaniesCard({ companies }: { companies: TopCompaniesResponse | null }) {
  const items = companies?.items ?? [];
  const max = Math.max(...items.map((item) => item.open_jobs), 0);
  return (
    <Card>
      <CardTitle>Top hiring companies</CardTitle>
      {!companies ? <Unavailable /> : (
        <div className="mt-4 space-y-3">
          {items.map((item) => (
            <BarRow key={item.company} label={item.company} value={item.open_jobs} max={max} detail={`${item.open_jobs} open`} />
          ))}
          {items.length === 0 ? <p className="text-sm text-muted-foreground">No companies for this filter yet.</p> : null}
        </div>
      )}
    </Card>
  );
}

export function FreshnessFooter({ status }: { status: DataStatus | undefined }) {
  return (
    <footer className="space-y-1 border-t pt-4 text-xs text-muted-foreground">
      <p>
        Based on {status ? status.real_jobs_count.toLocaleString("en-GB") : "0"} jobs from public company career pages and licensed feeds. Last updated: {formatDate(status?.last_ingested_at)}.
        Sample data and demo imports are not counted.
      </p>
      {(status?.attribution ?? []).map((item) => (
        <p key={item.url}>
          <a href={item.url} target="_blank" rel={attributionRel(item.url)} className="font-medium hover:underline">{item.text}</a>
        </p>
      ))}
    </footer>
  );
}
