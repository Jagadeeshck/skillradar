"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { EMPTY_SELECTION, choiceLevel, recentre, select, selectionFromResponse, selectionQuery, type CareerSelection } from "@skillradar/shared";
import { Button, ButtonLink, buttonVariants } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { CareerList, FitText, Flags } from "@/components/career/career-list";
import { FitFeedback } from "@/components/jobs/fit-feedback";
import { createAlert, getCareerGraph, getJobFitFeedback, type CareerGraphNode, type CareerGraphResponse, type FitFeedbackItem } from "@/lib/api";
const CareerGraphCanvas = dynamic(() => import("@/components/career/career-graph-canvas"), { ssr: false, loading: () => <div className="h-[600px] rounded-xl border border-slate-700 bg-slate-900 p-6 text-sm text-slate-200">Loading graph…</div> });
const buttonClass = `${buttonVariants({ variant: "secondary" })} min-h-8 px-2.5 py-1 text-xs`;
const NEXT_STEP: Record<string, string> = { role: "Choose a role family to see where it is hiring.", location: "Choose a location to see companies with open roles.", company: "Choose a company to see its open jobs.", job: "Open a job to see the details and prepare your application." };
function SidePanel({ node, canChoose, onChoose, onRecentre, feedback = {} }: { node: CareerGraphNode | null; canChoose: boolean; onChoose: (node: CareerGraphNode) => void; onRecentre: (node: CareerGraphNode) => void; feedback?: Record<string, FitFeedbackItem> }) {
  if (!node) return <Card aria-label="Details"><CardTitle>Details</CardTitle><p className="mt-3 text-sm text-muted-foreground">Select a node to see why it fits and what is missing.</p></Card>;
  return (
    <Card aria-label="Details">
      <CardTitle>{node.kind === "profile" ? "You" : node.kind}</CardTitle>
      <h3 className="mt-1 text-lg font-semibold">{node.label}</h3>
      <p className="mt-1 text-sm"><FitText fit={node.fit} />{node.open_jobs != null ? <span className="text-muted-foreground"> · {node.open_jobs} open {node.open_jobs === 1 ? "role" : "roles"}</span> : null}</p>
      <div className="mt-2"><Flags flags={node.flags} /></div>
      {node.detail ? <p className="mt-1 text-sm text-muted-foreground">{node.detail}</p> : null}
      {node.why ? <p className="mt-2 text-sm">{node.why}</p> : null}
      {node.missing.length > 0 ? <p className="mt-2 text-sm"><span className="font-medium">Missing: </span>{node.missing.join(", ")}.</p> : null}
      {node.kind === "job" && node.fit != null ? <div className="mt-3"><FitFeedback key={node.id} jobId={Number(node.id)} initial={feedback[node.id] ?? null} /></div> : null}
      <div className="mt-3 flex flex-wrap gap-2">
        {node.kind === "job" && node.href ? <Link className={buttonClass} href={node.href}>Open job</Link> : null}
        {node.kind === "company" && node.href ? <Link className={buttonClass} href={node.href}>Company profile</Link> : null}
        {canChoose && node.kind !== "job" ? <button type="button" className={buttonClass} onClick={() => onChoose(node)}>Explore {node.label}</button> : null}
        {!canChoose && node.kind !== "job" ? <button type="button" className={buttonClass} onClick={() => onRecentre(node)}>Start from here</button> : null}
      </div>
    </Card>
  );
}
function EmptyState({ graph }: { graph: CareerGraphResponse }) {
  const [state, setState] = useState<"idle" | "busy" | "done" | "failed">("idle");
  const empty = graph.empty;
  if (!empty) return null;
  const alert = empty.alert;
  async function onAlert() {
    if (!alert) return;
    setState("busy");
    try {
      await createAlert({ name: alert.name, criteria: { keyword: alert.criteria.keyword } });
      setState("done");
    } catch {
      setState("failed");
    }
  }
  return (
    <Card role="status" aria-label="Nothing to show yet">
      <p className="text-sm font-medium">{empty.message}</p>
      {empty.code === "no_roles" && graph.needs_resume ? <ButtonLink className="mt-3" href="/resume">Add a resume</ButtonLink> : null}
      {alert ? (
        <div className="mt-3">
          <Button disabled={state === "busy" || state === "done"} onClick={onAlert}>Alert me</Button>
          <span className="ml-3 text-sm text-muted-foreground" aria-live="polite">{state === "done" ? "Alert created. We will tell you when a role appears." : state === "failed" ? "The alert could not be created. Try again." : "We will tell you when a matching role is posted."}</span>
        </div>
      ) : null}
    </Card>
  );
}
export function CareerView() {
  const [selection, setSelection] = useState<CareerSelection>(EMPTY_SELECTION);
  const [graph, setGraph] = useState<CareerGraphResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"graph" | "list">("graph");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<Record<string, FitFeedbackItem>>({});
  const atJobs = graph?.level === "job";
  useEffect(() => {
    if (!atJobs) return;
    getJobFitFeedback().then((list) => setFeedback(Object.fromEntries(list.items.map((item) => [String(item.job_id), item]))), () => undefined);
  }, [atJobs]);
  const query = JSON.stringify(selectionQuery(selection));
  useEffect(() => {
    let alive = true;
    getCareerGraph(JSON.parse(query))
      .then((result) => {
        if (!alive) return;
        setGraph(result);
        setError(null);
        setSelectedId(null);
      })
      .catch(() => alive && setError("The career graph could not be loaded. Check your connection and try again."));
    return () => {
      alive = false;
    };
  }, [query]);
  const nodes = useMemo(() => new Map((graph?.nodes ?? []).concat(graph?.rows ?? []).map((n) => [n.id, n])), [graph]);
  if (error) {
    return (
      <Card role="alert">
        <p className="text-sm">{error}</p>
        <Button className="mt-3" onClick={() => setSelection(EMPTY_SELECTION)}>Start again</Button>
      </Card>
    );
  }
  if (!graph) return <div className="space-y-4" aria-busy="true" aria-label="Loading your career graph"><Skeleton className="h-24 rounded-xl" /><Skeleton className="h-[600px] rounded-xl" /></div>;
  const level = choiceLevel(graph);
  const choose = (node: CareerGraphNode) => level && setSelection((current) => select(current, level, node.id));
  const onNodeSelect = (id: string | null) => setSelectedId(id);
  const chosen = selectedId ? (nodes.get(selectedId) ?? null) : null;
  const canChoose = chosen !== null && level !== null && chosen.kind === level;
  const roleOptions = graph.roles.some((r) => r.id === selection.role) || !selection.role ? graph.roles : [...graph.roles, ...graph.nodes.filter((n) => n.kind === "role" && n.id === selection.role)];
  return (
    <div className="space-y-4">
      {graph.needs_resume ? (
        <Card role="note" variant="glass"><p className="text-sm">Add a resume to see which roles fit you and how well. Until then you can explore any role: <Link className="font-semibold text-primary hover:underline" href="/resume">add a resume</Link>.</p></Card>
      ) : null}
      <Card>
        <div className="flex flex-wrap items-end gap-4">
          <label className="text-sm font-medium">
            Role family
            <select className="mt-1 block rounded-lg border bg-background p-2 text-sm" value={selection.role ?? ""} onChange={(e) => setSelection(e.target.value ? select(selection, "role", e.target.value) : EMPTY_SELECTION)}>
              <option value="">Choose a role family</option>
              {roleOptions.map((r) => <option key={r.id} value={r.id}>{r.label}{r.fit != null ? ` (${r.fit}%)` : ""}</option>)}
            </select>
          </label>
          <nav aria-label="Where you are" className="flex flex-wrap items-center gap-1 text-sm">
            {graph.breadcrumb.map((crumb, i) => (
              <span key={`${crumb.level}-${crumb.id ?? ""}`} className="flex items-center gap-1">
                {i > 0 ? <span aria-hidden className="text-muted-foreground">/</span> : null}
                <button type="button" className="rounded px-1 font-medium text-primary hover:underline disabled:text-foreground disabled:no-underline" disabled={i === graph.breadcrumb.length - 1} aria-current={i === graph.breadcrumb.length - 1 ? "location" : undefined} onClick={() => setSelection((current) => recentre(current, crumb.level))}>{crumb.label}</button>
              </span>
            ))}
          </nav>
          <div className="ml-auto flex gap-1" role="group" aria-label="View">
            {(["graph", "list"] as const).map((v) => <button key={v} type="button" aria-pressed={view === v} className={`rounded-md border px-3 py-1 text-sm font-medium transition-colors ${view === v ? "border-primary bg-primary text-primary-foreground" : "hover:bg-muted"}`} onClick={() => setView(v)}>{v === "graph" ? "Graph" : "List"}</button>)}
          </div>
        </div>
        <p className="mt-3 text-sm text-muted-foreground">{level ? NEXT_STEP[level] : NEXT_STEP.job}{graph.open_jobs_basis > 0 ? ` Based on ${graph.open_jobs_basis} open ${graph.open_jobs_basis === 1 ? "role" : "roles"}.` : ""}</p>
      </Card>
      <EmptyState key={graph.empty?.code ?? "none"} graph={graph} />
      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div>
          {view === "graph" ? <CareerGraphCanvas graph={graph} selectedId={selectedId} onSelect={onNodeSelect} /> : <CareerList rows={graph.rows} canChoose={level !== null} onChoose={choose} feedback={feedback} />}
        </div>
        <SidePanel node={chosen} canChoose={canChoose} onChoose={choose} feedback={feedback} onRecentre={(node) => setSelection((current) => (node.kind === "profile" ? EMPTY_SELECTION : recentre({ ...current, ...selectionFromResponse(graph) }, node.kind as "role" | "location" | "company")))} />
      </div>
    </div>
  );
}
