import { cn } from "@/lib/utils";

/** Loading placeholder with a shimmer. Decorative: hidden from assistive tech. */
export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-shimmer rounded-lg bg-[length:200%_100%] bg-[linear-gradient(90deg,var(--muted)_25%,var(--card)_50%,var(--muted)_75%)]", className)}
    />
  );
}
