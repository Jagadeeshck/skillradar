"use client";
import Link from "next/link";
import { useState } from "react";
import { SeekerOnly } from "@/components/auth/seeker-only";
import { createApplication, type ApplicationStatus } from "@/lib/api";
export function TrackButtons({ jobId }: { jobId: number }) {
  return (
    <SeekerOnly>
      <Buttons jobId={jobId} />
    </SeekerOnly>
  );
}
function Buttons({ jobId }: { jobId: number }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function track(status: ApplicationStatus) {
    setBusy(true);
    setError(null);
    try {
      const application = await createApplication(jobId, status);
      setMessage(`Tracked as ${application.status}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the tracker.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="mt-4 flex flex-wrap items-center gap-3">
      <button type="button" disabled={busy} onClick={() => void track("saved")} className="rounded-lg border px-4 py-2 text-sm font-semibold disabled:opacity-60">
        Save
      </button>
      <button type="button" disabled={busy} onClick={() => void track("applied")} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60">
        Mark as applied
      </button>
      {message ? (
        <span className="text-sm text-muted-foreground">
          {message} <Link className="font-semibold text-primary hover:underline" href="/applications">View tracker</Link>
        </span>
      ) : null}
      {error ? <span className="text-sm font-medium text-red-600">{error}</span> : null}
    </div>
  );
}
