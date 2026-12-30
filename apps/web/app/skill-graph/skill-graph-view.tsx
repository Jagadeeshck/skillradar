"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { GraphSidePanel } from "@/components/graph/graph-side-panel";
import { Card, CardTitle } from "@/components/ui/card";
import { ApiError, ROLE_FAMILIES, getSkillNetwork, type SkillNetworkFilters, type SkillNetworkResponse } from "@/lib/api";
import { expand, fractionToPercent, reveal, selectFocusView, showMore, subNetwork, SHOW_MORE_STEP, type GraphNode } from "@skillradar/shared";
// Cytoscape touches the DOM, so the canvas is loaded in the browser only.
const GraphCanvas = dynamic(() => import("@/components/graph/graph-canvas"), { ssr: false, loading: () => <div className="h-[600px] rounded-xl border border-slate-700 bg-slate-900 p-6 text-sm text-slate-200">Loading graph…</div> });
type Draft = { country: string; work_mode: string; employment_type: string; min_salary: string; min_score: string; role_family: string };
const EMPTY: Draft = { country: "", work_mode: "", employment_type: "", min_salary: "", min_score: "", role_family: "" };
function toFilters(draft: Draft): SkillNetworkFilters {
  const filters: SkillNetworkFilters = {};
  if (draft.country.trim()) filters.country = draft.country.trim().toUpperCase();
  if (draft.work_mode) filters.work_mode = draft.work_mode as SkillNetworkFilters["work_mode"];
  if (draft.employment_type) filters.employment_type = draft.employment_type as SkillNetworkFilters["employment_type"];
  if (draft.min_salary) filters.min_salary = Number(draft.min_salary);
  if (draft.min_score) filters.min_score = Number(draft.min_score) / 100;
  if (draft.role_family) filters.role_family = draft.role_family;
  return filters;
}
const pct = (value: number | null | undefined) => `${fractionToPercent(value)}%`;
export function SkillGraphView() {
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [network, setNetwork] = useState<SkillNetworkResponse | null>(null);
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [needsResume, setNeedsResume] = useState(false);
  const [tab, setTab] = useState<"graph" | "list">("graph");
  const [shown, setShown] = useState<string[] | null>(null);
  const [query, setQuery] = useState("");
  const [searchMessage, setSearchMessage] = useState<string | null>(null);
  const load = useCallback(async (next: Draft) => {
    setLoading(true);
    setError(null);
    setNeedsResume(false);
    try {
      setNetwork(await getSkillNetwork(toFilters(next)));
      setSelected(null);
      setShown(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setNeedsResume(true);
      else setError(err instanceof Error ? err.message : "Could not load the skill graph.");
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    // Initial load: state is already "loading", so only the callbacks set state.
    getSkillNetwork().then(
      (value) => {
        setNetwork(value);
        setLoading(false);
      },
      (err) => {
        if (err instanceof ApiError && err.status === 404) setNeedsResume(true);
        else setError(err instanceof Error ? err.message : "Could not load the skill graph.");
        setLoading(false);
      },
    );
  }, []);
  const onSelect = useCallback(
    (node: GraphNode | null) => {
      if (node?.type === "cluster") {
        // A cluster stands for a role family: filter to it and reload.
        if (node.role_family) {
          const next = { ...draft, role_family: node.role_family };
          setDraft(next);
          void load(next);
        }
        return;
      }
      setSelected(node);
    },
    [draft, load],
  );
  const focusIds = useMemo(() => (network ? selectFocusView(network).ids : []), [network]);
  const visibleIds = shown ?? focusIds;
  const visible = useMemo(() => (network ? subNetwork(network, visibleIds) : null), [network, visibleIds]);
  const totalNodes = network?.nodes.length ?? 0;
  const hiddenCount = visible ? totalNodes - visible.nodes.length : 0;
  const onExpand = useCallback(
    (node: GraphNode) => {
      if (network) setShown(expand(network, visibleIds, node.id).ids);
    },
    [network, visibleIds],
  );
  const onShowMore = useCallback(() => {
    if (network) setShown(showMore(network, visibleIds, SHOW_MORE_STEP).ids);
  }, [network, visibleIds]);
  function onSearch(event: React.FormEvent) {
    event.preventDefault();
    const needle = query.trim().toLowerCase();
    if (!network || !needle) return;
    const hit = network.nodes.find((n) => n.type !== "user" && [n.label, n.title, n.company].some((text) => text?.toLowerCase().includes(needle)));
    if (!hit) {
      setSearchMessage(`Nothing in this graph matches "${query.trim()}".`);
      return;
    }
    setSearchMessage(null);
    if (!visibleIds.includes(hit.id)) setShown(reveal(network, visibleIds, hit.id).ids);
    setTab("graph");
    onSelect(hit);
  }
  const input = "mt-1 w-full rounded-lg border bg-white p-2";
  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }
  const tabClass = (active: boolean) => `rounded-lg px-4 py-1.5 text-sm font-semibold ${active ? "bg-primary text-primary-foreground" : "border bg-white text-foreground hover:bg-muted"}`;
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Skill graph</h1>
        <p className="mt-2 text-muted-foreground">You are in the centre with your strongest skills and your best matches around you. Click a node to select it and reveal its neighbours, use Show more to add 20 nodes, or search for a skill or job. Emerald skills you have, amber are related, rose are missing. Jobs run from indigo to cyan as the match improves.</p>
      </div>
      <details className="rounded-xl border bg-white p-4 shadow-sm">
        <summary className="cursor-pointer text-sm font-semibold">Filters</summary>
        <form onSubmit={(event) => { event.preventDefault(); void load(draft); }} className="mt-3 grid gap-3 md:grid-cols-3 lg:grid-cols-6">
          <label className="text-sm"><span className="font-medium">Country (ISO code)</span><input value={draft.country} onChange={(e) => set("country", e.target.value)} maxLength={2} placeholder="GB" className={input} /></label>
          <label className="text-sm"><span className="font-medium">Work mode</span>
            <select value={draft.work_mode} onChange={(e) => set("work_mode", e.target.value)} className={input}><option value="">Any</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">On site</option></select></label>
          <label className="text-sm"><span className="font-medium">Employment</span>
            <select value={draft.employment_type} onChange={(e) => set("employment_type", e.target.value)} className={input}><option value="">Any</option><option value="permanent">Permanent</option><option value="contract">Contract</option><option value="freelance">Freelance</option><option value="part_time">Part time</option><option value="internship">Internship</option></select></label>
          <label className="text-sm"><span className="font-medium">Minimum salary</span><input type="number" min={0} value={draft.min_salary} onChange={(e) => set("min_salary", e.target.value)} className={input} /></label>
          <label className="text-sm"><span className="font-medium">Minimum match (%)</span><input type="number" min={0} max={100} value={draft.min_score} onChange={(e) => set("min_score", e.target.value)} className={input} /></label>
          <label className="text-sm"><span className="font-medium">Role family</span>
            <select value={draft.role_family} onChange={(e) => set("role_family", e.target.value)} className={input}><option value="">Any</option>{ROLE_FAMILIES.map((family) => <option key={family} value={family}>{family}</option>)}</select></label>
          <div className="flex gap-2 md:col-span-3 lg:col-span-6">
            <button type="submit" disabled={loading} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60">{loading ? "Loading…" : "Apply filters"}</button>
            <button type="button" onClick={() => { setDraft(EMPTY); void load(EMPTY); }} className="rounded-lg border px-4 py-2 text-sm font-semibold">Reset</button>
          </div>
        </form>
      </details>
      {error ? <p className="text-sm font-medium text-red-700">{error}</p> : null}
      {needsResume ? <Card><p className="text-sm">The graph is built from your resume. <Link className="font-semibold text-primary hover:underline" href="/resume">Upload a resume</Link></p></Card> : null}
      {network && visible ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div role="tablist" aria-label="Graph or list" className="flex gap-2">
              <button type="button" role="tab" aria-selected={tab === "graph"} onClick={() => setTab("graph")} className={tabClass(tab === "graph")}>Graph</button>
              <button type="button" role="tab" aria-selected={tab === "list"} onClick={() => setTab("list")} className={tabClass(tab === "list")}>List</button>
            </div>
            <form onSubmit={onSearch} role="search" className="flex gap-2">
              <label className="sr-only" htmlFor="graph-search">Find a skill or job in the graph</label>
              <input id="graph-search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a skill or job" className="w-56 rounded-lg border bg-white p-2 text-sm" />
              <button type="submit" className="rounded-lg border bg-white px-3 py-2 text-sm font-semibold hover:bg-muted">Focus</button>
            </form>
          </div>
          {searchMessage ? <p className="text-sm text-muted-foreground" role="status">{searchMessage}</p> : null}
          <p className="text-sm text-muted-foreground">
            Showing {visible.nodes.length} of {totalNodes} nodes ({network.shown_jobs} of {network.total_jobs} matching jobs loaded{network.clustered_jobs > 0 ? `, ${network.clustered_jobs} grouped into role family clusters, click a cluster to filter to it` : ""}). Scores are keyword matches, not a hiring prediction.
          </p>
          {tab === "graph" ? (
            <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
              <GraphCanvas network={visible} selectedId={selected?.id ?? null} onSelect={onSelect} onExpand={onExpand} onShowMore={onShowMore} hiddenCount={hiddenCount} />
              {selected ? <GraphSidePanel key={selected.id} node={selected} onClose={() => setSelected(null)} /> : <Card><CardTitle>Selection</CardTitle><p className="mt-2 text-sm text-muted-foreground">Select a job to see its match, or a rose skill to see what it unlocks.</p></Card>}
            </div>
          ) : (
            <NodeTable nodes={network.nodes} onSelect={(node) => { setSelected(node); setTab("graph"); if (!visibleIds.includes(node.id)) setShown(reveal(network, visibleIds, node.id).ids); }} />
          )}
        </>
      ) : null}
    </div>
  );
}
type SortKey = "name" | "type" | "detail";
function detailOf(node: GraphNode): { text: string; value: number } {
  if (node.type === "job") return { text: `${pct(node.score)} match`, value: node.score ?? 0 };
  if (node.type === "skill") return node.status === "missing" ? { text: `missing, unlocks ${node.jobs_unlocked ?? 0}`, value: (node.jobs_unlocked ?? 0) / 1000 } : { text: node.status === "strong" ? "strong" : "related", value: node.status === "strong" ? 2 : 1.5 };
  return { text: `${node.count ?? 0} jobs, avg ${pct(node.avg_score)}`, value: node.avg_score ?? 0 };
}
function nameOf(node: GraphNode): string {
  return node.type === "job" ? `${node.title ?? node.label}${node.company ? `, ${node.company}` : ""}` : node.label;
}
function NodeTable({ nodes, onSelect }: { nodes: GraphNode[]; onSelect: (node: GraphNode) => void }) {
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "detail", dir: -1 });
  const rows = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    const list = nodes.filter((n) => n.type !== "user" && (!needle || nameOf(n).toLowerCase().includes(needle) || n.type.includes(needle)));
    const key = (n: GraphNode) => (sort.key === "name" ? nameOf(n).toLowerCase() : sort.key === "type" ? n.type : detailOf(n).value);
    return list.sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0) * sort.dir || (a.id < b.id ? -1 : 1));
  }, [nodes, filter, sort]);
  const head = (key: SortKey, label: string) => (
    <th scope="col" aria-sort={sort.key === key ? (sort.dir === 1 ? "ascending" : "descending") : "none"} className="px-3 py-2 text-left font-semibold">
      <button type="button" onClick={() => setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : key === "detail" ? -1 : 1 }))} className="hover:underline">{label}{sort.key === key ? (sort.dir === 1 ? " ▲" : " ▼") : ""}</button>
    </th>
  );
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle>All {rows.length} nodes as a table</CardTitle>
        <label className="text-sm"><span className="sr-only">Search the table</span><input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search skills, jobs, companies" className="w-64 rounded-lg border bg-white p-2 text-sm" /></label>
      </div>
      <div className="mt-3 max-h-[560px] overflow-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-muted text-foreground"><tr>{head("name", "Name")}{head("type", "Type")}{head("detail", "Detail")}</tr></thead>
          <tbody>
            {rows.map((node) => (
              <tr key={node.id} className="border-t">
                <td className="px-3 py-1.5"><button type="button" onClick={() => onSelect(node)} className="text-left font-medium text-primary hover:underline">{nameOf(node)}</button></td>
                <td className="px-3 py-1.5 capitalize text-muted-foreground">{node.type}</td>
                <td className="px-3 py-1.5 text-muted-foreground">{detailOf(node).text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
