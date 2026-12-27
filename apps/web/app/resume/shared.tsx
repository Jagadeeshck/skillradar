"use client";
import { useState } from "react";
import { ROLE_FAMILIES, searchJobsByKeyword, type Job } from "@/lib/api";
export function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}
export const buttonClass = "rounded-lg border px-3 py-1.5 text-sm font-semibold disabled:opacity-60";
export const primaryButtonClass = "rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60";
export type Target = { jobId?: number; targetRole?: string };
// Optional target: nothing, a role family, or a job found with the public job search.
export function TargetPicker({ value, onChange }: { value: Target; onChange: (target: Target) => void }) {
  const [mode, setMode] = useState<"none" | "role" | "job">(value.jobId ? "job" : value.targetRole ? "role" : "none");
  const [keyword, setKeyword] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  function choose(next: "none" | "role" | "job") {
    setMode(next);
    onChange({});
  }
  async function search() {
    if (!keyword.trim()) return;
    setSearching(true);
    setError(null);
    try {
      setJobs((await searchJobsByKeyword(keyword.trim())).slice(0, 25));
    } catch (err) {
      setError(errorMessage(err, "Job search failed."));
    } finally {
      setSearching(false);
    }
  }
  return (
    <fieldset className="space-y-2 text-sm">
      <legend className="font-medium">Target (optional)</legend>
      <div className="flex flex-wrap gap-3">
        {([["none", "No target"], ["role", "Role family"], ["job", "A job"]] as const).map(([key, label]) => (
          <label key={key} className="flex items-center gap-1">
            <input type="radio" name="ats-target" checked={mode === key} onChange={() => choose(key)} /> {label}
          </label>
        ))}
      </div>
      {mode === "role" ? (
        <select aria-label="Role family" className="rounded-lg border bg-white px-2 py-1" value={value.targetRole ?? ""} onChange={(event) => onChange(event.target.value ? { targetRole: event.target.value } : {})}>
          <option value="">Choose a role family</option>
          {ROLE_FAMILIES.map((family) => <option key={family} value={family}>{family}</option>)}
        </select>
      ) : null}
      {mode === "job" ? (
        <div className="space-y-2">
          <div className="flex gap-2">
            <input aria-label="Search jobs" placeholder="Search jobs by keyword" className="w-64 rounded-lg border px-2 py-1" value={keyword} onChange={(event) => setKeyword(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); void search(); } }} />
            <button type="button" className={buttonClass} disabled={searching} onClick={() => void search()}>{searching ? "Searching…" : "Search"}</button>
          </div>
          {error ? <p className="font-medium text-red-600">{error}</p> : null}
          {jobs.length > 0 ? (
            <select aria-label="Target job" className="max-w-full rounded-lg border bg-white px-2 py-1" value={value.jobId ?? ""} onChange={(event) => onChange(event.target.value ? { jobId: Number(event.target.value) } : {})}>
              <option value="">Choose a job</option>
              {jobs.map((job) => <option key={job.id} value={job.id}>{job.title} · {job.company?.name ?? "Unknown company"}</option>)}
            </select>
          ) : null}
        </div>
      ) : null}
    </fieldset>
  );
}
export function VariantToggle({ value, onChange }: { value: "en-GB" | "en-US"; onChange: (variant: "en-GB" | "en-US") => void }) {
  return (
    <div className="inline-flex overflow-hidden rounded-lg border text-sm" role="group" aria-label="Spelling variant">
      {(["en-GB", "en-US"] as const).map((variant) => (
        <button key={variant} type="button" aria-pressed={value === variant} onClick={() => onChange(variant)} className={`px-3 py-1.5 font-medium ${value === variant ? "bg-primary text-primary-foreground" : "bg-white"}`}>
          {variant === "en-GB" ? "UK English" : "US English"}
        </button>
      ))}
    </div>
  );
}
