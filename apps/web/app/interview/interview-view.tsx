"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, CardTitle } from "@/components/ui/card";
import {
  ApiError,
  createInterviewPrep,
  deleteInterviewPrep,
  listInterviewPreps,
  searchJobsByKeyword,
  type InterviewPrepSummary,
  type Job,
} from "@/lib/api";
import { PrepDetail } from "./prep-detail";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";
function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}
export function InterviewView() {
  const [preps, setPreps] = useState<InterviewPrepSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [role, setRole] = useState("");
  const [keyword, setKeyword] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [jobId, setJobId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsResume, setNeedsResume] = useState(false);
  useEffect(() => {
    // ?job_id=<id> (from the agent) opens the preparation for that job, or creates it.
    const raw = new URLSearchParams(window.location.search).get("job_id");
    const wanted = raw && /^\d+$/.test(raw) ? Number(raw) : null;
    (async () => {
      try {
        const existing = await listInterviewPreps();
        setPreps(existing);
        if (wanted === null) return;
        const match = existing.find((prep) => prep.job_id === wanted);
        if (match) {
          setSelectedId(match.id);
          return;
        }
        const prep = await createInterviewPrep({ job_id: wanted });
        setPreps(await listInterviewPreps());
        setSelectedId(prep.id);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) setNeedsResume(true);
        setError(errorMessage(err, "Could not load your interview preparations."));
      }
    })();
  }, []);
  async function refresh() {
    setPreps(await listInterviewPreps());
  }
  async function onSearch() {
    setError(null);
    try {
      setJobs((await searchJobsByKeyword(keyword.trim())).slice(0, 20));
    } catch (err) {
      setError(errorMessage(err, "Could not search jobs."));
    }
  }
  async function onCreate(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNeedsResume(false);
    try {
      const prep = await createInterviewPrep(jobId ? { job_id: Number(jobId) } : { target_role: role.trim() });
      await refresh();
      setSelectedId(prep.id);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setNeedsResume(true);
      setError(errorMessage(err, "Could not create the preparation."));
    } finally {
      setBusy(false);
    }
  }
  async function onDelete(prep: InterviewPrepSummary) {
    setError(null);
    try {
      await deleteInterviewPrep(prep.id);
      if (selectedId === prep.id) setSelectedId(null);
      await refresh();
    } catch (err) {
      setError(errorMessage(err, "Could not delete the preparation."));
    }
  }
  const canCreate = jobId !== "" || role.trim() !== "";
  return (
    <div className="space-y-6">
      <PageHeader title="Interview preparation" description="Topics, questions, a checklist and answer practice for a job or a role. Practice scores are keyword and structure scores, not a judgement of whether your answer is correct." />
      <Card>
        <CardTitle>New preparation</CardTitle>
        <form onSubmit={onCreate} className="mt-4 grid gap-3 md:grid-cols-2">
          <label className="text-sm">
            <span className="font-medium">Target role</span>
            <input value={role} onChange={(event) => setRole(event.target.value)} disabled={jobId !== ""} maxLength={100} placeholder="For example Data Engineer" className="mt-1 w-full rounded-lg border p-2 disabled:opacity-50" />
          </label>
          <div className="text-sm">
            <label htmlFor="prep-job-search" className="font-medium">Or a specific job</label>
            <div className="mt-1 flex gap-2">
              <input id="prep-job-search" value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="Search jobs by keyword" className="w-full rounded-lg border p-2" />
              <button type="button" onClick={() => void onSearch()} className="rounded-lg border px-3 py-2 text-sm font-semibold">Search</button>
            </div>
            {jobs.length > 0 ? (
              <select aria-label="Job" value={jobId} onChange={(event) => setJobId(event.target.value)} className="mt-2 w-full rounded-lg border bg-card p-2">
                <option value="">No specific job</option>
                {jobs.map((job) => <option key={job.id} value={job.id}>{job.title} · {job.company?.name ?? "Unknown company"}</option>)}
              </select>
            ) : null}
          </div>
          <div>
            <button type="submit" disabled={busy || !canCreate} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60">{busy ? "Creating…" : "Create preparation"}</button>
          </div>
        </form>
        {error ? <p className="mt-3 text-sm font-medium text-danger">{error}</p> : null}
        {needsResume ? <p className="mt-3 text-sm">Behavioural prompts use your own experience. <Link className="font-semibold text-primary hover:underline" href="/resume">Upload a resume</Link></p> : null}
      </Card>
      {preps.length === 0 && !error ? <EmptyState title="No preparations yet" description="Choose a target role or job above to build your first preparation." /> : null}
      {preps.length > 0 ? (
        <Card>
          <CardTitle>Your preparations</CardTitle>
          <ul className="mt-3 space-y-2">
            {preps.map((prep) => (
              <li key={prep.id} className="flex items-center justify-between gap-3 rounded-lg bg-muted px-3 py-2 text-sm">
                <button type="button" onClick={() => setSelectedId(prep.id)} className="text-left font-medium text-primary hover:underline">
                  {prep.title} <span className="text-xs text-muted-foreground">({prep.checklist_done}/{prep.checklist_total} done)</span>
                </button>
                <button type="button" onClick={() => void onDelete(prep)} className="text-xs font-semibold text-danger">Delete</button>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      {selectedId !== null ? <PrepDetail key={selectedId} id={selectedId} onChecklistChange={() => void refresh()} /> : null}
    </div>
  );
}
