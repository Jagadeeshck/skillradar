import { Clock } from "lucide-react";
import type { JobFreshnessResponse } from "@/lib/api";
import { relativeTime } from "@/lib/freshness";
import { Pill } from "@/components/ui/pill";
const STATE_TEXT = { fresh: "fresh", stale: "stale", failing: "failing" } as const;
/** "Updated 3 h ago" with a per-provider state tooltip. Renders nothing when freshness is unknown. */
export function FreshnessBadge({ freshness, now }: { freshness: JobFreshnessResponse | null; now?: Date }) {
  const when = relativeTime(freshness?.last_successful_ingestion_at, now);
  if (!freshness || !when) return null;
  const providers = freshness.providers;
  const tone = providers.some((p) => p.state === "failing") ? "danger" : providers.some((p) => p.state === "stale") ? "warning" : "success";
  const detail = providers.map((p) => `${p.provider}: ${STATE_TEXT[p.state]}`).join(", ");
  return (
    <span data-testid="freshness-badge" title={detail || undefined} className="inline-flex">
      <Pill tone={tone}>
        <Clock className="h-3 w-3" aria-hidden="true" />
        Updated {when}
      </Pill>
      {detail ? <span className="sr-only">Sources: {detail}</span> : null}
    </span>
  );
}
