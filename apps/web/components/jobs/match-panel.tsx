"use client";
import { useEffect, useState } from "react";
import { SeekerOnly } from "@/components/auth/seeker-only";
import { Card, CardTitle } from "@/components/ui/card";
import { ApiError } from "@skillradar/shared";
import { getJobMatch, type JobMatchResponse } from "@/lib/api";
export function MatchPanel({ jobId }: { jobId: number }) {
  return (
    <SeekerOnly>
      <Panel jobId={jobId} />
    </SeekerOnly>
  );
}
const chipClass = {
  matched: "bg-green-100 text-green-800",
  related: "bg-amber-100 text-amber-800",
  missing: "bg-red-100 text-red-800",
} as const;
function pct(value: number): number {
  return Math.round(value * 100);
}
function Panel({ jobId }: { jobId: number }) {
  const [match, setMatch] = useState<JobMatchResponse | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  useEffect(() => {
    getJobMatch(jobId).then(setMatch, (err) => {
      setMessage(
        err instanceof ApiError && err.status === 404
          ? "Upload a resume to see how well you match this job."
          : "Could not load your match for this job.",
      );
    });
  }, [jobId]);
  if (message) return <Card><CardTitle>Your match</CardTitle><p className="mt-3 text-sm text-muted-foreground">{message}</p></Card>;
  if (!match) return <Card><CardTitle>Your match</CardTitle><p className="mt-3 text-sm text-muted-foreground">Loading…</p></Card>;
  const bars = [
    ["Skills", match.components.skills],
    ["Role", match.components.role],
    ["Seniority", match.components.seniority],
    ["Location", match.components.location],
  ] as const;
  return (
    <Card>
      <CardTitle>Your match</CardTitle>
      <div className="mt-3 text-4xl font-semibold">{pct(match.score)}%</div>
      <p className="mt-2 text-sm text-muted-foreground">{match.summary}</p>
      {match.low_confidence ? <p className="mt-2 text-sm font-medium text-amber-700">Low confidence: the job lists few skills.</p> : null}
      <div className="mt-4 space-y-2">
        {bars.map(([label, component]) => (
          <div key={label}>
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>{label}</span>
              <span>{pct(component.score)}%</span>
            </div>
            <div className="h-2 rounded-full bg-muted">
              <div className="h-2 rounded-full bg-primary" style={{ width: `${pct(component.score)}%` }} />
            </div>
          </div>
        ))}
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        {match.skills.map((skill) => (
          <span key={`${skill.status}-${skill.name}`} className={`rounded-full px-3 py-1 text-sm font-medium ${chipClass[skill.status]}`} title={skill.related_to ? `Related to ${skill.related_to}` : skill.status}>
            {skill.name} · {skill.status}
          </span>
        ))}
      </div>
      {match.action_plan.length ? (
        <div className="mt-4">
          <h4 className="text-sm font-semibold">Action plan</h4>
          <ol className="mt-2 space-y-3">
            {match.action_plan.map((item) => (
              <li key={item.skill} className="rounded-lg border p-3 text-sm">
                <div className="font-medium">{item.skill} <span className="text-xs text-muted-foreground">({item.priority} priority, {item.effort} effort)</span></div>
                <p className="text-muted-foreground">{item.reason}</p>
                <ul className="mt-1 list-disc pl-5 text-muted-foreground">
                  {item.steps.map((step) => <li key={step}>{step}</li>)}
                </ul>
              </li>
            ))}
          </ol>
          {match.other_actions.length ? (
            <ul className="mt-3 list-disc pl-5 text-sm text-muted-foreground">
              {match.other_actions.map((action) => <li key={action}>{action}</li>)}
            </ul>
          ) : null}
        </div>
      ) : null}
    </Card>
  );
}
