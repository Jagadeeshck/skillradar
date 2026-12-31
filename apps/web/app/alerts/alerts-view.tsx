"use client";
import { useEffect, useState } from "react";
import { createAlert, deleteAlert, listAlerts, runAlertsNow, updateAlert, type AlertCriteria, type JobAlertRead } from "@/lib/api";
import { UNREAD_CHANGED_EVENT } from "@/lib/use-unread-count";
import { EmptyState } from "@/components/ui/empty-state";
const EMPTY_FORM = { name: "", keyword: "", skills: "", role_family: "", country: "", city: "", remote_policy: "", min_match_score: "", min_skillradar_score: "" };
type FormState = typeof EMPTY_FORM;
// Drops empty fields; scores are entered as percentages (0-100) and sent as the API expects.
function toCriteria(form: FormState): AlertCriteria {
  const criteria: AlertCriteria = {};
  for (const key of ["keyword", "role_family", "country", "city", "remote_policy"] as const) {
    const value = form[key].trim();
    if (value) criteria[key] = value;
  }
  const skills = form.skills.split(",").map((skill) => skill.trim()).filter(Boolean);
  if (skills.length) criteria.skills = skills;
  const match = Number(form.min_match_score);
  if (form.min_match_score.trim() && Number.isFinite(match)) criteria.min_match_score = match / 100;
  const radar = Number(form.min_skillradar_score);
  if (form.min_skillradar_score.trim() && Number.isFinite(radar)) criteria.min_skillradar_score = Math.round(radar);
  return criteria;
}
function describe(criteria: AlertCriteria): string {
  return Object.entries(criteria)
    .filter(([, value]) => value !== null && value !== undefined && !(Array.isArray(value) && value.length === 0))
    .map(([key, value]) => `${key.replace(/_/g, " ")}: ${Array.isArray(value) ? value.join(", ") : value}`)
    .join(" · ");
}
export function AlertsView() {
  const [alerts, setAlerts] = useState<JobAlertRead[]>([]);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  useEffect(() => {
    listAlerts().then(setAlerts, () => setError("Could not load alerts."));
  }, []);
  function field(key: keyof FormState, label: string, placeholder = "") {
    return (
      <label className="block text-sm">
        <span className="font-medium">{label}</span>
        <input className="mt-1 w-full rounded-lg border p-2" placeholder={placeholder} value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} />
      </label>
    );
  }
  async function onCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const criteria = toCriteria(form);
    if (!form.name.trim()) return setError("Give the alert a name.");
    if (Object.keys(criteria).length === 0) return setError("Add at least one criterion.");
    try {
      const created = await createAlert({ name: form.name.trim(), criteria });
      setAlerts((current) => [created, ...current]);
      setForm(EMPTY_FORM);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the alert.");
    }
  }
  async function toggle(alert: JobAlertRead) {
    try {
      const updated = await updateAlert(alert.id, { is_active: !alert.is_active });
      setAlerts((current) => current.map((row) => (row.id === alert.id ? updated : row)));
    } catch {
      setError("Could not update the alert.");
    }
  }
  async function remove(alert: JobAlertRead) {
    try {
      await deleteAlert(alert.id);
      setAlerts((current) => current.filter((row) => row.id !== alert.id));
    } catch {
      setError("Could not delete the alert.");
    }
  }
  async function runNow() {
    setStatus(null);
    try {
      const result = await runAlertsNow();
      setStatus(`Run complete: ${result.created} new notification${result.created === 1 ? "" : "s"}.`);
      window.dispatchEvent(new Event(UNREAD_CHANGED_EVENT));
    } catch {
      setError("Could not run alerts.");
    }
  }
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-bold tracking-tight">Job alerts</h1>
        <button type="button" onClick={() => void runNow()} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground">Run now</button>
      </div>
      {status ? <p className="text-sm text-muted-foreground">{status}</p> : null}
      {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
      <form onSubmit={onCreate} className="grid gap-3 rounded-xl border bg-card p-5 shadow-sm md:grid-cols-2">
        {field("name", "Alert name", "Remote backend roles")}
        {field("keyword", "Keyword")}
        {field("skills", "Skills (comma separated, all required)", "Python, SQL")}
        {field("role_family", "Role family")}
        {field("country", "Country")}
        {field("city", "City")}
        {field("remote_policy", "Remote policy", "remote")}
        {field("min_match_score", "Minimum match (%)", "70")}
        {field("min_skillradar_score", "Minimum SkillRadar score", "60")}
        <div className="md:col-span-2">
          <button className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground">Create alert</button>
        </div>
      </form>
      {alerts.length === 0 ? <EmptyState title="No alerts yet" description="Fill in the form above to be told about new matching jobs." /> : null}
      <ul className="space-y-3">
        {alerts.map((alert) => (
          <li key={alert.id} className="flex flex-col gap-2 rounded-xl border bg-card p-4 shadow-sm md:flex-row md:items-center md:justify-between">
            <div>
              <p className="font-semibold">{alert.name}</p>
              <p className="text-sm text-muted-foreground">{describe(alert.criteria)}</p>
            </div>
            <div className="flex items-center gap-2">
              <label className="flex items-center gap-1 text-sm">
                <input type="checkbox" checked={alert.is_active} onChange={() => void toggle(alert)} /> Active
              </label>
              <button type="button" onClick={() => void remove(alert)} className="rounded-lg border px-3 py-1 text-sm font-medium text-danger">Delete</button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
