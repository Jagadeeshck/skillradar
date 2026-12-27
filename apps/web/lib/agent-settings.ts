// Pure helpers for the agent settings form.

export function parseList(value: string): string[] {
  return value
    .split(/[,\n]/)
    .map((part) => part.trim())
    .filter(Boolean);
}

export function formatList(values: string[]): string {
  return values.join(", ");
}

/** "GB: Yes, I can work without sponsorship" per line. Keys are upper-cased country codes. */
export function parseRightToWork(value: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of value.split("\n")) {
    const index = line.indexOf(":");
    if (index < 0) continue;
    const code = line.slice(0, index).trim().toUpperCase();
    const answer = line.slice(index + 1).trim();
    if (/^[A-Z]{2}$/.test(code) && answer) out[code] = answer;
  }
  return out;
}

export function formatRightToWork(value: Record<string, string>): string {
  return Object.entries(value)
    .map(([code, answer]) => `${code}: ${answer}`)
    .join("\n");
}

/** "HH:MM:SS" from the API to the "HH:MM" an <input type="time"> expects. */
export function toTimeInput(value: string | null | undefined): string {
  return value ? value.slice(0, 5) : "";
}

/** Whole seconds left until `expiresAt`, never negative. */
export function secondsLeft(expiresAt: string, now: number = Date.now()): number {
  return Math.max(0, Math.ceil((new Date(expiresAt).getTime() - now) / 1000));
}

export function formatCountdown(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export const NOTIFICATION_KIND_LABELS: Record<string, string> = {
  agent_shortlist_ready: "Daily shortlist is ready",
  followup: "Follow-up reminders",
  interview_prep: "Interview preparation reminders",
  near_miss: "Weekly skill suggestions",
  job_alert_match: "Job alert matches",
};
