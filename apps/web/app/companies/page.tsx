import { getCompanies, getCompanyGraph } from "@/lib/api";
import { listQuery, parseCompanyParams } from "@/lib/companies";
import { CompaniesExplorer } from "./companies-explorer";
export const dynamic = "force-dynamic";
export default async function CompaniesPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { filters, view, page } = parseCompanyParams(await searchParams);
  const [list, graph] = await Promise.all([getCompanies(listQuery(filters, page)), getCompanyGraph({ ...filters })]);
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Companies</h1>
        <p className="mt-2 text-muted-foreground">Companies hiring right now, built from live job data. Explore them on a map or as a skill network, then open a profile for roles, benefits and employee reviews.</p>
      </div>
      {list ? (
        <CompaniesExplorer key={JSON.stringify(filters)} filters={filters} view={view} page={page} items={list.items} total={list.total} graph={graph} />
      ) : (
        <p className="rounded-xl border bg-white p-6 text-sm text-muted-foreground">Companies are unavailable right now. Try again in a moment.</p>
      )}
    </div>
  );
}
