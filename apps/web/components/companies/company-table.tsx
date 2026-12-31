import type { CompanyListItem } from "@skillradar/shared";
import Link from "next/link";
import { LogoBadge } from "@/components/companies/logo-badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Pill } from "@/components/ui/pill";
import { COUNTRY_NAMES, sharePercent } from "@/lib/companies";
import { formatMoney } from "@/lib/insights";
/** Plain table; it is the accessible alternative to the map and the network. */
export function CompanyTable({ items }: { items: CompanyListItem[] }) {
  if (items.length === 0) return <EmptyState title="No companies match these filters" description="Clear a filter or widen the search." />;
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Companies with open jobs</caption>
        <thead className="border-b bg-muted text-xs uppercase text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2">Company</th>
            <th scope="col" className="px-3 py-2">Open jobs</th>
            <th scope="col" className="px-3 py-2">Remote</th>
            <th scope="col" className="px-3 py-2">Countries</th>
            <th scope="col" className="px-3 py-2">Top skills</th>
            <th scope="col" className="px-3 py-2">Median pay</th>
            <th scope="col" className="px-3 py-2">Reviews</th>
          </tr>
        </thead>
        <tbody>
          {items.map((company) => (
            <tr key={company.id} className="border-b align-top transition-colors last:border-0 hover:bg-muted/50">
              <th scope="row" className="px-3 py-2 font-semibold">
                <div className="flex items-center gap-2">
                  <LogoBadge name={company.name} logoUrl={company.logo_url} size={28} />
                  <div>
                    <Link href={`/companies/${company.id}`} className="text-primary hover:underline">{company.name}</Link>
                    {company.industry ? <span className="block text-xs font-normal text-muted-foreground">{company.industry}</span> : null}
                  </div>
                </div>
              </th>
              <td className="px-3 py-2"><Pill tone="primary" className="tabular font-semibold">{company.open_jobs}</Pill></td>
              <td className="px-3 py-2">{sharePercent(company.remote_share)}</td>
              <td className="px-3 py-2">{company.countries.map((code) => COUNTRY_NAMES[code] ?? code).join(", ") || "n/a"}</td>
              <td className="px-3 py-2">{company.top_skills.length ? <span className="flex flex-wrap gap-1">{company.top_skills.slice(0, 4).map((skill) => <Pill key={skill.name}>{skill.name}</Pill>)}</span> : "n/a"}</td>
              <td className="px-3 py-2">{company.salary?.median != null ? `${formatMoney(company.salary.median, company.salary.currency)} (n=${company.salary.sample_size})` : "n/a"}</td>
              <td className="px-3 py-2">{company.reviews && !company.reviews.thin && company.reviews.overall != null ? `${company.reviews.overall.toFixed(1)} of 5 (${company.reviews.count})` : `Not enough yet (${company.reviews?.count ?? 0} of 5)`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
