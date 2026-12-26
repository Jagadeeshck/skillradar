"use client";

import Link from "next/link";

import type { Job } from "@/lib/api";
import { trackEvent } from "@/lib/telemetry";
import { Card } from "@/components/ui/card";
import { MockBadge } from "@/components/jobs/mock-badge";
import { salaryRangeText } from "@/lib/insights";

const filters = [
  { name: "keyword", label: "Keyword" },
  { name: "city", label: "City" },
  { name: "country", label: "Country" },
  { name: "skill", label: "Skill" },
  { name: "role_family", label: "Role family" },
  { name: "remote_policy", label: "Remote policy" },
  { name: "company", label: "Company" },
  { name: "min_skillradar_score", label: "Min score" },
];

export function JobsTable({ jobs, searchParams }: { jobs: Job[]; searchParams: Record<string, string | string[] | undefined> }) {
  return (
    <div className="space-y-4">
      <Card>
        <form
          className="grid gap-3 md:grid-cols-4"
          onSubmit={() => void trackEvent("job.search.filtered", { filters_count: activeFiltersCount(searchParams) }, "/jobs")}
        >
          {filters.map((filter) => (
            <input
              key={filter.name}
              className="rounded-lg border px-3 py-2 text-sm"
              name={filter.name}
              placeholder={filter.label}
              defaultValue={fieldValue(searchParams[filter.name])}
            />
          ))}
          <button className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground" type="submit">
            Apply filters
          </button>
          <Link className="rounded-lg border px-4 py-2 text-center text-sm font-semibold" href="/jobs">
            Clear
          </Link>
        </form>
      </Card>
      <Card className="overflow-hidden p-0">
        <table className="w-full text-left text-sm">
          <thead className="bg-muted text-muted-foreground">
            <tr>
              <th className="p-4">Role</th>
              <th>Company</th>
              <th>Location</th>
              <th>Role family</th>
              <th>Skills</th>
              <th className="pr-4 text-right">SkillRadar</th>
            </tr>
          </thead>
          <tbody>
            {jobs.map((job) => (
              <tr key={job.id} className="border-t align-top">
                <td className="p-4 font-medium">
                  <Link
                    href={`/jobs/${job.id}`}
                    className="text-primary hover:underline"
                    onClick={() =>
                      void trackEvent("job.viewed", {
                        job_id: job.id,
                        skillradar_score: job.skillradar_score,
                        skills_count: (job.skills ?? []).length,
                      })
                    }
                  >
                    {job.title}
                  </Link>
                  <div className="text-xs text-muted-foreground">
                    {[job.work_mode && job.work_mode !== "unknown" ? job.work_mode : (job.remote_policy ?? "Policy not listed"), job.region ? job.region.toUpperCase() : null].filter(Boolean).join(" · ")}
                  </div>
                  <MockBadge origin={job.data_origin} />
                  {salaryRangeText({ salary_min_annual: job.salary_min_annual ?? null, salary_max_annual: job.salary_max_annual ?? null, currency: job.currency ?? null }) ? (
                    <div className="text-xs font-normal text-muted-foreground">{salaryRangeText({ salary_min_annual: job.salary_min_annual ?? null, salary_max_annual: job.salary_max_annual ?? null, currency: job.currency ?? null })}</div>
                  ) : null}
                </td>
                <td>{job.company?.name ?? "Unknown"}</td>
                <td>{[job.city, job.country].filter(Boolean).join(", ") || "Not listed"}</td>
                <td>{job.role_family ?? "Unclassified"}</td>
                <td className="max-w-xs">
                  <div className="flex flex-wrap gap-1 py-3">
                    {(job.skills ?? []).slice(0, 5).map((jobSkill) => (
                      <span key={jobSkill.id} className="rounded-full bg-muted px-2 py-1 text-xs">
                        {jobSkill.skill.name}
                      </span>
                    ))}
                  </div>
                </td>
                <td className="pr-4 text-right font-semibold">{job.skillradar_score}%</td>
              </tr>
            ))}
            {jobs.length === 0 ? (
              <tr>
                <td className="p-6 text-center text-muted-foreground" colSpan={6}>
                  No jobs match those filters. Try running `make seed` or clearing your filters.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

function fieldValue(value: string | string[] | undefined): string {
  return Array.isArray(value) ? value[0] ?? "" : value ?? "";
}

function activeFiltersCount(searchParams: Record<string, string | string[] | undefined>): number {
  return Object.values(searchParams).filter((value) => (Array.isArray(value) ? Boolean(value[0]) : Boolean(value))).length;
}
