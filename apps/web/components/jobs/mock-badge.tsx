import { Pill } from "@/components/ui/pill";

// Shown for jobs that do not come from a real source (mock feeds, watchlist demo data).
export function MockBadge({ origin }: { origin: string | null | undefined }) {
  if (origin !== "mock") return null;
  return <Pill tone="warning" className="mt-1 font-semibold">Mock data</Pill>;
}
