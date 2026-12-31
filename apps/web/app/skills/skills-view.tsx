"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, formatPercent } from "@skillradar/shared";
import { RankBars } from "@/components/charts/rank-bars";
import { Card, CardTitle } from "@/components/ui/card";
import { getSkillDemand, type SkillDemandResponse } from "@/lib/api";
import { REGION_OPTIONS } from "@/lib/insights";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

export function SkillsView() {
  const [region, setRegion] = useState("all");
  const [data, setData] = useState<SkillDemandResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [noResume, setNoResume] = useState(false);
  const [loadedRegion, setLoadedRegion] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getSkillDemand({ region }).then(
      (result) => {
        if (cancelled) return;
        setData(result);
        setError(null);
        setNoResume(false);
        setLoadedRegion(region);
      },
      (err: unknown) => {
        if (cancelled) return;
        setLoadedRegion(region);
        if (err instanceof ApiError && err.status === 404) setNoResume(true);
        else setError("Could not load skill demand.");
      },
    );
    return () => {
      cancelled = true;
    };
  }, [region]);

  const loading = loadedRegion !== region;

  return (
    <div className="space-y-6">
      <PageHeader title="Skills in demand for you" description="Demand is counted across the open jobs that best match your latest resume. Skills you already list are marked. Gaps are ranked by how often and how strongly jobs ask for them." />
      <label className="block text-sm">
        <span className="font-medium">Region</span>
        <select value={region} onChange={(event) => setRegion(event.target.value)} className="mt-1 block rounded-lg border bg-card px-3 py-2 text-sm">
          {REGION_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
      </label>
      {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
      {noResume ? (
        <EmptyState title="Upload a resume first" description="We compare your skills with the market once there is a resume to read." action={<Link className="font-semibold text-primary hover:underline" href="/resume">Go to resume</Link>} />
      ) : null}
      {loading && !error && !noResume ? <div role="status" aria-label="Loading skills" className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-56" /><Skeleton className="h-56" /></div> : null}
      {data && !noResume && !loading ? (
        <>
          <p className="text-sm text-muted-foreground">Based on {data.matched_jobs_count} matching jobs.</p>
          {data.matched_jobs_count === 0 ? (
            <EmptyState title="No matching jobs yet for this region" description="Try a wider region, or check back after the next job update." />
          ) : (
            <section className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardTitle>Demand</CardTitle>
                <RankBars
                  className="mt-4"
                  label="Skills in demand"
                  valueLabel="Jobs"
                  items={data.skills.map((item) => ({ label: `${item.skill}${item.user_has ? " (you have this)" : ""}`, value: item.count, detail: `${item.count} jobs, ${formatPercent(item.pct)}` }))}
                />
              </Card>
              <Card>
                <CardTitle>Your gaps</CardTitle>
                {data.gap.length === 0 ? <EmptyState className="mt-4" title="No gaps found" description="You list every skill these jobs ask for." /> : (
                  <ul className="mt-4 space-y-2">
                    {data.gap.map((item) => (
                      <li key={item.skill} className="flex justify-between rounded-lg bg-muted px-3 py-2 text-sm">
                        <span className="font-medium">{item.skill}</span>
                        <span className="text-muted-foreground">{item.count} jobs, {item.required_count} required</span>
                      </li>
                    ))}
                  </ul>
                )}
                <Link href="/study-plans" className="mt-4 inline-flex rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground">Create a study plan</Link>
              </Card>
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}
