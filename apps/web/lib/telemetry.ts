import { getBrowserAccessToken } from "@/lib/supabase/client";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const SESSION_KEY = "skillradar.anonymous_session_id";

export type TelemetryEventName =
  | "page.view"
  | "jobs.search"
  | "job.viewed"
  | "resume.upload.started"
  | "resume.upload.completed"
  | "resume.upload.failed"
  | "recommendations.viewed"
  | "source.created"
  | "ingestion.run.started"
  | "ingestion.run.completed"
  | "ingestion.run.failed"
  | "job.search.filtered"
  | "job.apply.clicked"
  | "recommendation.clicked"
  | "resume.analysis.viewed";

type SafeAttributes = Record<string, string | number | boolean | null | string[] | number[]>;

export function getAnonymousSessionId(): string {
  if (typeof window === "undefined") return "server-session";
  const existing = window.localStorage.getItem(SESSION_KEY);
  if (existing) return existing;
  const generated = crypto.randomUUID();
  window.localStorage.setItem(SESSION_KEY, generated);
  return generated;
}

export function fileSizeBucket(bytes: number): string {
  if (bytes < 100_000) return "lt_100kb";
  if (bytes < 500_000) return "100kb_500kb";
  if (bytes < 1_000_000) return "500kb_1mb";
  if (bytes < 5_000_000) return "1mb_5mb";
  return "gte_5mb";
}

export async function trackEvent(eventName: TelemetryEventName, attributes: SafeAttributes = {}, page?: string): Promise<void> {
  if (typeof window === "undefined") return;
  const safeAttributes = sanitizeAttributes(attributes);
  try {
    // The endpoint needs a registered user: skip silently when signed out.
    const token = await getBrowserAccessToken();
    if (!token) return;
    await fetch(`${API_URL}/telemetry/events`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({
        event_name: eventName,
        timestamp: new Date().toISOString(),
        session_id: getAnonymousSessionId(),
        page: page ?? window.location.pathname,
        attributes: safeAttributes,
      }),
      keepalive: true,
    });
  } catch {
    // Telemetry is best-effort and must never interrupt the user workflow.
  }
}

function sanitizeAttributes(attributes: SafeAttributes): SafeAttributes {
  const blocked = ["email", "name", "resume", "text", "content", "token", "secret", "password"];
  return Object.fromEntries(
    Object.entries(attributes).filter(([key]) => !blocked.some((blockedToken) => key.toLowerCase().includes(blockedToken))),
  );
}
