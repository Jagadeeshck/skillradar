import { getCompanies, getCompanyGraph } from "@/lib/api";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { listQuery, parseCompanyParams } from "@/lib/companies";
import { CompaniesExplorer } from "./companies-explorer";
export const dynamic = "force-dynamic";
export default async function CompaniesPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { filters, view, page } = parseCompanyParams(await searchParams);
  const [list, graph] = await Promise.all([getCompanies(listQuery(filters, page)), getCompanyGraph({ ...filters })]);
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Who is hiring" title="Companies" description="Companies hiring right now, built from live job data. Explore them on a map or as a skill network, then open a profile for roles, benefits and employee reviews." />
      {list ? (
        <CompaniesExplorer key={JSON.stringify(filters)} filters={filters} view={view} page={page} items={list.items} total={list.total} graph={graph} />
      ) : (
        <EmptyState title="Companies are unavailable right now" description="Try again in a moment." />
      )}
    </div>
  );
}
