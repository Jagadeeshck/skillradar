"use client";

import Link from "next/link";

import type { Job } from "@/lib/api";
import type { JobSearchResponse } from "@skillradar/shared";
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

const REASONS: Record<string, string> = {
  semantic_unavailable: "Semantic search is not installed on this server.",
  semantic_failed: "Semantic search failed for this query.",
  index_has_no_vectors: "The search index has no vectors yet. Run the reindex.",
  search_unavailable: "The search index is unreachable.",
  filters_only: "Only filters were found in your query.",
};
export function JobsTable({ jobs, searchParams, search = null }: { jobs: Job[]; searchParams: Record<string, string | string[] | undefined>; search?: JobSearchResponse | null }) {
  const hits = new Map((search?.items ?? []).map((hit) => [hit.job.id, hit]));
  const matchTypes = new Map((search?.items ?? []).map((hit) => [hit.job.id, hit.match_type]));
  const parsed = search ? Object.entries(search.parsed_filters).filter(([key, value]) => value && !(Array.isArray(value) && value.length === 0) && key !== "skills" && key !== "role_family") : [];
  return (
    <div className="space-y-4">
      <Card>
        <form
          className="grid gap-3 md:grid-cols-4"
          onSubmit={() => void trackEvent("job.search.filtered", { filters_count: activeFiltersCount(searchParams) }, "/jobs")}
        >
          <input
            className="rounded-lg border px-3 py-2 text-sm md:col-span-4"
            name="q"
            aria-label="Describe the job you want"
            placeholder="Describe the job you want, e.g. remote Kubernetes roles in Berlin paying over 70k"
            defaultValue={fieldValue(searchParams.q)}
          />
          <label className="flex items-center gap-2 text-sm md:col-span-4">
            <input type="checkbox" name="include_demo" value="true" defaultChecked={fieldValue(searchParams.include_demo) === "true"} />
            Include demo jobs (sample and imported postings; real postings only by default)
          </label>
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
      {search?.relaxation_note ? (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900" data-testid="search-relaxed" role="status">
          Relaxed: {(search.relaxed ?? []).map((name) => name.replace("_", " ")).join(", ")}. {search.relaxation_note}
        </div>
      ) : null}
      {search ? (
        <div className="flex flex-wrap items-center gap-2 text-sm" data-testid="search-mode">
          <span className={`rounded-full px-3 py-1 text-xs font-semibold ${search.mode === "hybrid" ? "bg-primary text-primary-foreground" : "bg-muted"}`}>
            {search.mode === "hybrid" ? "Hybrid" : "Keyword only"}
          </span>
          {search.mode === "keyword" && search.reason ? <span className="text-muted-foreground">{REASONS[search.reason] ?? search.reason}</span> : null}
          {parsed.map(([key, value]) => (
            <span key={key} className="rounded-full border px-2 py-1 text-xs">
              {key.replace("_", " ")}: {String(value)}
            </span>
          ))}
          <span className="text-xs text-muted-foreground">Filters in the form below are ignored while a description is set.</span>
        </div>
      ) : null}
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
                  {matchTypes.get(job.id) === "semantic" || matchTypes.get(job.id) === "both" ? (
                    <span className="mt-1 inline-block rounded-full bg-muted px-2 py-0.5 text-xs font-normal">semantic match</span>
                  ) : null}
                  {salaryRangeText({ salary_min_annual: job.salary_min_annual ?? null, salary_max_annual: job.salary_max_annual ?? null, currency: job.currency ?? null }) ? (
                    <div className="text-xs font-normal text-muted-foreground">{salaryRangeText({ salary_min_annual: job.salary_min_annual ?? null, salary_max_annual: job.salary_max_annual ?? null, currency: job.currency ?? null })}</div>
                  ) : hits.get(job.id)?.salary_status === "not_stated" ? (
                    <div className="text-xs font-normal text-muted-foreground">Salary not stated</div>
                  ) : null}
                  <JobLocations locations={hits.get(job.id)?.locations ?? []} currentId={job.id} />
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

function JobLocations({ locations, currentId }: { locations: { job_id: number; city?: string | null; country_code?: string | null }[]; currentId: number }) {
  const others = locations.filter((location) => location.job_id !== currentId);
  if (others.length === 0) return null;
  return (
    <details className="mt-1 text-xs font-normal">
      <summary className="cursor-pointer text-muted-foreground">+{others.length} {others.length === 1 ? "location" : "locations"}</summary>
      <ul className="mt-1 space-y-0.5">
        {others.map((location) => (
          <li key={location.job_id}>
            <Link className="text-primary hover:underline" href={`/jobs/${location.job_id}`}>
              {[location.city, location.country_code].filter(Boolean).join(", ") || `Job ${location.job_id}`}
            </Link>
          </li>
        ))}
      </ul>
    </details>
  );
}
function fieldValue(value: string | string[] | undefined): string {
  return Array.isArray(value) ? value[0] ?? "" : value ?? "";
}

function activeFiltersCount(searchParams: Record<string, string | string[] | undefined>): number {
  return Object.values(searchParams).filter((value) => (Array.isArray(value) ? Boolean(value[0]) : Boolean(value))).length;
}
