"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { SeekerOnly } from "@/components/auth/seeker-only";
import { ApplicationDocuments } from "@/components/jobs/application-documents";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { clampPercent } from "@skillradar/shared";
import { trackEvent } from "@/lib/telemetry";
import {
  createApplication,
  createResumeDocument,
  getCareerJobBrief,
  tailorResumeDocument,
  updateApplication,
  type CareerJobBrief,
} from "@/lib/api";
const buttonClass = `${buttonVariants({ variant: "secondary" })} min-h-9 px-3 py-1.5`;
function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}
// "For you" panel and Application kit for signed-in job seekers. Every step is started by the user.
// Nothing is applied for them: they open the employer page, submit there, then say "I applied".
export function ApplicationKit({ jobId }: { jobId: number }) {
  return (
    <SeekerOnly>
      <Kit jobId={jobId} />
    </SeekerOnly>
  );
}
function Kit({ jobId }: { jobId: number }) {
  const [brief, setBrief] = useState<CareerJobBrief | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloads, setReloads] = useState(0);
  useEffect(() => {
    getCareerJobBrief(jobId).then(setBrief, (err) => setLoadError(errorMessage(err, "Could not load your application kit.")));
  }, [jobId, reloads]);
  const load = () => setReloads((n) => n + 1);
  async function run(action: () => Promise<string>) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      setMessage(await action());
      load();
    } catch (err) {
      setError(errorMessage(err, "That did not work. Try again."));
    } finally {
      setBusy(false);
    }
  }
  if (loadError) return <Card><CardTitle>Application kit</CardTitle><p className="mt-3 text-sm text-muted-foreground">{loadError}</p></Card>;
  if (!brief) return <Card><CardTitle>Application kit</CardTitle><p className="mt-3 text-sm text-muted-foreground">Loading…</p></Card>;
  const { artefacts, company } = brief;
  const applicationId = artefacts.application_id ?? null;
  const applied = artefacts.application_status === "applied";
  const track = () => run(async () => {
    await createApplication(jobId, "saved");
    return "Saved to your tracker.";
  });
  const tailor = () => run(async () => {
    const baseId = artefacts.base_resume_document_id ?? (await createResumeDocument()).id;
    if (baseId === undefined) throw new Error("Could not create your base CV.");
    await tailorResumeDocument(baseId, jobId);
    return "Tailored CV created. It only reorders your skills for this job.";
  });
  const markApplied = () => run(async () => {
    if (applicationId !== null) await updateApplication(applicationId, { status: "applied" });
    else await createApplication(jobId, "applied");
    return "Marked as applied.";
  });
  return (
    <div className="space-y-4">
      <Card variant="glow">
        <CardTitle>For you</CardTitle>
        {brief.needs_resume ? (
          <p className="mt-3 text-sm text-muted-foreground">Add a resume to see how well you fit this job. <Link className="font-semibold text-primary hover:underline" href="/profile">Go to your profile</Link></p>
        ) : (
          <div className="mt-3 space-y-3 text-sm">
            <div className="tabular text-4xl font-semibold text-primary">{clampPercent(brief.fit)}% fit</div>
            {brief.why.length ? <p>You already have: {brief.why.join(", ")}.</p> : <p className="text-muted-foreground">No listed skill matches your resume yet.</p>}
            {brief.missing.length ? <p className="text-muted-foreground">Skills this job asks for that your resume does not show: {brief.missing.join(", ")}.</p> : null}
            {brief.roles.length ? (
              <p className="text-muted-foreground">Role families: {brief.roles.map((role) => (role.score !== null ? `${role.label} (${role.score}%)` : role.label)).join(", ")}.</p>
            ) : null}
          </div>
        )}
      </Card>
      <Card>
        <CardTitle>Application kit</CardTitle>
        <ol className="mt-3 space-y-4 text-sm">
          <li>
            <h4 className="font-semibold">1. Company</h4>
            {company ? (
              <div className="mt-1 space-y-1 text-muted-foreground">
                <p><Link className="font-semibold text-primary hover:underline" href={company.href}>{company.name}</Link> has {company.open_jobs} open job{company.open_jobs === 1 ? "" : "s"}.</p>
                {company.benefits.length ? <p>Job ads mention {company.benefits.join(", ").toLowerCase()}.</p> : null}
                {company.note ? <p>{company.note}</p> : null}
              </div>
            ) : <p className="mt-1 text-muted-foreground">This job is not linked to a company yet.</p>}
          </li>
          <li>
            <h4 className="font-semibold">2. Interview preparation</h4>
            <p className="mt-1 text-muted-foreground">{brief.revise.length ? `Revise first: ${brief.revise.join(", ")}.` : "Nothing missing to revise."}</p>
            <Link className={`${buttonClass} mt-2 inline-block`} href={`/interview?job_id=${jobId}`}>{artefacts.interview_prep_id ? "Open my preparation" : "Create preparation"}</Link>
          </li>
          <li>
            <h4 className="font-semibold">3. Track and tailor</h4>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" className={buttonClass} disabled={busy || applicationId !== null} onClick={() => void track()}>{applicationId !== null ? "Tracked" : "Track this job"}</button>
              <button type="button" className={buttonClass} disabled={busy || brief.needs_resume} onClick={() => void tailor()}>{artefacts.tailored_resume_document_id ? "Re-tailor my CV" : "Tailor my CV"}</button>
              {artefacts.tailored_resume_document_id ? <Link className={buttonClass} href="/resume">View CV versions</Link> : null}
            </div>
          </li>
          <li>
            <h4 className="font-semibold">4. Cover letter</h4>
            <p className="mt-1 text-muted-foreground">Generate a draft below, edit it, then Copy or Download it yourself.</p>
          </li>
          <li>
            <h4 className="font-semibold">5. Apply</h4>
            <p className="mt-1 text-muted-foreground">You submit the application on the employer page. Then tell us here.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {brief.job.apply_url ? (
                <a className={buttonClass} href={brief.job.apply_url} target="_blank" rel="noopener noreferrer" onClick={() => void trackEvent("job.apply.clicked", { job_id: jobId })}>Open employer page</a>
              ) : <span className="text-muted-foreground">No employer link for this job.</span>}
              <button type="button" className={buttonClass} disabled={busy || applied} onClick={() => void markApplied()}>{applied ? "Applied" : "I applied"}</button>
            </div>
          </li>
        </ol>
        {message ? <p className="mt-3 text-sm font-medium text-success">{message}</p> : null}
        {error ? <p className="mt-3 text-sm font-medium text-danger">{error}</p> : null}
      </Card>
      <ApplicationDocuments jobId={jobId} />
    </div>
  );
}
