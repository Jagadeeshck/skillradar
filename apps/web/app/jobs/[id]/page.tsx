import { notFound } from "next/navigation";

import { ApplyLink } from "@/components/telemetry/apply-link";
import { JobViewTracker } from "@/components/telemetry/job-view-tracker";
import { MatchPanel } from "@/components/jobs/match-panel";
import { TrackButtons } from "@/components/jobs/track-buttons";
import { Card, CardTitle } from "@/components/ui/card";
import { getJob } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function JobDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const job = await getJob(id);
  if (!job) notFound();
  const skills = job.skills ?? [];

  return (
    <div className="space-y-6">
      <JobViewTracker jobId={job.id} skillradarScore={job.skillradar_score} skillsCount={skills.length} />
      <div>
        <p className="text-sm font-medium text-primary">{job.company?.name ?? "Unknown company"}</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">{job.title}</h1>
        <p className="mt-2 text-muted-foreground">
          {[job.city, job.country].filter(Boolean).join(", ") || "Location not listed"} · {job.remote_policy ?? "Remote policy not listed"}
        </p>
      </div>

      <section className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardTitle>SkillRadar score</CardTitle>
          <div className="mt-3 text-4xl font-semibold">{job.skillradar_score}%</div>
        </Card>
        <Card>
          <CardTitle>Role classification</CardTitle>
          <div className="mt-3 text-xl font-semibold">{job.role_family ?? "Unclassified"}</div>
        </Card>
        <Card>
          <CardTitle>Apply URL</CardTitle>
          {job.apply_url ? (
            <ApplyLink href={job.apply_url} jobId={job.id} />
          ) : (
            <p className="mt-3 text-sm text-muted-foreground">No apply URL provided.</p>
          )}
        </Card>
      </section>

      <Card>
        <CardTitle>Extracted skills</CardTitle>
        <div className="mt-4 flex flex-wrap gap-2">
          {skills.map((jobSkill) => (
            <span key={jobSkill.id} className="rounded-full bg-muted px-3 py-1 text-sm font-medium">
              {jobSkill.skill.name}
            </span>
          ))}
          {skills.length === 0 ? <p className="text-sm text-muted-foreground">No skills extracted yet. Classify this job from the API.</p> : null}
        </div>
      </Card>

      <Card>
        <CardTitle>Evidence snippets</CardTitle>
        <div className="mt-4 space-y-3">
          {skills.map((jobSkill) => (
            <div key={jobSkill.id} className="rounded-lg border p-4">
              <div className="font-medium">{jobSkill.skill.name}</div>
              <p className="mt-1 text-sm text-muted-foreground">{jobSkill.evidence_text ?? "No evidence captured."}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <CardTitle>Description</CardTitle>
        <p className="mt-4 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{job.description}</p>
      </Card>
    </div>
  );
}
