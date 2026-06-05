import Link from "next/link";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Card, CardTitle } from "@/components/ui/card";
import { getDashboardStats } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function DashboardPage() {
  const stats = await getDashboardStats();
  const maxRoleCount = Math.max(...stats.jobs_by_role_family.map((item) => item.job_count), 1);

  return (
    <div className="space-y-8">
      <div>
        <p className="text-sm font-medium text-primary">Career intelligence workspace</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">Find roles that match your real skills.</h1>
        <p className="mt-3 max-w-3xl text-muted-foreground">SkillRadar now stores, classifies, indexes, and visualizes local job data end-to-end.</p>
        <Link href="/ingestion" className="mt-4 inline-flex rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white">Run ingestion demo</Link>
      </div>
      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard title="Total jobs" value={String(stats.total_jobs)} detail="Stored in PostgreSQL and indexed when Elasticsearch is available" />
        <MetricCard title="Core tech roles" value={String(stats.core_tech_roles)} detail="Classified into focused engineering role families" />
        <MetricCard title="Remote jobs" value={String(stats.remote_jobs)} detail="Remote-friendly roles in the current data set" />
        <MetricCard title="Top hiring companies" value={String(stats.top_hiring_companies.length)} detail="Companies ranked by active jobs" />
      </section>
      <section className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Top hiring companies</CardTitle>
          <div className="mt-5 space-y-3">
            {stats.top_hiring_companies.map((company) => (
              <div key={company.company} className="flex items-center justify-between rounded-lg bg-muted px-4 py-3">
                <span>{company.company}</span>
                <span className="font-semibold">{company.job_count}</span>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <CardTitle>Jobs by role family</CardTitle>
          <div className="mt-5 space-y-4">
            {stats.jobs_by_role_family.map((item) => (
              <div key={item.role_family}>
                <div className="flex justify-between text-sm">
                  <span>{item.role_family}</span>
                  <span className="font-semibold">{item.job_count}</span>
                </div>
                <div className="mt-2 h-3 rounded-full bg-muted">
                  <div className="h-3 rounded-full bg-primary" style={{ width: `${(item.job_count / maxRoleCount) * 100}%` }} />
                </div>
              </div>
            ))}
          </div>
        </Card>
      </section>
    </div>
  );
}
