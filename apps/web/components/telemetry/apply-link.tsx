"use client";

import { trackEvent } from "@/lib/telemetry";

export function ApplyLink({ href, jobId }: { href: string; jobId: number }) {
  return (
    <a
      className="mt-3 block break-words text-sm font-medium text-primary hover:underline"
      href={href}
      onClick={() => void trackEvent("job.apply.clicked", { job_id: jobId })}
    >
      {href}
    </a>
  );
}
