"use client";

import { useEffect } from "react";

import { trackEvent } from "@/lib/telemetry";

export function JobViewTracker({ jobId, skillradarScore, skillsCount }: { jobId: number; skillradarScore: number; skillsCount: number }) {
  useEffect(() => {
    void trackEvent("job.viewed", { job_id: jobId, skillradar_score: skillradarScore, skills_count: skillsCount });
  }, [jobId, skillradarScore, skillsCount]);

  return null;
}
