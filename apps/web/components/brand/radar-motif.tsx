import { cn } from "@/lib/utils";

/** Decorative radar: rings, crosshair, blips and a rotating sweep. The sweep is static under prefers-reduced-motion. */
export function RadarMotif({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 200 200" aria-hidden="true" focusable="false" className={cn("h-full w-full", className)}>
      <defs>
        <linearGradient id="radar-stroke" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="var(--primary)" />
          <stop offset="1" stopColor="var(--accent)" />
        </linearGradient>
        <linearGradient id="radar-sweep" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="var(--accent)" stopOpacity="0" />
          <stop offset="1" stopColor="var(--accent)" stopOpacity="0.45" />
        </linearGradient>
      </defs>
      <g fill="none" stroke="url(#radar-stroke)" strokeOpacity="0.55" strokeWidth="1">
        <circle cx="100" cy="100" r="92" />
        <circle cx="100" cy="100" r="64" />
        <circle cx="100" cy="100" r="36" />
        <path d="M100 8v184M8 100h184" strokeOpacity="0.3" />
      </g>
      <g className="origin-center animate-sweep motion-reduce:animate-none" style={{ transformOrigin: "100px 100px" }}>
        <path d="M100 100 L192 100 A92 92 0 0 0 160 35 Z" fill="url(#radar-sweep)" />
        <path d="M100 100 L192 100" stroke="var(--accent)" strokeWidth="1.5" />
      </g>
      <g fill="var(--success)">
        <circle cx="140" cy="62" r="3.5" className="animate-pulse-dot" style={{ transformOrigin: "140px 62px" }} />
        <circle cx="62" cy="128" r="3" className="animate-pulse-dot" style={{ transformOrigin: "62px 128px", animationDelay: "0.6s" }} />
        <circle cx="118" cy="148" r="2.5" className="animate-pulse-dot" style={{ transformOrigin: "118px 148px", animationDelay: "1.2s" }} />
      </g>
      <circle cx="100" cy="100" r="4" fill="var(--primary)" />
    </svg>
  );
}
