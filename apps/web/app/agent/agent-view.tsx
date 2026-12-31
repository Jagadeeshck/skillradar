"use client";

import { formatFractionPercent } from "@skillradar/shared";
import Link from "next/link";
import { ClosedChip } from "@/components/freshness/closed-chip";
import { useCallback, useEffect, useState } from "react";
import { Card, CardTitle } from "@/components/ui/card";
import {
  getAgentActivity,
  getAgentDashboard,
  getAgentOutcomes,
  getAgentQueue,
  patchAgentPreferences,
  runAgentShortlist,
  type AgentActivityRead,
  type AgentDashboard,
  type AgentItemRead,
  type AgentOutcomes,
} from "@/lib/api";
import { activityText, errorMessage } from "@/lib/agent";

function percent(value: number | null): string {
  return value === null ? "not enough data" : formatFractionPercent(value);
}

export function AgentView() {
  const [dashboard, setDashboard] = useState<AgentDashboard | null>(null);
  const [pending, setPending] = useState<AgentItemRead[]>([]);
  const [activity, setActivity] = useState<AgentActivityRead[]>([]);
  const [outcomes, setOutcomes] = useState<AgentOutcomes | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const fetchAll = () => Promise.all([getAgentDashboard(), getAgentQueue("pending"), getAgentActivity(15), getAgentOutcomes()]);

  const show = useCallback(([dash, queue, log, stats]: Awaited<ReturnType<typeof fetchAll>>) => {
    setDashboard(dash);
    setPending(queue);
    setActivity(log);
    setOutcomes(stats);
  }, []);

  async function load() {
    try {
      show(await fetchAll());
    } catch (err) {
      setError(errorMessage(err, "Could not load the agent."));
    }
  }

  useEffect(() => {
    Promise.all([getAgentDashboard(), getAgentQueue("pending"), getAgentActivity(15), getAgentOutcomes()]).then(show, (err) => setError(errorMessage(err, "Could not load the agent.")));
  }, [show]);

  async function runNow() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await runAgentShortlist();
      setNotice(result.skipped_reason ? `Nothing added: ${result.skipped_reason.replace(/_/g, " ")}.` : `${result.created} new job${result.created === 1 ? "" : "s"} shortlisted.`);
      await load();
    } catch (err) {
      setError(errorMessage(err, "Could not run the shortlist."));
    } finally {
      setBusy(false);
    }
  }

  async function togglePause() {
    if (!dashboard) return;
    setBusy(true);
    setError(null);
    try {
      await patchAgentPreferences({ paused: !dashboard.paused });
      await load();
    } catch (err) {
      setError(errorMessage(err, "Could not change the agent state."));
    } finally {
      setBusy(false);
    }
  }

  const today = pending.filter((item) => item.run_date === dashboard?.today);
  const shortlist = today.length > 0 ? today : pending;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">SkillRadar Agent</h1>
          <p className="mt-2 max-w-2xl text-muted-foreground">Each day the agent picks jobs that fit your preferences and prepares a CV, cover letter and answers. Nothing is sent. You review, approve and apply yourself on the employer&apos;s page.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy || !dashboard || dashboard.paused || dashboard.manual_runs_left === 0} onClick={() => void runNow()} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60">Run now</button>
          <button type="button" disabled={busy || !dashboard} onClick={() => void togglePause()} className="rounded-lg border px-4 py-2 text-sm font-semibold disabled:opacity-60">{dashboard?.paused ? "Resume agent" : "Pause agent"}</button>
          <Link href="/agent/settings" className="rounded-lg border px-4 py-2 text-sm font-semibold">Settings</Link>
        </div>
      </div>
      {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
      {notice ? <p className="text-sm font-medium text-success">{notice}</p> : null}
      {!dashboard && !error ? <p className="text-sm text-muted-foreground">Loading…</p> : null}
      {dashboard ? (
        <>
          <div className="text-sm text-muted-foreground">
            {dashboard.paused ? <span className="font-semibold text-warning">Paused. </span> : null}
            {!dashboard.enabled ? <span className="font-semibold text-warning">Turned off in settings. </span> : null}
            Manual runs left today: {dashboard.manual_runs_left}. Last shortlist: {dashboard.last_shortlist_on ?? "never"}.
          </div>
          <Card>
            <CardTitle>Today&apos;s shortlist</CardTitle>
            {shortlist.length === 0 ? (
              <p className="mt-3 text-sm text-muted-foreground">Nothing waiting for review. Set your preferences in <Link className="font-semibold text-primary hover:underline" href="/agent/settings">settings</Link>, then choose Run now.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {shortlist.map((item) => (
                  <li key={item.id} className="rounded-lg border p-3">
                    <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
                      <div>
                        <Link href={`/agent/queue/${item.id}`} className="text-lg font-semibold text-primary hover:underline">{item.job.title}</Link>
                        <p className="text-sm text-muted-foreground">{item.job.company_name ?? "Unknown company"}{item.job.city ? ` · ${item.job.city}` : ""}{item.job.work_mode ? ` · ${item.job.work_mode}` : ""}</p>
                        {!item.job.is_open ? <ClosedChip closedAt={item.job.closed_at} /> : null}
                        {typeof item.explanation.why === "string" ? <p className="mt-1 text-sm">{item.explanation.why}</p> : null}
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="rounded-full bg-muted px-3 py-1 text-sm font-semibold" aria-label={`Score ${item.score}`}>{item.score}</span>
                        <Link href={`/agent/queue/${item.id}`} className="rounded-lg border px-3 py-1 text-sm font-semibold">Review</Link>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardTitle>Queue</CardTitle>
              <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
                {Object.entries(dashboard.queue).map(([state, count]) => (
                  <div key={state} className="flex justify-between rounded-lg bg-muted px-3 py-2"><dt className="capitalize">{state}</dt><dd className="font-semibold">{String(count)}</dd></div>
                ))}
              </dl>
            </Card>
            <Card>
              <CardTitle>Application pipeline</CardTitle>
              <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
                {Object.entries(dashboard.pipeline).map(([state, count]) => (
                  <div key={state} className="flex justify-between rounded-lg bg-muted px-3 py-2"><dt className="capitalize">{state}</dt><dd className="font-semibold">{String(count)}</dd></div>
                ))}
              </dl>
            </Card>
          </div>
        </>
      ) : null}
      <Card>
        <CardTitle>Outcomes</CardTitle>
        {outcomes && outcomes.by_role_family.length + outcomes.by_source.length > 0 ? (
          <div className="mt-3 grid gap-6 md:grid-cols-2">
            {([["By role family", outcomes.by_role_family], ["By source", outcomes.by_source]] as const).map(([title, rows]) => (
              <div key={title}>
                <p className="text-sm font-semibold">{title}</p>
                <table className="mt-2 w-full text-left text-sm">
                  <thead><tr className="text-muted-foreground"><th className="py-1 font-medium">Group</th><th className="font-medium">Applied</th><th className="font-medium">Response</th><th className="font-medium">Interview</th></tr></thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr key={row.group} className="border-t">
                        <td className="py-1">{row.group}</td>
                        <td>{row.applied}</td>
                        <td>{percent(row.response_rate)}</td>
                        <td>{percent(row.interview_rate)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
            <p className="text-xs text-muted-foreground md:col-span-2">Rates show only after {outcomes.min_sample} applications in a group.</p>
          </div>
        ) : (
          <p className="mt-3 text-sm text-muted-foreground">Outcome statistics appear after you mark applications as applied.</p>
        )}
      </Card>
      <Card>
        <CardTitle>Recent activity</CardTitle>
        {activity.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No activity yet.</p> : (
          <ul className="mt-3 space-y-1 text-sm">
            {activity.map((row) => (
              <li key={row.id} className="flex justify-between gap-3 border-b py-1 last:border-b-0">
                <span>{activityText(row)}</span>
                <span className="shrink-0 text-xs text-muted-foreground">{new Date(row.created_at).toLocaleString()}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
