import { ArrowRight } from "lucide-react";
import { CompaniesCard, FreshnessFooter, JobListCard, MixCard, OverviewCards, SalaryCard, SkillHeatCard, TrendCard } from "@/components/insights/sections";
import { FilterBar } from "@/components/insights/filter-bar";
import { ButtonLink } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Hero, Scribble } from "@/components/ui/hero";
import { getJobFreshness, getMarketInsights } from "@/lib/api";
import { FreshnessBadge } from "@/components/freshness/freshness-badge";
import { parseInsightFilters } from "@/lib/insights";

// Public market insights. Data is fetched on the server with a five minute revalidate (see lib/api.ts).
export default async function Home({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const filters = parseInsightFilters(await searchParams);
  const data = await getMarketInsights(filters);
  const freshness = await getJobFreshness();
  const status = data.overview?.data_status ?? data.hotJobs?.data_status;
  const noJobs = data.overview !== null && data.overview.data_status.real_jobs_count === 0;
  const allFailed = Object.values(data).every((value) => value === null);
  const overview = data.overview;
  return (
    <div className="space-y-8">
      <Hero
        eyebrow="UK and Europe job market"
        title={<>What employers are <Scribble>hiring</Scribble> for right now.</>}
        description="Trends, hot jobs, salary ranges, top employers, remote and contract roles, from real job adverts."
        actions={
          <>
            <ButtonLink href="/jobs">Browse jobs <ArrowRight className="h-4 w-4" aria-hidden="true" /></ButtonLink>
            <ButtonLink href="/dashboard" variant="secondary">Dashboard</ButtonLink>
          </>
        }
      >
        {overview && !noJobs ? (
          <dl className="flex flex-wrap gap-x-10 gap-y-3">
            {[
              { label: "open jobs", value: overview.open_jobs },
              { label: "companies hiring", value: overview.companies_hiring },
              { label: "new in 7 days", value: overview.new_last_7_days },
            ].map((stat) => (
              <div key={stat.label}>
                <dd className="tabular brand-gradient-text text-3xl font-extrabold">{stat.value.toLocaleString("en-GB")}</dd>
                <dt className="text-sm text-muted-foreground">{stat.label}</dt>
              </div>
            ))}
          </dl>
        ) : null}
      </Hero>
      <FreshnessBadge freshness={freshness} />
      <FilterBar region={filters.region} country={filters.country} />
      {allFailed ? (
        <EmptyState title="Market data is unavailable right now." description="Try again in a few minutes." />
      ) : noJobs ? (
        <EmptyState title="There are no real jobs for this filter yet." description="An administrator can load jobs from the ingestion page, or choose a wider region." />
      ) : (
        <>
          {overview ? <OverviewCards overview={overview} /> : null}
          <section className="grid gap-4 lg:grid-cols-2">
            <TrendCard title="Skills in demand" trend={data.skillTrends} />
            <TrendCard title="Role trends" trend={data.roleTrends} />
          </section>
          <section className="grid gap-4 lg:grid-cols-2">
            <SkillHeatCard trend={data.skillTrends} />
            {overview ? <MixCard overview={overview} /> : null}
          </section>
          <JobListCard title="Hot jobs" list={data.hotJobs} empty="No recent jobs for this filter." />
          <section className="grid gap-4 lg:grid-cols-2">
            <SalaryCard salaries={data.salaries} />
            <CompaniesCard companies={data.topCompanies} />
          </section>
          <section className="grid gap-4 lg:grid-cols-2">
            <JobListCard title="Remote jobs" list={data.remoteJobs} empty="No remote jobs for this filter." />
            <JobListCard title="Contract jobs" list={data.contractJobs} empty="No contract jobs for this filter." />
          </section>
        </>
      )}
      <FreshnessFooter status={status} />
    </div>
  );
}
