"use client";

import { useEffect, useState } from "react";
import { RoleGuard } from "@/components/auth/role-guard";
import { trackEvent } from "@/lib/telemetry";
import { createIngestionRun, getIngestionRuns, type IngestionRun, type IngestionRunCreatePayload } from "@/lib/api";
import { DiscoveredBoardsSection, IngestionHealthSection } from "@/components/ingestion/health-section";
import { PageHeader } from "@/components/ui/page-header";

type PocFlow = {
  key: string;
  label: string;
  description: string;
  payload: IngestionRunCreatePayload;
  mock?: boolean;
};

const pocFlows: PocFlow[] = [
  {
    key: "global-banks",
    label: "Run Global Banks POC",
    description: "Seed terms-review watchlist companies and ingest a mock product feed for demo search and recommendations.",
    mock: true,
    payload: {
      source: "global_banks_watchlist",
      config: { provider: "global_banks_watchlist", mode: "mock", limit: 10 },
    },
  },
  {
    key: "mock-linkedin",
    label: "Run Mock LinkedIn POC",
    description: "Use a mock/approved-feed placeholder only. SkillRadar does not scrape LinkedIn live pages.",
    mock: true,
    payload: {
      source: "mock_linkedin",
      config: { provider: "mock_linkedin", mode: "mock", limit: 10 },
    },
  },
  {
    key: "mock-indeed",
    label: "Run Mock Indeed POC",
    description: "Use a mock/approved-feed placeholder only. SkillRadar does not scrape Indeed live pages.",
    mock: true,
    payload: {
      source: "mock_indeed",
      config: { provider: "mock_indeed", mode: "mock", limit: 10 },
    },
  },
];

export default function IngestionPage() {
  return (
    <RoleGuard role="admin">
      <IngestionRuns />
    </RoleGuard>
  );
}

function IngestionRuns() {
  const [runs, setRuns] = useState<IngestionRun[]>([]);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [runningKey, setRunningKey] = useState<string | null>(null);

  async function refreshRuns() {
    setRuns(await getIngestionRuns());
  }

  useEffect(() => {
    // Initial data load; setState runs after the awaited fetch, not synchronously.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    refreshRuns().catch((error) => setStatusMessage(error instanceof Error ? error.message : "Could not load ingestion runs."));
  }, []);

  async function runPoc(flow: PocFlow) {
    setRunningKey(flow.key);
    setStatusMessage(null);
    try {
      await trackEvent("ingestion.run.started", { source: flow.payload.source, mode: String(flow.payload.config.mode) });
      const run = await createIngestionRun(flow.payload);
      setStatusMessage(`Run ${run.id} ${run.status}: found ${run.jobs_found}, created ${run.jobs_created}, updated ${run.jobs_updated}.`);
      await trackEvent("ingestion.run.completed", { source: flow.payload.source, status: run.status, jobs_found: run.jobs_found, jobs_created: run.jobs_created, jobs_updated: run.jobs_updated });
      await refreshRuns();
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Could not start ingestion run.");
      await trackEvent("ingestion.run.failed", { source: flow.payload.source });
    } finally {
      setRunningKey(null);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Reliable ingestion demo flows" description="Trigger safe POC providers that persist, classify, deduplicate, and index jobs while emitting Elastic APM spans and business logs. LinkedIn and Indeed remain mock/approved-feed placeholders only." />

      <IngestionHealthSection />
      <DiscoveredBoardsSection />
      <section className="grid gap-4 lg:grid-cols-3">
        {pocFlows.map((flow) => (
          <div key={flow.key} className="rounded-xl border bg-card p-5 shadow-sm">
            <h2 className="text-lg font-semibold">{flow.label.replace("Run ", "")}</h2>
            {flow.mock ? <span className="mt-1 inline-block rounded-full bg-warning/10 px-2 py-0.5 text-xs font-semibold text-warning">Mock (not real data)</span> : null}
            <p className="mt-2 min-h-20 text-sm text-muted-foreground">{flow.description}</p>
            <button
              type="button"
              onClick={() => void runPoc(flow)}
              disabled={runningKey !== null}
              className="mt-4 w-full rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60"
            >
              {runningKey === flow.key ? "Running..." : flow.label}
            </button>
          </div>
        ))}
      </section>

      {statusMessage && <p className="rounded-lg border bg-card px-4 py-3 text-sm text-foreground shadow-sm">{statusMessage}</p>}

      <section className="rounded-xl border bg-card shadow-sm">
        <div className="border-b px-5 py-4">
          <h2 className="text-lg font-semibold">Recent ingestion runs</h2>
          <p className="mt-1 text-sm text-muted-foreground">Latest status from GET /ingestion/runs.</p>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y text-sm">
            <thead className="bg-muted text-left text-xs uppercase tracking-wide text-muted-foreground">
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
                  <td className="max-w-xs truncate px-5 py-3 text-danger">{run.error_message ?? "—"}</td>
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
