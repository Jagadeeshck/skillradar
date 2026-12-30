"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth/auth-provider";
import { Card, CardTitle } from "@/components/ui/card";
import { getRecommendedCompanies, type RecommendedCompanies } from "@/lib/api";
import { clampPercent } from "@skillradar/shared";
/** Job seekers only. Other visitors see nothing, so the public page stays unchanged for them. */
export function RecommendedCompaniesPanel() {
  const auth = useAuth();
  const isSeeker = !auth.loading && auth.role === "job_seeker";
  const [data, setData] = useState<RecommendedCompanies | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    if (!isSeeker) return;
    let alive = true;
    getRecommendedCompanies().then((result) => alive && setData(result)).catch(() => alive && setError(true));
    return () => {
      alive = false;
    };
  }, [isSeeker]);
  if (!isSeeker) return null;
  return (
    <Card>
      <CardTitle>Recommended for you</CardTitle>
      {error ? <p className="mt-3 text-sm text-muted-foreground">Recommendations are unavailable right now.</p> : null}
      {!data && !error ? <p className="mt-3 text-sm text-muted-foreground">Loading…</p> : null}
      {data?.needs_resume ? (
        <p className="mt-3 text-sm">Analyse your resume to get company recommendations. <Link href="/resume" className="font-semibold text-primary hover:underline">Go to Resume</Link></p>
      ) : null}
      {data && !data.needs_resume && data.items.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No companies match your resume yet. Check back after the next job refresh.</p> : null}
      {data && !data.needs_resume && data.items.length > 0 ? (
        <ul className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {data.items.map((company) => (
            <li key={company.id} className="rounded-lg border p-3">
              <div className="flex items-start justify-between gap-2">
                <Link href={`/companies/${company.id}`} className="font-semibold text-primary hover:underline">{company.name}</Link>
                <span className="shrink-0 rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-semibold text-indigo-900">{clampPercent(company.fit_score)}% fit</span>
              </div>
              <p className="text-xs text-muted-foreground">{company.open_jobs} open jobs</p>
              <ul className="mt-2 list-disc space-y-0.5 pl-4 text-sm">
                {company.reasons.map((reason) => <li key={reason}>{reason}</li>)}
              </ul>
              {company.review_data !== "ok" ? <p className="mt-2 text-xs font-medium text-amber-800">Review data is thin{company.review_data === "none" ? " (no reviews yet)" : ""}, so this ranking relies on job data.</p> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </Card>
  );
}
