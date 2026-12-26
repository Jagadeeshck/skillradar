import { JobsTable } from "@/components/jobs/jobs-table";
import { getJobs } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function JobsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const resolvedSearchParams = await searchParams;
  const jobs = await getJobs(resolvedSearchParams);
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Jobs</h1>
        <p className="mt-2 text-muted-foreground">Filter classified roles by skills, location, role family, and SkillRadar score.</p>
      </div>
      <JobsTable jobs={jobs} searchParams={resolvedSearchParams} />
    </div>
  );
}
