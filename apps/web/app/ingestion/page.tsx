"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { trackEvent } from "@/lib/telemetry";
import { createIngestionRun, getIngestionRuns, type IngestionRun, type IngestionRunCreatePayload } from "@/lib/api";

const sourceLabels: Record<IngestionRunCreatePayload["source"], string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  remoteok: "RemoteOK",
};

export default function IngestionPage() {
  const [runs, setRuns] = useState<IngestionRun[]>([]);
  const [source, setSource] = useState<IngestionRunCreatePayload["source"]>("greenhouse");
  const [slug, setSlug] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const slugLabel = useMemo(() => {
    if (source === "greenhouse") return "Greenhouse board token";
    if (source === "lever") return "Lever company slug";
    return "RemoteOK tag (optional)";
  }, [source]);

  async function refreshRuns() {
    setRuns(await getIngestionRuns());
  }

  useEffect(() => {
    refreshRuns().catch((error) => setStatusMessage(error instanceof Error ? error.message : "Could not load ingestion runs."));
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setStatusMessage(null);
    try {
      await trackEvent("ingestion.run.started", { source });
      const config: Record<string, string> = {};
      if (source === "greenhouse") config.board_token = slug.trim();
      if (source === "lever") config.company = slug.trim();
      if (source === "remoteok" && slug.trim()) config.tag = slug.trim();
      if (companyName.trim()) config.company_name = companyName.trim();
      const run = await createIngestionRun({ source, config });
      setStatusMessage(`Run ${run.id} ${run.status}: found ${run.jobs_found}, created ${run.jobs_created}, updated ${run.jobs_updated}.`);
      await trackEvent("ingestion.run.completed", { source, status: run.status, jobs_found: run.jobs_found, jobs_created: run.jobs_created, jobs_updated: run.jobs_updated });
      await refreshRuns();
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Could not start ingestion run.");
      await trackEvent("ingestion.run.failed", { source });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Job feed ingestion</h1>
        <p className="mt-2 text-muted-foreground">Fetch terms-compliant public ATS feeds and make jobs available to SkillRadar recommendations.</p>
      </div>

      <form onSubmit={onSubmit} className="grid gap-4 rounded-xl border bg-white p-5 shadow-sm md:grid-cols-4">
        <label className="space-y-2 text-sm font-medium text-slate-700">
          Source
          <select value={source} onChange={(event) => setSource(event.target.value as IngestionRunCreatePayload["source"])} className="w-full rounded-lg border px-3 py-2">
            {Object.entries(sourceLabels).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </label>
        <label className="space-y-2 text-sm font-medium text-slate-700 md:col-span-2">
          {slugLabel}
          <input value={slug} onChange={(event) => setSlug(event.target.value)} required={source !== "remoteok"} className="w-full rounded-lg border px-3 py-2" placeholder={source === "greenhouse" ? "elastic" : source === "lever" ? "example-company" : "contract"} />
        </label>
        <label className="space-y-2 text-sm font-medium text-slate-700">
          Company name
          <input value={companyName} onChange={(event) => setCompanyName(event.target.value)} className="w-full rounded-lg border px-3 py-2" placeholder="Elastic" />
        </label>
        <div className="md:col-span-4">
          <button type="submit" disabled={isSubmitting} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-60">
            {isSubmitting ? "Running..." : "Run ingestion"}
          </button>
        </div>
        {statusMessage && <p className="text-sm text-slate-700 md:col-span-4">{statusMessage}</p>}
      </form>

      <section className="rounded-xl border bg-white shadow-sm">
        <div className="border-b px-5 py-4">
          <h2 className="text-lg font-semibold">Recent ingestion runs</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-3">ID</th>
                <th className="px-5 py-3">Source</th>
                <th className="px-5 py-3">Status</th>
                <th className="px-5 py-3">Found</th>
                <th className="px-5 py-3">Created</th>
                <th className="px-5 py-3">Updated</th>
                <th className="px-5 py-3">Started</th>
                <th className="px-5 py-3">Error</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {runs.map((run) => (
                <tr key={run.id}>
                  <td className="px-5 py-3 font-medium">{run.id}</td>
                  <td className="px-5 py-3">{run.source}</td>
                  <td className="px-5 py-3">{run.status}</td>
                  <td className="px-5 py-3">{run.jobs_found}</td>
                  <td className="px-5 py-3">{run.jobs_created}</td>
                  <td className="px-5 py-3">{run.jobs_updated}</td>
                  <td className="px-5 py-3">{run.started_at ? new Date(run.started_at).toLocaleString() : "—"}</td>
                  <td className="max-w-xs truncate px-5 py-3 text-red-600">{run.error_message ?? "—"}</td>
                </tr>
              ))}
              {runs.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-5 py-8 text-center text-muted-foreground">No ingestion runs yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
