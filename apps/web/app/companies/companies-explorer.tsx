"use client";
import type { CompanyGraph, CompanyListItem } from "@skillradar/shared";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore, useTransition } from "react";
import { CompanyTable } from "@/components/companies/company-table";
import { RecommendedCompaniesPanel } from "@/components/companies/recommended-companies";
import { ROLE_FAMILIES } from "@/lib/api";
import { webglSupported } from "@/lib/company-map";
import { COMPANY_VIEWS, COUNTRY_CHOICES, PAGE_SIZE, hasFilters, hrefFor, type CompanyFilterValues, type CompanyView } from "@/lib/companies";
const loading = <div className="grid h-[400px] place-items-center rounded-xl border bg-white text-sm text-muted-foreground">Loading…</div>;
const CompanyMapGl = dynamic(() => import("@/components/companies/company-map-gl"), { ssr: false, loading: () => loading });
// The earlier SVG map stays as the fallback for browsers without WebGL.
const CompanyMap = dynamic(() => import("@/components/companies/company-map"), { ssr: false, loading: () => loading });
const CompanyNetwork = dynamic(() => import("@/components/companies/company-network"), { ssr: false, loading: () => loading });
const VIEW_LABELS: Record<CompanyView, string> = { map: "Map", network: "Network", table: "Table" };
const field = "mt-1 w-full rounded-md border bg-white px-2 py-1.5 text-sm";
export function CompaniesExplorer({ filters, view, page, items, total, graph }: { filters: CompanyFilterValues; view: CompanyView; page: number; items: CompanyListItem[]; total: number; graph: CompanyGraph | null }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [draft, setDraft] = useState(filters);
  // Server and first client render assume WebGL; browsers without it switch to the SVG map.
  const webgl = useSyncExternalStore(() => () => {}, webglSupported, () => true);
  function apply(next: CompanyFilterValues, nextView: CompanyView = view, nextPage = 0) {
    startTransition(() => router.push(hrefFor(next, nextView, nextPage)));
  }
  const set = (key: keyof CompanyFilterValues) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setDraft({ ...draft, [key]: event.target.value });
  const lastPage = Math.max(0, Math.ceil(total / PAGE_SIZE) - 1);
  return (
    <div className={pending ? "space-y-6 opacity-70" : "space-y-6"} aria-busy={pending}>
      <form
        className="grid gap-3 rounded-xl border bg-white p-4 sm:grid-cols-2 lg:grid-cols-6"
        onSubmit={(event) => {
          event.preventDefault();
          apply(draft);
        }}
      >
        <label className="text-xs font-medium text-muted-foreground lg:col-span-2">Search<input className={field} value={draft.q} onChange={set("q")} placeholder="Company name" maxLength={100} /></label>
        <label className="text-xs font-medium text-muted-foreground">Country
          <select className={field} value={draft.country} onChange={set("country")}><option value="">Any</option>{COUNTRY_CHOICES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}</select>
        </label>
        <label className="text-xs font-medium text-muted-foreground">Work mode
          <select className={field} value={draft.work_mode} onChange={set("work_mode")}><option value="">Any</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">On site</option></select>
        </label>
        <label className="text-xs font-medium text-muted-foreground">Role family
          <select className={field} value={draft.role_family} onChange={set("role_family")}><option value="">Any</option>{ROLE_FAMILIES.map((r) => <option key={r} value={r}>{r}</option>)}</select>
        </label>
        <label className="text-xs font-medium text-muted-foreground">Skill<input className={field} value={draft.skill} onChange={set("skill")} placeholder="e.g. Kubernetes" maxLength={100} /></label>
        <label className="text-xs font-medium text-muted-foreground">Min salary (a year)<input className={field} type="number" min={0} step={1000} value={draft.min_salary} onChange={set("min_salary")} /></label>
        <div className="flex items-end gap-2 lg:col-span-2">
          <button type="submit" className="rounded-md bg-primary px-4 py-1.5 text-sm font-semibold text-primary-foreground">Apply filters</button>
          {hasFilters(filters) ? (
            <button type="button" className="rounded-md border px-3 py-1.5 text-sm" onClick={() => { const empty = { q: "", country: "", work_mode: "", role_family: "", skill: "", min_salary: "" }; setDraft(empty); apply(empty); }}>Clear</button>
          ) : null}
        </div>
      </form>
      <RecommendedCompaniesPanel />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" aria-label="Companies view" className="inline-flex rounded-lg border bg-white p-1">
          {COMPANY_VIEWS.map((option) => (
            <button key={option} type="button" role="tab" aria-selected={view === option} onClick={() => apply(filters, option, page)} className={`rounded-md px-3 py-1 text-sm font-medium ${view === option ? "bg-primary text-primary-foreground" : "text-slate-800 hover:bg-slate-100"}`}>{VIEW_LABELS[option]}</button>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">{total} {total === 1 ? "company" : "companies"} with live open jobs{graph ? ` · ${graph.cities.length} cities` : ""}</p>
      </div>
      {view === "map" ? (graph ? (
        !webgl ? <CompanyMap cities={graph.cities} unmappedJobs={graph.unmapped_jobs} /> : <CompanyMapGl cities={graph.cities} unmappedJobs={graph.unmapped_jobs} totalCompanies={graph.companies.length} />
      ) : <p className="rounded-xl border bg-white p-6 text-sm text-muted-foreground">The map is unavailable. The table below still works.</p>) : null}
      {view === "network" ? (graph && graph.companies.length > 0 ? <CompanyNetwork graph={graph} /> : <p className="rounded-xl border bg-white p-6 text-sm text-muted-foreground">No companies to draw for these filters.</p>) : null}
      <section aria-label="Company table" className="space-y-3">
        {view !== "table" ? <h2 className="text-lg font-semibold">All companies (table)</h2> : null}
        <CompanyTable items={items} />
        {total > PAGE_SIZE ? (
          <nav className="flex items-center justify-between text-sm" aria-label="Pagination">
            {page > 0 ? <Link className="font-semibold text-primary hover:underline" href={hrefFor(filters, view, page - 1)}>Previous</Link> : <span />}
            <span className="text-muted-foreground">Page {page + 1} of {lastPage + 1}</span>
            {page < lastPage ? <Link className="font-semibold text-primary hover:underline" href={hrefFor(filters, view, page + 1)}>Next</Link> : <span />}
          </nav>
        ) : null}
      </section>
    </div>
  );
}
