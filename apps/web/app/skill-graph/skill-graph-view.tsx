"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { GraphSidePanel } from "@/components/graph/graph-side-panel";
import { Card, CardTitle } from "@/components/ui/card";
import { ApiError, ROLE_FAMILIES, getSkillNetwork, type SkillNetworkFilters, type SkillNetworkResponse } from "@/lib/api";
import type { GraphNode } from "@skillradar/shared";
// Cytoscape touches the DOM, so the canvas is loaded in the browser only.
const GraphCanvas = dynamic(() => import("@/components/graph/graph-canvas"), { ssr: false, loading: () => <div className="h-[600px] rounded-xl border bg-white p-6 text-sm text-muted-foreground">Loading graph…</div> });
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
const pct = (value: number | null | undefined) => `${Math.round((value ?? 0) * 100)}%`;
export function SkillGraphView() {
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [network, setNetwork] = useState<SkillNetworkResponse | null>(null);
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [needsResume, setNeedsResume] = useState(false);
  const load = useCallback(async (next: Draft) => {
    setLoading(true);
    setError(null);
    setNeedsResume(false);
    try {
      setNetwork(await getSkillNetwork(toFilters(next)));
      setSelected(null);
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
  const groups = useMemo(() => {
    const nodes = network?.nodes ?? [];
    return {
      strong: nodes.filter((n) => n.type === "skill" && n.status === "strong"),
      partial: nodes.filter((n) => n.type === "skill" && n.status === "partial"),
      missing: nodes.filter((n) => n.type === "skill" && n.status === "missing"),
      jobs: nodes.filter((n) => n.type === "job"),
      clusters: nodes.filter((n) => n.type === "cluster"),
    };
  }, [network]);
  const input = "mt-1 w-full rounded-lg border bg-white p-2";
  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Skill graph</h1>
        <p className="mt-2 text-muted-foreground">You in the centre, your skills around you and jobs further out. Closer jobs match better. Green skills you have, amber are related to ones you have, red are missing.</p>
      </div>
      <Card>
        <CardTitle>Filters</CardTitle>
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
      </Card>
      {error ? <p className="text-sm font-medium text-red-600">{error}</p> : null}
      {needsResume ? <Card><p className="text-sm">The graph is built from your resume. <Link className="font-semibold text-primary hover:underline" href="/resume">Upload a resume</Link></p></Card> : null}
      {network ? (
        <>
          <p className="text-sm text-muted-foreground">
            Showing {network.shown_jobs} of {network.total_jobs} matching jobs{network.clustered_jobs > 0 ? `, ${network.clustered_jobs} grouped into role family clusters (click a cluster to filter to it)` : ""}. Scores are keyword matches, not a hiring prediction.
          </p>
          <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
            <GraphCanvas network={network} selectedId={selected?.id ?? null} onSelect={onSelect} />
            {selected ? <GraphSidePanel key={selected.id} node={selected} onClose={() => setSelected(null)} /> : <Card><CardTitle>Selection</CardTitle><p className="mt-2 text-sm text-muted-foreground">Select a job to see its match, or a red skill to see what it unlocks.</p></Card>}
          </div>
          <Card>
            <CardTitle>Graph as a list</CardTitle>
            <p className="mt-2 text-sm">
              You have {groups.strong.length} strong, {groups.partial.length} related and {groups.missing.length} missing skills among the {groups.jobs.length} jobs shown.
              {groups.jobs[0] ? ` Best match: ${groups.jobs[0].title ?? groups.jobs[0].label} at ${pct(groups.jobs[0].score)}.` : ""}
            </p>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <NodeList heading="Skills you have" nodes={groups.strong} onSelect={onSelect} detail={() => "strong"} />
              <NodeList heading="Related skills" nodes={groups.partial} onSelect={onSelect} detail={() => "related"} />
              <NodeList heading="Missing skills" nodes={groups.missing} onSelect={onSelect} detail={(n) => `unlocks ${n.jobs_unlocked ?? 0}`} />
              <NodeList heading="Jobs" nodes={groups.jobs} onSelect={onSelect} detail={(n) => pct(n.score)} />
              {groups.clusters.length > 0 ? <NodeList heading="Role family clusters" nodes={groups.clusters} onSelect={onSelect} detail={(n) => `${n.count ?? 0} jobs, avg ${pct(n.avg_score)}`} /> : null}
            </div>
          </Card>
        </>
      ) : null}
    </div>
  );
}
function NodeList({ heading, nodes, onSelect, detail }: { heading: string; nodes: GraphNode[]; onSelect: (node: GraphNode) => void; detail: (node: GraphNode) => string }) {
  if (nodes.length === 0) return null;
  return (
    <section>
      <h4 className="text-sm font-semibold">{heading}</h4>
      <ul className="mt-2 max-h-64 space-y-1 overflow-y-auto">
        {nodes.map((node) => (
          <li key={node.id}>
            <button type="button" onClick={() => onSelect(node)} className="flex w-full justify-between gap-2 rounded-lg bg-muted px-3 py-1.5 text-left text-sm hover:underline">
              <span className="truncate">{node.type === "job" ? `${node.title ?? node.label}${node.company ? `, ${node.company}` : ""}` : node.label}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{detail(node)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
