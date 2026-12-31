import { JobsTable } from "@/components/jobs/jobs-table";
import { PageHeader } from "@/components/ui/page-header";
import { getJobSearch, getJobs } from "@/lib/api";
export const dynamic = "force-dynamic";
export default async function JobsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const resolvedSearchParams = await searchParams;
  const rawQuery = resolvedSearchParams.q;
  const q = (Array.isArray(rawQuery) ? rawQuery[0] : rawQuery)?.trim() ?? "";
  // A natural-language query uses hybrid search; without one (or when it is unavailable) the structured filters apply.
  const rawDemo = resolvedSearchParams.include_demo;
  const includeDemo = (Array.isArray(rawDemo) ? rawDemo[0] : rawDemo) === "true";
  const search = q ? await getJobSearch(q, 50, includeDemo) : null;
  const jobs = search ? search.items.map((hit) => hit.job) : await getJobs(resolvedSearchParams);
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Find work" title="Jobs" description="Describe the job you want in your own words, or filter classified roles by skills, location, role family, and SkillRadar score." />
      <JobsTable jobs={jobs} searchParams={resolvedSearchParams} search={search} />
    </div>
  );
}
