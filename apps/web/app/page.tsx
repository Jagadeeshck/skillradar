import Link from "next/link";
import { CompaniesCard, FreshnessFooter, JobListCard, OverviewCards, SalaryCard, TrendCard } from "@/components/insights/sections";
import { FilterBar } from "@/components/insights/filter-bar";
import { getMarketInsights } from "@/lib/api";
import { parseInsightFilters } from "@/lib/insights";

// Public market insights. Data is fetched on the server with a five minute revalidate (see lib/api.ts).
export default async function Home({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const filters = parseInsightFilters(await searchParams);
  const data = await getMarketInsights(filters);
  const status = data.overview?.data_status ?? data.hotJobs?.data_status;
  const noJobs = data.overview !== null && data.overview.data_status.real_jobs_count === 0;
  const allFailed = Object.values(data).every((value) => value === null);

  return (
    <div className="space-y-8">
      <div>
        <p className="text-sm font-medium text-primary">UK and Europe job market</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">What employers are hiring for right now.</h1>
        <p className="mt-3 max-w-3xl text-muted-foreground">Trends, hot jobs, salary ranges, top employers, remote and contract roles, from real job adverts.</p>
        <div className="mt-4 flex gap-3">
          <Link href="/jobs" className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground">Browse jobs</Link>
          <Link href="/dashboard" className="rounded-lg border px-4 py-2 text-sm font-semibold">Dashboard</Link>
        </div>
      </div>
      <FilterBar region={filters.region} country={filters.country} />
      {allFailed ? (
        <p className="rounded-lg border bg-white px-4 py-3 text-sm">Market data is unavailable right now. Try again in a few minutes.</p>
      ) : noJobs ? (
        <p className="rounded-lg border bg-white px-4 py-3 text-sm">
          There are no real jobs for this filter yet. An administrator can load jobs from the ingestion page, or choose a wider region.
        </p>
      ) : (
        <>
          {data.overview ? <OverviewCards overview={data.overview} /> : null}
          <section className="grid gap-4 lg:grid-cols-2">
            <TrendCard title="Skills in demand" trend={data.skillTrends} />
            <TrendCard title="Role trends" trend={data.roleTrends} />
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
