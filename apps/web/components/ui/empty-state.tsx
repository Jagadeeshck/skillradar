import { cn } from "@/lib/utils";

function Illustration() {
  return (
    <svg viewBox="0 0 120 120" aria-hidden="true" focusable="false" className="h-24 w-24">
      <defs>
        <linearGradient id="empty-grad" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="var(--primary)" />
          <stop offset="1" stopColor="var(--accent)" />
        </linearGradient>
      </defs>
      <g fill="none" stroke="url(#empty-grad)" strokeWidth="2" strokeLinecap="round">
        <circle cx="60" cy="60" r="48" strokeOpacity="0.4" strokeDasharray="3 6" />
        <circle cx="60" cy="60" r="30" strokeOpacity="0.7" />
        <path d="M60 60 L96 40" />
      </g>
      <circle cx="60" cy="60" r="4" fill="var(--primary)" />
      <circle cx="96" cy="40" r="4" fill="var(--accent)" />
    </svg>
  );
}

/** Empty or unavailable block with an abstract radar illustration, a title, an explanation and an optional action. */
export function EmptyState({ title, description, action, className }: { title: string; description?: string; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center gap-2 rounded-xl border border-dashed px-6 py-8 text-center", className)}>
      <Illustration />
      <p className="text-base font-semibold">{title}</p>
      {description ? <p className="max-w-md text-sm text-muted-foreground">{description}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
