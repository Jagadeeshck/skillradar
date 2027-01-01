"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { clampPercent } from "@skillradar/shared";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getCareerRoles, setCareerRolePreference, type CareerPreferenceState, type CareerRoleItem, type CareerRolesResponse } from "@/lib/api";
const TIER_LABEL: Record<CareerRoleItem["tier"], string> = { strong: "Strong match", stretch: "Stretch role", pick: "Your pick", explore: "Explore", none: "Not enough evidence yet" };
const TIER_STYLE: Record<CareerRoleItem["tier"], string> = {
  strong: "bg-success/10 text-success ring-success/30",
  stretch: "bg-warning/10 text-warning ring-warning/30",
  pick: "bg-primary/10 text-primary ring-primary/30",
  explore: "bg-muted text-foreground ring-border",
  none: "bg-muted text-foreground ring-border",
};
const buttonClass = "rounded-md border px-2.5 py-1 text-xs font-semibold hover:bg-muted disabled:opacity-60";
function money(value: number | null | undefined, currency: string | null | undefined): string {
  return `${currency ?? ""} ${(value ?? 0).toLocaleString("en-GB")}`.trim();
}
function Salary({ item }: { item: CareerRoleItem }) {
  const { salary } = item;
  if (salary.status === "ok") return <p className="text-sm">Market pay (median of {salary.sample_size} listings): <strong>{money(salary.median, salary.currency)}</strong>, typically {money(salary.p25, salary.currency)} to {money(salary.p75, salary.currency)}.</p>;
  return <p className="text-sm text-muted-foreground">Pay: not enough listings with a stated salary yet ({salary.sample_size} so far).</p>;
}
function Role({ item, busy, onChange }: { item: CareerRoleItem; busy: boolean; onChange: (id: string, state: CareerPreferenceState) => void }) {
  const hasEvidence = item.evidence.titles.length + item.evidence.skills.length > 0;
  return (
    <article className="rounded-lg border p-4" aria-label={item.label}>
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="text-base font-semibold">{item.label}</h4>
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${TIER_STYLE[item.tier]}`}>{TIER_LABEL[item.tier]}</span>
        {item.score !== null && item.score !== undefined ? <span className="text-sm text-muted-foreground">{clampPercent(item.score)}% evidence score</span> : null}
        <span className="ml-auto text-xs text-muted-foreground">{item.open_jobs} open {item.open_jobs === 1 ? "role" : "roles"}</span>
      </div>
      <p className="mt-1 text-sm text-muted-foreground">{item.summary}</p>
      <p className="mt-2 text-sm">{item.why}</p>
      <p className="mt-1 text-xs text-muted-foreground">{item.confidence_note}</p>
      {hasEvidence ? (
        <div className="mt-2 flex flex-wrap gap-1.5" aria-label="Evidence from your resume">
          {item.evidence.titles.map((t) => <span key={`t-${t}`} className="rounded-full bg-primary/10 px-2.5 py-0.5 text-xs font-medium text-primary ring-1 ring-primary/30">{t}</span>)}
          {item.evidence.skills.map((s) => <span key={`s-${s}`} className="rounded-full bg-success/10 px-2.5 py-0.5 text-xs font-medium text-success ring-1 ring-success/30">{s}</span>)}
        </div>
      ) : null}
      {item.evidence.achievements.length > 0 ? <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted-foreground">{item.evidence.achievements.map((a) => <li key={a}>{a}</li>)}</ul> : null}
      <div className="mt-3"><Salary item={item} /></div>
      {item.gaps.length > 0 ? (
        <details className="mt-3">
          <summary className="cursor-pointer text-sm font-medium">What to add ({item.gaps.length})</summary>
          <ul className="mt-2 space-y-2 text-sm">
            {item.gaps.map((gap) => (
              <li key={gap.term}>
                <span className="font-medium">{gap.term}</span>
                <span className="text-muted-foreground">{gap.jobs_asking === null || gap.jobs_asking === undefined ? "" : ` · asked for in ${gap.jobs_asking} open ${gap.jobs_asking === 1 ? "role" : "roles"}`}</span>
                {gap.resources.length > 0 ? <ul className="ml-4 list-disc text-muted-foreground">{gap.resources.map((r) => <li key={r.url}><a className="text-primary hover:underline" href={r.url} target="_blank" rel="noreferrer">{r.title}</a> ({r.provider}{r.is_free ? ", free" : ""})</li>)}</ul> : null}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <div className="mt-3 flex gap-2">
        {item.pinned ? <button type="button" className={buttonClass} disabled={busy} onClick={() => onChange(item.id, "none")}>Unpin</button> : <button type="button" className={buttonClass} disabled={busy} onClick={() => onChange(item.id, "pinned")}>Pin</button>}
        <button type="button" className={buttonClass} disabled={busy} onClick={() => onChange(item.id, "hidden")}>Hide</button>
      </div>
    </article>
  );
}
function Disclosure({ title, children }: { title: string; children: React.ReactNode }) {
  return <details className="mt-4 rounded-lg border p-3"><summary className="cursor-pointer text-sm font-medium">{title}</summary><div className="mt-3 space-y-3">{children}</div></details>;
}
export function CareerRolesView({ data, busy, onChange }: { data: CareerRolesResponse; busy: boolean; onChange: (id: string, state: CareerPreferenceState) => void }) {
  return (
    <Card aria-labelledby="career-roles-title">
      <CardTitle id="career-roles-title">Career roles</CardTitle>
      <h3 className="mt-1 text-lg font-semibold">Roles your resume supports</h3>
      <p className="mt-1 text-sm text-muted-foreground">Based on your titles, skills and achievements, compared with {data.open_jobs_total} open roles. Nothing is claimed without evidence from your resume.</p>
      {data.needs_resume ? (
        <div className="mt-4 rounded-lg border border-primary/30 bg-primary/10 p-4">
          <p className="text-sm font-medium">Add a resume to see which roles you fit.</p>
          <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">{data.steps.map((s) => <li key={s.id}><Link className="font-semibold text-primary hover:underline" href={s.href}>{s.label}</Link></li>)}</ol>
        </div>
      ) : data.items.length === 0 ? <p className="mt-4 text-sm text-muted-foreground">Your resume does not yet show enough evidence for a role family. See the list below for what each role asks for.</p> : null}
      <div className="mt-4 space-y-3">{data.items.map((item) => <Role key={item.id} item={item} busy={busy} onChange={onChange} />)}</div>
      {data.explore.length > 0 ? (
        <Disclosure title={`Explore a role (${data.explore.length})`}>
          {data.explore.map((item) => (
            <div key={item.id} className="flex items-center gap-3 text-sm">
              <div className="min-w-0 flex-1"><span className="font-medium">{item.label}</span><span className="text-muted-foreground"> · {item.open_jobs} open {item.open_jobs === 1 ? "role" : "roles"}</span></div>
              <button type="button" className={buttonClass} disabled={busy} onClick={() => onChange(item.id, "pinned")}>Pin</button>
            </div>
          ))}
        </Disclosure>
      ) : null}
      {data.not_enough_evidence.length > 0 ? (
        <Disclosure title={`Not enough evidence yet (${data.not_enough_evidence.length})`}>
          {data.not_enough_evidence.map((item) => (
            <div key={item.id} className="flex items-start gap-3 text-sm">
              <div className="min-w-0 flex-1">
                <span className="font-medium">{item.label}</span>
                <span className="text-muted-foreground"> · {item.gaps.length > 0 ? `missing ${item.gaps.map((g) => g.term).join(", ")}` : "no gaps listed"}</span>
              </div>
              <button type="button" className={buttonClass} disabled={busy} onClick={() => onChange(item.id, "pinned")}>Pin</button>
            </div>
          ))}
        </Disclosure>
      ) : null}
      {data.hidden.length > 0 ? (
        <Disclosure title={`Hidden (${data.hidden.length})`}>
          {data.hidden.map((item) => (
            <div key={item.id} className="flex items-center gap-3 text-sm">
              <span className="min-w-0 flex-1 font-medium">{item.label}</span>
              <button type="button" className={buttonClass} disabled={busy} onClick={() => onChange(item.id, "none")}>Undo</button>
            </div>
          ))}
        </Disclosure>
      ) : null}
    </Card>
  );
}
export function CareerRoles() {
  const [data, setData] = useState<CareerRolesResponse | null>(null);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let alive = true;
    getCareerRoles().then((result) => alive && setData(result)).catch(() => alive && setError(true));
    return () => {
      alive = false;
    };
  }, [attempt]);
  const change = useCallback(async (id: string, state: CareerPreferenceState) => {
    setBusy(true);
    setError(false);
    try {
      await setCareerRolePreference(id, state);
      setData(await getCareerRoles(true));
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }, []);
  if (error) return <Card role="alert"><CardTitle>Career roles</CardTitle><p className="mt-3 text-sm text-muted-foreground">Career roles could not be loaded or saved. Try again in a moment.</p><Button className="mt-3" onClick={() => {
    setError(false);
    setAttempt((n) => n + 1);
  }}>Retry</Button></Card>;
  if (!data) return <div aria-busy="true" aria-label="Loading career roles"><Skeleton className="h-32 rounded-xl" /></div>;
  return <CareerRolesView data={data} busy={busy} onChange={change} />;
}
