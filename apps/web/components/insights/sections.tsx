import Link from "next/link";
import { Briefcase, Building2, FileText, Globe, Wallet } from "lucide-react";
import { boundedPercent, formatPercent, formatPointChange, fractionToPercent, type DataStatus, type InsightJob, type InsightJobList, type InsightsOverview, type SalaryResponse, type TopCompaniesResponse, type TrendResponse } from "@skillradar/shared";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Pill } from "@/components/ui/pill";
import { TrendChip } from "@/components/ui/trend-chip";
import { MetricCard } from "@/components/dashboard/metric-card";
import { LogoBadge } from "@/components/companies/logo-badge";
import { Donut } from "@/components/charts/donut";
import { RankBars } from "@/components/charts/rank-bars";
import { SalaryRangePlot } from "@/components/charts/salary-range";
import { SkillHeat } from "@/components/charts/skill-heat";
import { Sparkline } from "@/components/charts/sparkline";
import { formatDate, salaryRangeText, titleCase } from "@/lib/insights";
import { attributionRel } from "@/lib/attribution";

function Unavailable() {
  return <EmptyState className="mt-4" title="This section is unavailable" description="Try again in a few minutes." />;
}

const n = (value: number) => value.toLocaleString("en-GB");

export function OverviewCards({ overview }: { overview: InsightsOverview }) {
  return (
    <section aria-label="Market overview" className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
      <MetricCard
        title="Open jobs"
        value={n(overview.open_jobs)}
        detail={`${n(overview.new_last_7_days)} new in the last 7 days`}
        icon={<Briefcase className="h-4 w-4" />}
      />
      <MetricCard title="Companies hiring" value={n(overview.companies_hiring)} detail="Employers with at least one open role" icon={<Building2 className="h-4 w-4" />} />
      <MetricCard title="Remote jobs" value={n(overview.remote_jobs)} detail={`${formatPercent(overview.remote_share)} of open jobs`} icon={<Globe className="h-4 w-4" />} />
      <MetricCard title="Contract jobs" value={n(overview.contract_jobs)} detail={`${formatPercent(overview.contract_share)} of open jobs`} icon={<FileText className="h-4 w-4" />} />
      <MetricCard title="Salary disclosed" value={formatPercent(overview.salary_disclosed_share)} detail={`${n(overview.salary_disclosed_jobs)} jobs state a salary`} icon={<Wallet className="h-4 w-4" />} />
    </section>
  );
}

/** Remote and contract split of open jobs. Two separate donuts because a job can be both remote and contract. */
export function MixCard({ overview }: { overview: InsightsOverview }) {
  const open = overview.open_jobs;
  const remote = Math.min(overview.remote_jobs, open);
  const contract = Math.min(overview.contract_jobs, open);
  return (
    <Card>
      <CardTitle>Remote and contract mix</CardTitle>
      <p className="mt-1 text-xs text-muted-foreground">Share of {n(open)} open jobs. A job can be both remote and contract.</p>
      <div className="mt-4 grid gap-6 sm:grid-cols-2">
        <Donut label="Remote jobs" segments={[{ label: "Remote", value: remote }, { label: "Not remote", value: open - remote }]} centre={{ value: formatPercent(overview.remote_share), caption: "remote" }} />
        <Donut label="Contract jobs" segments={[{ label: "Contract", value: contract }, { label: "Other", value: open - contract }]} centre={{ value: formatPercent(overview.contract_share), caption: "contract" }} />
      </div>
    </Card>
  );
}

function trendDetail(trend: TrendResponse, item: TrendResponse["items"][number]): string {
  return trend.trend_available && item.change_pp != null ? `${formatPercent(item.current_share)} (${formatPointChange(item.change_pp)})` : formatPercent(item.current_share);
}

export function TrendCard({ title, trend }: { title: string; trend: TrendResponse | null }) {
  const items = trend?.items ?? [];
  return (
    <Card>
      <CardTitle>{title}</CardTitle>
      {!trend ? <Unavailable /> : (
        <>
          <p className="mt-1 text-xs text-muted-foreground">{trend.label}. Share of jobs posted in the last {trend.window_days} days.</p>
          {items.length === 0 ? (
            <EmptyState className="mt-4" title="No data for this filter yet" description="Try a wider region." />
          ) : (
            <RankBars
              className="mt-4"
              label={title}
              valueLabel="Share of jobs"
              scaleMax={100}
              items={items.map((item) => ({
                label: item.name,
                value: boundedPercent(item.current_share),
                detail: trendDetail(trend, item),
                icon: trend.trend_available ? <Sparkline label={`${item.name} share, previous to current period`} values={[item.previous_share, item.current_share]} width={44} height={20} /> : undefined,
              }))}
            />
          )}
          {trend.trend_available && items.some((item) => item.change_pp != null) ? (
            <div className="mt-4 flex flex-wrap gap-2" aria-label="Biggest movers">
              {[...items]
                .filter((item) => item.change_pp != null)
                .sort((a, b) => Math.abs(b.change_pp ?? 0) - Math.abs(a.change_pp ?? 0))
                .slice(0, 3)
                .map((item) => (
                  <span key={item.name} className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                    {item.name} <TrendChip changePp={item.change_pp} label={item.name} />
                  </span>
                ))}
            </div>
          ) : null}
        </>
      )}
    </Card>
  );
}

export function SkillHeatCard({ trend }: { trend: TrendResponse | null }) {
  const items = trend?.items ?? [];
  return (
    <Card>
      <CardTitle>Skill heat</CardTitle>
      <p className="mt-1 text-xs text-muted-foreground">Bigger and brighter means a larger share of recent jobs ask for it.</p>
      {!trend ? <Unavailable /> : items.length === 0 ? (
        <EmptyState className="mt-4" title="No skills for this filter yet" />
      ) : (
        <div className="mt-4">
          <SkillHeat label="Skills in demand" items={items.map((item) => ({ name: item.name, share: item.current_share }))} />
        </div>
      )}
    </Card>
  );
}

function JobRow({ job }: { job: InsightJob }) {
  const salary = salaryRangeText(job);
  const place = [job.city, job.country_code].filter(Boolean).join(", ");
  return (
    <li className="rounded-xl border bg-card p-3 transition duration-200 hover:-translate-y-0.5 hover:shadow-glow focus-within:shadow-glow">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <Link href={`/jobs/${job.id}`} className="font-semibold text-primary hover:underline">{job.title}</Link>
        {job.hot_score != null ? <Pill tone="warning">Hot score {fractionToPercent(job.hot_score)}</Pill> : null}
      </div>
      <p className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">
        {job.company ? <LogoBadge name={job.company} size={20} /> : null}
        <span>{[job.company, place || null].filter(Boolean).join(" · ")}</span>
      </p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {job.work_mode && job.work_mode !== "unknown" ? <Pill tone="accent">{titleCase(job.work_mode)}</Pill> : null}
        {job.employment_type && job.employment_type !== "unknown" ? <Pill>{titleCase(job.employment_type)}</Pill> : null}
        {salary ? <Pill tone="success">{salary}</Pill> : null}
      </div>
      {job.posted_date ? <p className="mt-2 text-xs text-muted-foreground">Posted {formatDate(job.posted_date)}</p> : null}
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
      {!list ? <Unavailable /> : list.items.length === 0 ? <EmptyState className="mt-4" title={empty} /> : (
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
            The bar is the 25th to 75th percentile, the tick is the median.
          </p>
          {salaries.items.length === 0 ? (
            <EmptyState className="mt-4" title="No salary data for this filter yet" />
          ) : (
            <div className="mt-4">
              <SalaryRangePlot items={salaries.items} minSample={salaries.min_sample} />
            </div>
          )}
        </>
      )}
    </Card>
  );
}

export function CompaniesCard({ companies }: { companies: TopCompaniesResponse | null }) {
  const items = companies?.items ?? [];
  return (
    <Card>
      <CardTitle>Top hiring companies</CardTitle>
      {!companies ? <Unavailable /> : items.length === 0 ? (
        <EmptyState className="mt-4" title="No companies for this filter yet" />
      ) : (
        <RankBars
          className="mt-4"
          label="Top hiring companies"
          valueLabel="Open jobs"
          items={items.map((item) => ({ label: item.company, value: item.open_jobs, detail: `${item.open_jobs} open`, icon: <LogoBadge name={item.company} size={24} hiring /> }))}
        />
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
