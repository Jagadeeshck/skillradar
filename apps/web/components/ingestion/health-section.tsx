"use client";
import { useEffect, useState } from "react";
import { Pill } from "@/components/ui/pill";
import { approveDiscoveredBoard, getIngestionHealth, listDiscoveredBoards, rejectDiscoveredBoard, type DiscoveredBoardRead, type IngestionHealthResponse } from "@/lib/api";
import { relativeTime } from "@/lib/freshness";
const STALE_HOURS = 48;
function boardTone(board: IngestionHealthResponse["boards"][number], now: Date): "danger" | "warning" | "success" | "neutral" {
  if (!board.enabled) return "neutral";
  if (board.consecutive_failures > 0 || board.last_status === "failed") return "danger";
  const last = board.last_complete_at ? new Date(board.last_complete_at).getTime() : NaN;
  if (!Number.isFinite(last) || now.getTime() - last > STALE_HOURS * 3600_000) return "warning";
  return "success";
}
const TONE_LABEL = { danger: "failing", warning: "stale", success: "ok", neutral: "disabled" } as const;
export function IngestionHealthSection({ now }: { now?: Date }) {
  const [health, setHealth] = useState<IngestionHealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    getIngestionHealth().then(setHealth, (err) => setError(err instanceof Error ? err.message : "Could not load ingestion health."));
  }, []);
  const clock = now ?? new Date();
  return (
    <section className="space-y-4" aria-label="Ingestion health">
      <h2 className="text-lg font-semibold">Ingestion health</h2>
      {error ? <p role="alert" className="text-sm font-medium text-danger">{error}</p> : null}
      {!health && !error ? <p className="text-sm text-muted-foreground">Loading…</p> : null}
      {health ? (
        <>
          <dl className="grid gap-3 sm:grid-cols-4">
            {[
              ["Open jobs", health.jobs.open],
              ["Closed jobs", health.jobs.closed],
              ["Closed in 24 h", health.jobs.closed_24h],
              ["Closed in 7 days", health.jobs.closed_7d],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl border bg-card p-4 shadow-sm">
                <dd className="tabular text-2xl font-bold">{Number(value).toLocaleString("en-GB")}</dd>
                <dt className="text-sm text-muted-foreground">{label}</dt>
              </div>
            ))}
          </dl>
          {health.index.elasticsearch_open != null && health.index.elasticsearch_open !== health.index.postgres_open ? (
            <p role="alert" data-testid="index-mismatch" className="rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-sm text-warning">
              Search index mismatch: Elasticsearch has {health.index.elasticsearch_open} open jobs, Postgres has {health.index.postgres_open}. Run the reindex.
            </p>
          ) : null}
          <p data-testid="catchup" className="text-sm text-muted-foreground">
            Schedule {health.catchup.schedule_enabled ? "on" : "off"}. Last finished pass: {relativeTime(health.catchup.last_finished_at, clock) ?? "never"}.{" "}
            {health.catchup.needed ? `A catch-up run is due (more than ${health.catchup.threshold_hours} h since the last pass).` : "No catch-up needed."}
          </p>
          <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
            <table className="min-w-full divide-y text-sm">
              <caption className="px-5 py-3 text-left font-semibold">Recent batches</caption>
              <thead className="bg-muted text-left text-xs uppercase tracking-wide text-muted-foreground">
                <tr><th className="px-5 py-3">Started</th><th className="px-5 py-3">Trigger</th><th className="px-5 py-3">Status</th><th className="px-5 py-3">Boards ok/total</th><th className="px-5 py-3">Closed</th><th className="px-5 py-3">Reopened</th></tr>
              </thead>
              <tbody className="divide-y">
                {health.batches.map((batch) => (
                  <tr key={batch.id}>
                    <td className="px-5 py-3">{relativeTime(batch.started_at, clock) ?? "—"}</td>
                    <td className="px-5 py-3">{batch.trigger}</td>
                    <td className="px-5 py-3">{batch.status}</td>
                    <td className="px-5 py-3">{batch.boards_ok}/{batch.boards_total}</td>
                    <td className="px-5 py-3">{batch.jobs_closed}</td>
                    <td className="px-5 py-3">{batch.jobs_reopened}</td>
                  </tr>
                ))}
                {health.batches.length === 0 ? <tr><td colSpan={6} className="px-5 py-6 text-center text-muted-foreground">No scheduled passes yet.</td></tr> : null}
              </tbody>
            </table>
          </div>
          <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
            <table className="min-w-full divide-y text-sm" data-testid="board-table">
              <caption className="px-5 py-3 text-left font-semibold">Boards</caption>
              <thead className="bg-muted text-left text-xs uppercase tracking-wide text-muted-foreground">
                <tr><th className="px-5 py-3">Company</th><th className="px-5 py-3">Provider</th><th className="px-5 py-3">State</th><th className="px-5 py-3">Jobs</th><th className="px-5 py-3">Last complete</th><th className="px-5 py-3">Note</th></tr>
              </thead>
              <tbody className="divide-y">
                {health.boards.map((board) => {
                  const tone = boardTone(board, clock);
                  return (
                    <tr key={board.id}>
                      <td className="px-5 py-3 font-medium">{board.company_name}</td>
                      <td className="px-5 py-3">{board.provider}</td>
                      <td className="px-5 py-3"><Pill tone={tone}>{TONE_LABEL[tone]}</Pill></td>
                      <td className="px-5 py-3">{board.last_job_count ?? "—"}</td>
                      <td className="px-5 py-3">{relativeTime(board.last_complete_at, clock) ?? "never"}</td>
                      <td className="px-5 py-3 text-muted-foreground">{board.skipped_reason ? board.skipped_reason.replaceAll("_", " ") : board.consecutive_failures > 0 ? `${board.consecutive_failures} failures in a row` : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </section>
  );
}
export function DiscoveredBoardsSection() {
  const [boards, setBoards] = useState<DiscoveredBoardRead[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  useEffect(() => {
    listDiscoveredBoards().then(setBoards, (err) => setMessage(err instanceof Error ? err.message : "Could not load discovered boards."));
  }, []);
  async function decide(board: DiscoveredBoardRead, action: "approve" | "reject") {
    setMessage(null);
    try {
      await (action === "approve" ? approveDiscoveredBoard(board.id) : rejectDiscoveredBoard(board.id));
      setBoards((current) => (current ?? []).filter((row) => row.id !== board.id));
    } catch (err) {
      setMessage(err instanceof Error ? err.message : `Could not ${action} this board.`);
    }
  }
  return (
    <section className="space-y-3" aria-label="Discovered boards">
      <h2 className="text-lg font-semibold">Discovered boards</h2>
      <p className="text-sm text-muted-foreground">Public job boards found by web discovery. Approving enables normal polite ingestion for the board.</p>
      {message ? <p role="alert" className="text-sm font-medium text-danger">{message}</p> : null}
      <ul className="divide-y rounded-xl border bg-card shadow-sm">
        {(boards ?? []).map((board) => (
          <li key={board.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
            <span><span className="font-medium">{board.company_name}</span> <span className="text-sm text-muted-foreground">{board.provider} / {board.board_id}</span></span>
            <span className="flex gap-2">
              <button type="button" onClick={() => void decide(board, "approve")} className="rounded-lg bg-primary px-3 py-1 text-sm font-semibold text-primary-foreground">Approve</button>
              <button type="button" onClick={() => void decide(board, "reject")} className="rounded-lg border px-3 py-1 text-sm font-medium text-danger">Reject</button>
            </span>
          </li>
        ))}
        {boards && boards.length === 0 ? <li className="px-5 py-6 text-center text-sm text-muted-foreground">No boards waiting for review.</li> : null}
      </ul>
    </section>
  );
}
