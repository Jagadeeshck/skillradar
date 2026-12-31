import { RadarMotif } from "@/components/brand/radar-motif";
import { cn } from "@/lib/utils";

/** Gradient hero with the radar motif. `children` holds supporting content such as live numbers. */
export function Hero({ eyebrow, title, description, actions, children, className }: { eyebrow?: string; title: React.ReactNode; description?: string; actions?: React.ReactNode; children?: React.ReactNode; className?: string }) {
  return (
    <section className={cn("hero-surface relative overflow-hidden rounded-2xl border bg-card p-6 shadow-card sm:p-10", className)}>
      <div aria-hidden="true" className="pointer-events-none absolute -right-10 -top-10 h-72 w-72 opacity-70 sm:h-96 sm:w-96">
        <RadarMotif />
      </div>
      <div className="relative max-w-2xl">
        {eyebrow ? <p className="text-sm font-semibold text-primary">{eyebrow}</p> : null}
        <h1 className="mt-2 text-hero font-extrabold leading-[1.05] tracking-tight">{title}</h1>
        {description ? <p className="mt-4 max-w-xl text-lg text-muted-foreground">{description}</p> : null}
        {actions ? <div className="mt-6 flex flex-wrap gap-3">{actions}</div> : null}
      </div>
      {children ? <div className="relative mt-8">{children}</div> : null}
    </section>
  );
}

/** Hand-drawn style underline for one headline word. */
export function Scribble({ children }: { children: React.ReactNode }) {
  return (
    <span className="relative inline-block whitespace-nowrap">
      <span className="relative z-10">{children}</span>
      <svg aria-hidden="true" viewBox="0 0 200 12" preserveAspectRatio="none" className="absolute -bottom-1 left-0 h-3 w-full">
        <path d="M2 8 C 40 2, 80 12, 120 5 S 180 4, 198 8" fill="none" stroke="var(--accent)" strokeWidth="4" strokeLinecap="round" />
      </svg>
    </span>
  );
}
