"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError } from "@skillradar/shared";
import { BarRow } from "@/components/insights/bars";
import { Card, CardTitle } from "@/components/ui/card";
import { getSkillDemand, type SkillDemandResponse } from "@/lib/api";
import { REGION_OPTIONS } from "@/lib/insights";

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
  const maxCount = Math.max(...(data?.skills ?? []).map((item) => item.count), 1);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Skills in demand for you</h1>
        <p className="mt-2 max-w-3xl text-muted-foreground">
          Demand is counted across the open jobs that best match your latest resume. Skills you already list are marked. Gaps are ranked by how often and how strongly jobs ask for them.
        </p>
      </div>
      <label className="block text-sm">
        <span className="font-medium">Region</span>
        <select value={region} onChange={(event) => setRegion(event.target.value)} className="mt-1 block rounded-lg border bg-white px-3 py-2 text-sm">
          {REGION_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
      </label>
      {error ? <p className="text-sm font-medium text-red-600">{error}</p> : null}
      {noResume ? (
        <Card>
          <p className="text-sm">Upload a resume first so we can compare your skills with the market. <Link className="font-semibold text-primary hover:underline" href="/resume">Go to resume</Link></p>
        </Card>
      ) : null}
      {loading && !error && !noResume ? <p className="text-sm text-muted-foreground">Loading…</p> : null}
      {data && !noResume && !loading ? (
        <>
          <p className="text-sm text-muted-foreground">Based on {data.matched_jobs_count} matching jobs.</p>
          {data.matched_jobs_count === 0 ? (
            <Card><p className="text-sm">No matching jobs yet for this region. Try a wider region, or check back after the next job update.</p></Card>
          ) : (
            <section className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardTitle>Demand</CardTitle>
                <div className="mt-4 space-y-3">
                  {data.skills.map((item) => (
                    <BarRow key={item.skill} label={`${item.skill}${item.user_has ? " (you have this)" : ""}`} value={item.count} max={maxCount} detail={`${item.count} jobs, ${Math.round(item.pct)}%`} />
                  ))}
                </div>
              </Card>
              <Card>
                <CardTitle>Your gaps</CardTitle>
                {data.gap.length === 0 ? <p className="mt-4 text-sm text-muted-foreground">No gaps found. You list every skill these jobs ask for.</p> : (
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
