import { notFound } from "next/navigation";

import { ApplyLink } from "@/components/telemetry/apply-link";
import { JobViewTracker } from "@/components/telemetry/job-view-tracker";
import { MatchPanel } from "@/components/jobs/match-panel";
import { ApplicationKit } from "@/components/jobs/application-kit";
import { TrackButtons } from "@/components/jobs/track-buttons";
import { RadialGauge } from "@/components/charts/radial-gauge";
import { LogoBadge } from "@/components/companies/logo-badge";
import { Pill } from "@/components/ui/pill";
import { clampPercent } from "@skillradar/shared";
import { Card, CardTitle } from "@/components/ui/card";
import { MockBadge } from "@/components/jobs/mock-badge";
import { salaryRangeText, titleCase } from "@/lib/insights";
import { getJob } from "@/lib/api";
import { ClosedChip } from "@/components/freshness/closed-chip";
import { VerifiedAt } from "@/components/freshness/verified-at";
import { attributionRel } from "@/lib/attribution";

export const dynamic = "force-dynamic";

export default async function JobDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const job = await getJob(id);
  if (!job) notFound();
  const skills = job.skills ?? [];
  const salary = salaryRangeText({ salary_min_annual: job.salary_min_annual ?? null, salary_max_annual: job.salary_max_annual ?? null, currency: job.currency ?? null });
  const attribution = job.source_attribution as { text?: string; url?: string } | null;

  return (
    <div className="space-y-6">
      <JobViewTracker jobId={job.id} skillradarScore={job.skillradar_score} skillsCount={skills.length} />
      <div>
        <p className="flex items-center gap-2 text-sm font-medium text-primary">
          {job.company ? <LogoBadge name={job.company.name} logoUrl={job.company.logo_url} size={28} /> : null}
          {job.company?.name ?? "Unknown company"}
        </p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">{job.title}</h1>
        <MockBadge origin={job.data_origin} />
        <p className="mt-1 flex flex-wrap items-center gap-2">
          {job.status === "closed" ? <ClosedChip closedAt={job.closed_at} /> : null}
          <VerifiedAt lastSeenAt={job.last_seen_at} />
        </p>
        <p className="mt-2 text-muted-foreground">
          {[job.city, job.country].filter(Boolean).join(", ") || "Location not listed"} · {job.remote_policy ?? "Remote policy not listed"}
        </p>
        <p className="mt-1 text-sm text-muted-foreground">
          {[job.region ? `Region: ${job.region.toUpperCase()}` : null, job.work_mode && job.work_mode !== "unknown" ? `Work mode: ${titleCase(job.work_mode)}` : null, salary].filter(Boolean).join(" · ")}
        </p>
      </div>

      <section className="grid gap-4 md:grid-cols-3">
        <Card variant="glow">
          <CardTitle>SkillRadar score</CardTitle>
          <div className="mt-3"><RadialGauge fraction={clampPercent(job.skillradar_score) / 100} label="SkillRadar score" size={96} /></div>
        </Card>
        <Card>
          <CardTitle>Role classification</CardTitle>
          <div className="mt-3 text-xl font-semibold">{job.role_family ?? "Unclassified"}</div>
        </Card>
        <Card>
          <CardTitle>Apply URL</CardTitle>
          {job.status === "closed" ? (
            <p className="mt-3 text-sm text-muted-foreground">This job has closed, so applying is disabled.</p>
          ) : job.apply_url ? (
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
            <Pill key={jobSkill.id} className="px-3 py-1 text-sm">{jobSkill.skill.name}</Pill>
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

      <ApplicationKit jobId={job.id} />
      <Card>
        <CardTitle>Description</CardTitle>
        <p className="mt-4 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{job.description}</p>
        {attribution?.url && attribution.text ? (
          <a href={attribution.url} target="_blank" rel={attributionRel(attribution.url)} className="mt-4 inline-block text-xs text-muted-foreground hover:underline">{attribution.text}</a>
        ) : null}
        {job.source === "remoteok" && job.apply_url ? (
          <p className="mt-2 text-xs text-muted-foreground">
            Source:{" "}
            <a href={job.apply_url} target="_blank" rel={attributionRel(job.apply_url)} className="hover:underline">this job on Remote OK</a>
          </p>
        ) : null}
      </Card>
    </div>
  );
}
