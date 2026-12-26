"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError } from "@skillradar/shared";
import { Card, CardTitle } from "@/components/ui/card";
import { createStudyPlan, deleteStudyPlan, listStudyPlans, type StudyPlanRead } from "@/lib/api";
import { PlanView } from "./plan-view";

const ROLE_FAMILIES = ["", "AI/ML Engineering", "Data Engineering", "Search Engineering", "Platform Engineering", "Backend Engineering", "Frontend Engineering"];

export function StudyPlansView() {
  const [plans, setPlans] = useState<StudyPlanRead[]>([]);
  const [selected, setSelected] = useState<StudyPlanRead | null>(null);
  const [weeks, setWeeks] = useState(6);
  const [hours, setHours] = useState(5);
  const [freeOnly, setFreeOnly] = useState(true);
  const [useAi, setUseAi] = useState(true);
  const [role, setRole] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [needsResume, setNeedsResume] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    listStudyPlans().then(setPlans, () => setError("Could not load study plans."));
  }, []);

  async function onCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setNeedsResume(false);
    setBusy(true);
    try {
      const created = await createStudyPlan({ weeks, hours_per_week: hours, free_only: freeOnly, use_ai: useAi, ...(role ? { target_role: role } : {}) });
      setPlans((current) => [created, ...current]);
      setSelected(created);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setNeedsResume(true);
      else setError("Could not create the study plan.");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(plan: StudyPlanRead) {
    try {
      await deleteStudyPlan(plan.id);
      setPlans((current) => current.filter((row) => row.id !== plan.id));
      setSelected((current) => (current?.id === plan.id ? null : current));
    } catch {
      setError("Could not delete the study plan.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Study plan</h1>
        <p className="mt-2 max-w-3xl text-muted-foreground">A week by week plan to close the skill gaps in jobs that match your resume. Resources come from a checked catalog, free ones first.</p>
      </div>
      <Card>
        <CardTitle>New plan</CardTitle>
        <form onSubmit={onCreate} className="mt-4 grid gap-3 md:grid-cols-3">
          <label className="text-sm">
            <span className="font-medium">Weeks (2 to 12)</span>
            <input type="number" min={2} max={12} value={weeks} onChange={(event) => setWeeks(Number(event.target.value))} className="mt-1 w-full rounded-lg border p-2" />
          </label>
          <label className="text-sm">
            <span className="font-medium">Hours per week (1 to 40)</span>
            <input type="number" min={1} max={40} value={hours} onChange={(event) => setHours(Number(event.target.value))} className="mt-1 w-full rounded-lg border p-2" />
          </label>
          <label className="text-sm">
            <span className="font-medium">Target role (optional)</span>
            <select value={role} onChange={(event) => setRole(event.target.value)} className="mt-1 w-full rounded-lg border bg-white p-2">
              {ROLE_FAMILIES.map((family) => <option key={family} value={family}>{family || "Based on my overall gaps"}</option>)}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={freeOnly} onChange={(event) => setFreeOnly(event.target.checked)} /> Free resources only</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={useAi} onChange={(event) => setUseAi(event.target.checked)} /> Let AI arrange the weeks</label>
          <button type="submit" disabled={busy} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60">{busy ? "Creating…" : "Create plan"}</button>
        </form>
        {error ? <p className="mt-3 text-sm font-medium text-red-600">{error}</p> : null}
        {needsResume ? (
          <p className="mt-3 text-sm">We need a resume or a valid target to plan from. <Link className="font-semibold text-primary hover:underline" href="/resume">Upload a resume</Link></p>
        ) : null}
      </Card>
      {plans.length > 0 ? (
        <Card>
          <CardTitle>Your plans</CardTitle>
          <ul className="mt-3 space-y-2">
            {plans.map((plan) => (
              <li key={plan.id} className="flex items-center justify-between gap-3 rounded-lg bg-muted px-3 py-2 text-sm">
                <button type="button" onClick={() => setSelected(plan)} className="text-left font-medium text-primary hover:underline">{plan.title}</button>
                <button type="button" onClick={() => void onDelete(plan)} className="text-xs font-semibold text-red-600">Delete</button>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      {selected ? <PlanView plan={selected} /> : null}
    </div>
  );
}
