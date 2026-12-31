import { relativeTime } from "@/lib/freshness";
/** "Last verified 3 h ago" from a job's last_seen_at. */
export function VerifiedAt({ lastSeenAt }: { lastSeenAt?: string | null }) {
  const when = relativeTime(lastSeenAt);
  if (!when) return null;
  return <span className="text-xs font-normal text-muted-foreground" data-testid="verified-at">Last verified {when}</span>;
}
