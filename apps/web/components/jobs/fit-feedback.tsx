"use client";
import { useId, useState } from "react";
import type { FitFeedbackItem, FitFeedbackReason, FitVerdict } from "@skillradar/shared";
import { deleteJobFitFeedback, putJobFitFeedback } from "@/lib/api";
export const FIT_REASONS: { value: FitFeedbackReason; label: string }[] = [
  { value: "wrong_seniority", label: "Wrong seniority" },
  { value: "wrong_domain", label: "Wrong domain" },
  { value: "wrong_skills", label: "Wrong skills" },
  { value: "wrong_location", label: "Wrong location" },
  { value: "other", label: "Other" },
];
type Vote = { verdict: FitVerdict; reason: FitFeedbackReason | null } | null;
const buttonClass = "rounded-md border px-2.5 py-1 text-xs font-semibold hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50";
/** Good fit / Not a fit on one job, with a reason for Not a fit. Updates at once, rolls back if the save fails, and can be undone. */
export function FitFeedback({ jobId, initial = null, onChange }: { jobId: number; initial?: Pick<FitFeedbackItem, "verdict" | "reason"> | null; onChange?: (vote: Vote) => void }) {
  const [vote, setVote] = useState<Vote>(initial ? { verdict: initial.verdict, reason: initial.reason ?? null } : null);
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const groupId = useId();
  async function save(next: Vote) {
    const previous = vote;
    setVote(next);
    setPicking(false);
    setError(null);
    setBusy(true);
    onChange?.(next);
    try {
      if (next) await putJobFitFeedback(jobId, { verdict: next.verdict, reason: next.reason });
      else await deleteJobFitFeedback(jobId);
    } catch {
      setVote(previous);
      onChange?.(previous);
      setError("Could not save. Try again.");
    } finally {
      setBusy(false);
    }
  }
  if (vote) {
    const reason = FIT_REASONS.find((r) => r.value === vote.reason)?.label;
    return (
      <div className="flex flex-wrap items-center gap-2 text-xs" aria-live="polite">
        <span className="font-medium">{vote.verdict === "good" ? "Marked good fit" : `Marked not a fit${reason ? `: ${reason.toLowerCase()}` : ""}`}</span>
        <button type="button" className={buttonClass} disabled={busy} onClick={() => void save(null)}>Undo</button>
        {error ? <span role="alert" className="text-danger">{error}</span> : null}
      </div>
    );
  }
  return (
    <div className="space-y-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={buttonClass} disabled={busy} onClick={() => void save({ verdict: "good", reason: null })}>Good fit</button>
        <button type="button" className={buttonClass} disabled={busy} aria-expanded={picking} aria-controls={groupId} onClick={() => setPicking((open) => !open)}>Not a fit</button>
        {error ? <span role="alert" className="text-danger">{error}</span> : null}
      </div>
      {picking ? (
        <fieldset id={groupId} className="flex flex-wrap gap-2 rounded-md border p-2">
          <legend className="px-1 font-medium">Why is it not a fit?</legend>
          {FIT_REASONS.map((r) => (
            <button key={r.value} type="button" className={buttonClass} onClick={() => void save({ verdict: "bad", reason: r.value })}>{r.label}</button>
          ))}
        </fieldset>
      ) : null}
    </div>
  );
}
