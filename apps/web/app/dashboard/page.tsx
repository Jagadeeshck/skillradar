import { Briefcase, Building2, Cpu, Globe } from "lucide-react";
import { MetricCard } from "@/components/dashboard/metric-card";
import { LogoBadge } from "@/components/companies/logo-badge";
import { RankBars } from "@/components/charts/rank-bars";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ButtonLink } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { getDashboardStats } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function DashboardPage() {
  const stats = await getDashboardStats();
  return (
    <div className="space-y-8">
      <PageHeader
        eyebrow="Career intelligence workspace"
        title="Find roles that match your real skills."
        description="SkillRadar now stores, classifies, indexes, and visualizes local job data end-to-end."
        actions={<ButtonLink href="/ingestion">Run ingestion demo</ButtonLink>}
      />
      <section aria-label="Totals" className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard title="Total jobs" value={String(stats.total_jobs)} detail="Stored in PostgreSQL and indexed when Elasticsearch is available" icon={<Briefcase className="h-4 w-4" />} />
        <MetricCard title="Core tech roles" value={String(stats.core_tech_roles)} detail="Classified into focused engineering role families" icon={<Cpu className="h-4 w-4" />} />
        <MetricCard title="Remote jobs" value={String(stats.remote_jobs)} detail="Remote-friendly roles in the current data set" icon={<Globe className="h-4 w-4" />} />
        <MetricCard title="Top hiring companies" value={String(stats.top_hiring_companies.length)} detail="Companies ranked by active jobs" icon={<Building2 className="h-4 w-4" />} />
      </section>
      <section className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Top hiring companies</CardTitle>
          {stats.top_hiring_companies.length === 0 ? (
            <EmptyState className="mt-4" title="No companies yet" description="Run the ingestion demo to load jobs." />
          ) : (
            <RankBars
              className="mt-5"
              label="Top hiring companies"
              valueLabel="Jobs"
              items={stats.top_hiring_companies.map((company) => ({
                label: String(company.company),
                value: Number(company.job_count),
                detail: String(company.job_count),
                icon: <LogoBadge name={String(company.company)} size={24} hiring />,
              }))}
            />
          )}
        </Card>
        <Card>
          <CardTitle>Jobs by role family</CardTitle>
          {stats.jobs_by_role_family.length === 0 ? (
            <EmptyState className="mt-4" title="No role families yet" description="Run the ingestion demo to load jobs." />
          ) : (
            <RankBars
              className="mt-5"
              label="Jobs by role family"
              valueLabel="Jobs"
              items={stats.jobs_by_role_family.map((item) => ({ label: String(item.role_family), value: Number(item.job_count), detail: String(item.job_count) }))}
            />
          )}
        </Card>
      </section>
    </div>
  );
}
