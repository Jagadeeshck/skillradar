"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ClosedChip } from "@/components/freshness/closed-chip";
import { ApplicationDocuments } from "@/components/jobs/application-documents";
import { deleteApplication, listApplications, updateApplication, type ApplicationRead, type ApplicationStatus } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";
const STATUSES: ApplicationStatus[] = ["saved", "applied", "interviewing", "offer", "rejected"];
function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}
export function ApplicationsView() {
  const [items, setItems] = useState<ApplicationRead[]>([]);
  const [filter, setFilter] = useState<ApplicationStatus | "all">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    listApplications().then(
      (rows) => {
        setItems(rows);
        setLoading(false);
      },
      (err) => {
        setError(errorMessage(err, "Could not load applications."));
        setLoading(false);
      },
    );
  }, []);
  function replace(updated: ApplicationRead) {
    setItems((current) => current.map((item) => (item.id === updated.id ? updated : item)));
  }
  async function changeStatus(item: ApplicationRead, status: ApplicationStatus) {
    setError(null);
    try {
      replace(await updateApplication(item.id, { status }));
    } catch (err) {
      setError(errorMessage(err, "Could not update status."));
    }
  }
  async function saveNotes(item: ApplicationRead, notes: string) {
    if (notes === (item.notes ?? "")) return;
    setError(null);
    try {
      replace(await updateApplication(item.id, { notes }));
    } catch (err) {
      setError(errorMessage(err, "Could not save notes."));
    }
  }
  async function remove(item: ApplicationRead) {
    setError(null);
    try {
      await deleteApplication(item.id);
      setItems((current) => current.filter((row) => row.id !== item.id));
    } catch (err) {
      setError(errorMessage(err, "Could not delete."));
    }
  }
  const visible = filter === "all" ? items : items.filter((item) => item.status === filter);
  return (
    <div className="space-y-6">
      <PageHeader title="Applications" description="Track saved jobs and move them through your pipeline. Choose Saved to see saved jobs only." />
      <div className="flex flex-wrap gap-2">
        {(["all", ...STATUSES] as const).map((value) => (
          <button
            key={value}
            type="button"
            onClick={() => setFilter(value)}
            className={`rounded-full border px-3 py-1 text-sm font-medium capitalize ${filter === value ? "bg-primary text-primary-foreground" : "bg-card"}`}
          >
            {value}
          </button>
        ))}
      </div>
      {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
      {loading ? <p className="text-sm text-muted-foreground">Loading…</p> : null}
      {!loading && visible.length === 0 ? <EmptyState title="Nothing here yet" description="Save a job from its detail page." /> : null}
      <div className="space-y-3">
        {visible.map((item) => (
          <article key={item.id} className="rounded-xl border bg-card p-4 shadow-sm">
            <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
              <div>
                <Link className="text-lg font-semibold text-primary hover:underline" href={`/jobs/${item.job_id}`}>{item.job.title}</Link>
                <p className="text-sm text-muted-foreground">{item.job.company_name ?? "Unknown company"}</p>
                {item.job.status === "closed" ? <ClosedChip closedAt={item.job.closed_at} /> : null}
              </div>
              <div className="flex items-center gap-2">
                <select
                  aria-label="Status"
                  className="rounded-lg border bg-card px-2 py-1 text-sm capitalize"
                  value={item.status}
                  onChange={(event) => void changeStatus(item, event.target.value as ApplicationStatus)}
                >
                  {STATUSES.map((status) => <option key={status} value={status}>{status}</option>)}
                </select>
                <button type="button" onClick={() => void remove(item)} className="rounded-lg border px-3 py-1 text-sm font-medium text-danger">Delete</button>
              </div>
            </div>
            <textarea
              aria-label="Notes"
              placeholder="Notes"
              defaultValue={item.notes ?? ""}
              onBlur={(event) => void saveNotes(item, event.target.value)}
              className="mt-3 w-full rounded-lg border p-2 text-sm"
              rows={2}
            />
            <details className="mt-3">
              <summary className="cursor-pointer text-sm font-semibold text-primary">Cover letter and recruiter email</summary>
              <div className="mt-3">
                <ApplicationDocuments applicationId={item.id} />
              </div>
            </details>
          </article>
        ))}
      </div>
    </div>
  );
}
