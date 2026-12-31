import { Pill } from "@/components/ui/pill";
/** Shown for jobs that are no longer open. The card stays; the closed date is shown when known. */
export function ClosedChip({ closedAt }: { closedAt?: string | null }) {
  const date = closedAt ? new Date(closedAt) : null;
  const text = date && Number.isFinite(date.getTime()) ? `Closed ${date.toLocaleDateString("en-GB")}` : "Closed";
  return <Pill tone="danger" data-testid="closed-chip">{text}</Pill>;
}
