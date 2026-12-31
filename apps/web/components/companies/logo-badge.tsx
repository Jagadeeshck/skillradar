"use client";
import { useState } from "react";
import { BRAND_FROM, BRAND_TO, initialsFor, logoSrc } from "@/lib/logo";

type Props = {
  name: string;
  logoUrl?: string | null;
  size?: number;
  /** Shows the green "hiring" dot. */
  hiring?: boolean;
  className?: string;
};

/**
 * Round company badge with a thin ring. Shows the cached logo, and switches to coloured initials in the brand
 * gradient when there is no logo or the image fails to load, so it is never an empty circle.
 */
export function LogoBadge({ name, logoUrl, size = 28, hiring = false, className = "" }: Props) {
  const src = logoSrc(logoUrl);
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const showImage = src !== null && failedSrc !== src;
  return (
    <span className={`relative inline-block shrink-0 align-middle ${className}`} style={{ width: size, height: size }} data-testid="logo-badge">
      <span
        className="grid h-full w-full place-items-center overflow-hidden rounded-full ring-1 ring-border"
        style={showImage ? { background: "#ffffff" } : { backgroundImage: `linear-gradient(135deg, ${BRAND_FROM}, ${BRAND_TO})` }}
      >
        {showImage ? (
          // eslint-disable-next-line @next/next/no-img-element -- a small cached PNG from our own API; next/image optimisation is not needed
          <img src={src} alt="" width={size} height={size} loading="lazy" className="h-full w-full object-contain" onError={() => setFailedSrc(src)} />
        ) : (
          <span aria-hidden="true" data-testid="logo-initials" className="font-bold leading-none text-white" style={{ fontSize: Math.max(9, Math.round(size * 0.38)) }}>
            {initialsFor(name)}
          </span>
        )}
      </span>
      {hiring ? <span title="Hiring" className="absolute bottom-0 right-0 rounded-full bg-success ring-2 ring-card motion-safe:animate-pulse-dot" style={{ width: Math.max(7, size * 0.24), height: Math.max(7, size * 0.24) }} data-testid="hiring-dot" /> : null}
    </span>
  );
}
