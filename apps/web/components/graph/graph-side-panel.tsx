"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApplyLink } from "@/components/telemetry/apply-link";
import { TrackButtons } from "@/components/jobs/track-buttons";
import { Card, CardTitle } from "@/components/ui/card";
import { ApiError, getJobMatch, type JobMatchResponse } from "@/lib/api";
import type { GraphNode } from "@skillradar/shared";
const pct = (value: number) => Math.round(value * 100);
export function GraphSidePanel({ node, onClose }: { node: GraphNode; onClose: () => void }) {
  return (
    <Card aria-live="polite">
      <div className="flex items-start justify-between gap-2">
        <CardTitle>{node.type === "job" ? "Job" : node.type === "skill" ? "Skill" : "Selection"}</CardTitle>
        <button type="button" onClick={onClose} className="text-xs font-semibold text-muted-foreground hover:underline">Close</button>
      </div>
      {node.type === "job" ? <JobDetails node={node} /> : null}
      {node.type === "skill" ? <SkillDetails node={node} /> : null}
      {node.type === "user" ? <p className="mt-2 text-sm">This is you. Skills sit around you and jobs further out. Closer jobs match better.</p> : null}
    </Card>
  );
}
function JobDetails({ node }: { node: GraphNode }) {
  const jobId = node.job_id ?? null;
  const [match, setMatch] = useState<JobMatchResponse | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  useEffect(() => {
    if (jobId === null) return;
    let live = true;
    getJobMatch(jobId).then(
      (value) => live && setMatch(value),
      (err) => live && setMessage(err instanceof ApiError && err.status === 404 ? "Upload a resume to see the match breakdown." : "Could not load the match breakdown."),
    );
    return () => {
      live = false;
    };
  }, [jobId]);
  if (jobId === null) return null;
  return (
    <div className="mt-2 space-y-3 text-sm">
      <div>
        <h3 className="text-lg font-semibold">{node.title ?? node.label}</h3>
        <p className="text-muted-foreground">{[node.company, node.country_code, node.work_mode].filter(Boolean).join(" · ")}</p>
      </div>
      <Link href={`/jobs/${jobId}`} className="font-medium text-primary hover:underline">Open the job page</Link>
      {message ? <p className="text-muted-foreground">{message}</p> : null}
      {!match && !message ? <p className="text-muted-foreground">Loading match…</p> : null}
      {match ? (
        <div>
          <div className="text-3xl font-semibold">{pct(match.score)}%</div>
          <p className="text-muted-foreground">{match.summary}</p>
          <dl className="mt-2 space-y-1">
            {([["Skills", match.components.skills], ["Role", match.components.role], ["Seniority", match.components.seniority], ["Location", match.components.location]] as const).map(([label, component]) => (
              <div key={label} className="flex justify-between"><dt className="text-muted-foreground">{label}</dt><dd className="font-medium">{pct(component.score)}%</dd></div>
            ))}
          </dl>
          <div className="mt-2 flex flex-wrap gap-1">
            {match.skills.map((skill) => (
              <span key={`${skill.status}-${skill.name}`} className={`rounded-full px-2 py-0.5 text-xs font-medium ${skill.status === "matched" ? "bg-green-100 text-green-800" : skill.status === "related" ? "bg-amber-100 text-amber-800" : "bg-red-100 text-red-800"}`}>{skill.name} · {skill.status}</span>
            ))}
          </div>
        </div>
      ) : null}
      {node.apply_url ? <ApplyLink href={node.apply_url} jobId={jobId} /> : null}
      <TrackButtons jobId={jobId} />
    </div>
  );
}
function SkillDetails({ node }: { node: GraphNode }) {
  const free = (node.resources ?? []).filter((resource) => resource.is_free).slice(0, 3);
  return (
    <div className="mt-2 space-y-3 text-sm">
      <h3 className="text-lg font-semibold">{node.label}</h3>
      <p className="text-muted-foreground">{node.status === "strong" ? "On your resume." : node.status === "partial" ? "Not on your resume, but you have a related skill." : "Not on your resume."}</p>
      {node.status === "missing" ? (
        <>
          <p>Unlocks <strong>{node.jobs_unlocked ?? 0}</strong> more job{node.jobs_unlocked === 1 ? "" : "s"} at 70% match or better. Required by <strong>{node.jobs_requiring ?? 0}</strong> job{node.jobs_requiring === 1 ? "" : "s"} shown.</p>
          {free.length > 0 ? (
            <ul className="space-y-1">
              {free.map((resource) => (
                <li key={resource.id}><a href={resource.url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">{resource.title}</a> <span className="text-xs text-muted-foreground">{resource.provider} · free</span></li>
              ))}
            </ul>
          ) : <p className="text-muted-foreground">No free resource in the catalogue yet.</p>}
          <Link href="/study-plans" className="inline-block font-semibold text-primary hover:underline">Build a study plan</Link>
        </>
      ) : null}
    </div>
  );
}
