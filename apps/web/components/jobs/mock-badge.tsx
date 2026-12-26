// Shown for jobs that do not come from a real source (mock feeds, watchlist demo data).
export function MockBadge({ origin }: { origin: string | null | undefined }) {
  if (origin !== "mock") return null;
  return <span className="mt-1 inline-block rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">Mock data</span>;
}
