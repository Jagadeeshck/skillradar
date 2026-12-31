"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { fractionToPercent, type FitLevel } from "@skillradar/shared";
import { SeekerOnly } from "@/components/auth/seeker-only";
import { Card, CardTitle } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import { FitFeedback } from "@/components/jobs/fit-feedback";
import { getJobFit, getJobFitFeedback, type FitFeedbackItem, type JobFitItem, type JobFitResponse } from "@/lib/api";
const LEVEL: Record<FitLevel, { label: string; tone: "success" | "primary" | "warning" }> = {
  strong: { label: "Strong", tone: "success" },
  good: { label: "Good", tone: "primary" },
  stretch: { label: "Stretch", tone: "warning" },
};
/** Jobs that fit the signed-in seeker's resume, with why / why not and Good fit / Not a fit controls. Nothing for other visitors. */
export function FitJobs() {
  return (
    <SeekerOnly>
      <FitJobsPanel />
    </SeekerOnly>
  );
}
export function FitJobsPanel() {
  const [fit, setFit] = useState<JobFitResponse | null>(null);
  const [votes, setVotes] = useState<Record<number, FitFeedbackItem>>({});
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    getJobFit(20).then(setFit, () => setFailed(true));
    getJobFitFeedback().then((list) => setVotes(Object.fromEntries(list.items.map((item) => [item.job_id, item]))), () => undefined);
  }, []);
  if (failed) return null;
  if (!fit) return <Card aria-busy="true"><CardTitle>Jobs that fit your resume</CardTitle><p className="mt-2 text-sm text-muted-foreground">Loading…</p></Card>;
  if (fit.needs_resume) {
    return (
      <Card>
        <CardTitle>Jobs that fit your resume</CardTitle>
        <p className="mt-2 text-sm text-muted-foreground">Add a resume to see jobs that fit your work history.</p>
      </Card>
    );
  }
  return (
    <Card aria-labelledby="fit-jobs-title">
      <CardTitle id="fit-jobs-title">Jobs that fit your resume</CardTitle>
      {fit.message ? (
        <p role="status" data-testid="few-strong" className="mt-3 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-sm text-warning">
          {fit.message}. We only list jobs your experience supports, so this list is short on purpose.
        </p>
      ) : null}
      {fit.items.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No open jobs fit your experience well right now.</p> : null}
      <ul className="mt-3 space-y-3">
        {fit.items.map((item) => <FitJobCard key={item.job.id} item={item} vote={votes[item.job.id] ?? null} />)}
      </ul>
    </Card>
  );
}
export function FitJobCard({ item, vote }: { item: JobFitItem; vote: FitFeedbackItem | null }) {
  const percent = fractionToPercent(item.fit);
  const level = LEVEL[item.level ?? "good"];
  return (
    <li className="rounded-lg border p-3" data-testid="fit-job">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link href={`/jobs/${item.job.id}`} className="font-medium text-primary hover:underline">{item.job.title}</Link>
          <div className="text-xs text-muted-foreground">{[item.job.company?.name, item.job.city, item.job.country].filter(Boolean).join(" · ")}</div>
        </div>
        <div className="flex items-center gap-2">
          <Pill tone={level.tone}>{level.label}</Pill>
          <span className="tabular font-semibold">{percent}% fit</span>
        </div>
      </div>
      <div className="mt-2 grid gap-2 text-sm md:grid-cols-2">
        {item.why.length > 0 ? (
          <div>
            <p className="text-xs font-medium uppercase text-muted-foreground">Why this fits</p>
            <ul className="list-disc pl-5">{item.why.map((line) => <li key={line}>{line}</li>)}</ul>
          </div>
        ) : null}
        {(item.why_not ?? []).length > 0 ? (
          <div>
            <p className="text-xs font-medium uppercase text-muted-foreground">Why not</p>
            <ul className="list-disc pl-5">{(item.why_not ?? []).map((line) => <li key={line}>{line}</li>)}</ul>
          </div>
        ) : null}
      </div>
      <div className="mt-2"><FitFeedback jobId={item.job.id} initial={vote} /></div>
    </li>
  );
}
