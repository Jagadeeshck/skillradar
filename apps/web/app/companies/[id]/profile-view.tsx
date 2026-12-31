"use client";
import type { CompanyProfile, CompanyReviews, Job } from "@/lib/api";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MockBadge } from "@/components/jobs/mock-badge";
import { LogoBadge } from "@/components/companies/logo-badge";
import { Pill } from "@/components/ui/pill";
import { Card, CardTitle } from "@/components/ui/card";
import { BarRow } from "@/components/insights/bars";
import { COUNTRY_NAMES, sharePercent } from "@/lib/companies";
import { formatMoney } from "@/lib/insights";
import { ReviewsSection } from "./reviews-section";
const REVIEW_MIN = 5;
type Fact = Record<string, unknown>;
function asFact(value: unknown): Fact | null {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Fact) : null;
}
function pct(value: unknown): string {
  return typeof value === "number" ? `${value.toFixed(1)}%` : "n/a";
}
export function CompanyProfileView({ profile, reviews, openRoles }: { profile: CompanyProfile; reviews: CompanyReviews | null; openRoles: Job[] }) {
  const maxRole = Math.max(1, ...profile.roles.map((role) => role.count));
  const maxSkill = Math.max(1, ...profile.top_skills.map((skill) => skill.count));
  const maxLocation = Math.max(1, ...profile.locations.map((location) => location.count));
  const remote = profile.work_mode_share.remote ?? 0;
  const permanent = profile.employment_mix.permanent ?? 0;
  const contract = (profile.employment_mix.contract ?? 0) + (profile.employment_mix.freelance ?? 0);
  const payGap = asFact(profile.facts.gender_pay_gap);
  const house = asFact(profile.facts.companies_house);
  const trend = profile.hiring_trend.map((point) => ({ week: point.week_start.slice(5), jobs: point.new_jobs }));
  const hasTrend = trend.some((point) => point.jobs > 0);
  const salary = profile.salary[0];
  const countries = Array.from(new Set(profile.locations.map((location) => location.country_code).filter((code): code is string => Boolean(code))));
  return (
    <div className="space-y-6">
      <header className="hero-surface rounded-2xl border p-6">
        <div className="flex items-center gap-4">
          <LogoBadge name={profile.name} logoUrl={profile.logo_url} size={56} hiring={profile.open_jobs > 0} />
          <h1 className="text-3xl font-bold tracking-tight">{profile.name}</h1>
        </div>
        <MockBadge origin={profile.origin === "live" ? undefined : "mock"} />
        <p className="mt-2 text-muted-foreground">
          {[profile.industry, profile.hq_country, profile.company_size].filter(Boolean).join(" · ") || "Profile built from the company's open jobs"}
          {profile.website ? <> · <a className="font-semibold text-primary hover:underline" href={profile.website} target="_blank" rel="noopener noreferrer">Website</a></> : null}
        </p>
      </header>
      <section aria-label="Key facts" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card variant="glow"><CardTitle>Open roles</CardTitle><p className="tabular mt-2 text-2xl font-bold">{profile.open_jobs}</p></Card>
        <Card><CardTitle>Remote share</CardTitle><p className="mt-2 text-2xl font-bold">{sharePercent(remote)}</p></Card>
        <Card>
          <CardTitle>Salary</CardTitle>
          {salary ? (
            <>
              <p className="mt-2 text-2xl font-bold">{formatMoney(salary.median, salary.currency)}</p>
              <p className="text-xs text-muted-foreground">median, range {formatMoney(salary.min, salary.currency)} to {formatMoney(salary.max, salary.currency)}, from {salary.sample_size} jobs</p>
            </>
          ) : <p className="mt-2 text-sm text-muted-foreground">Not enough jobs with pay data.</p>}
        </Card>
        <Card><CardTitle>Countries</CardTitle><p className="mt-2 text-sm font-semibold">{countries.map((code) => COUNTRY_NAMES[code] ?? code).join(", ") || "n/a"}</p></Card>
      </section>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardTitle>Role mix</CardTitle>
          <div className="mt-4 space-y-3">{profile.roles.length ? profile.roles.map((role) => <BarRow key={role.name} label={role.name} value={role.count} max={maxRole} detail={String(role.count)} />) : <p className="text-sm text-muted-foreground">No classified roles yet.</p>}</div>
        </Card>
        <Card>
          <CardTitle>Top skills</CardTitle>
          <div className="mt-4 space-y-3">{profile.top_skills.length ? profile.top_skills.map((skill) => <BarRow key={skill.name} label={skill.name} value={skill.count} max={maxSkill} detail={String(skill.count)} />) : <p className="text-sm text-muted-foreground">No skills extracted yet.</p>}</div>
        </Card>
        <Card>
          <CardTitle>Locations</CardTitle>
          <div className="mt-4 space-y-3">{profile.locations.length ? profile.locations.map((location) => <BarRow key={`${location.country_code}:${location.city}`} label={`${location.city}${location.country_code ? `, ${location.country_code}` : ""}`} value={location.count} max={maxLocation} detail={String(location.count)} />) : <p className="text-sm text-muted-foreground">No locations known.</p>}</div>
        </Card>
        <Card>
          <CardTitle>Contract and permanent</CardTitle>
          <p className="mt-4 text-sm">{permanent} permanent, {contract} contract or freelance of {profile.open_jobs} open roles.</p>
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            {Object.entries(profile.work_mode_share).map(([mode, share]) => <Pill key={mode}>{mode} {sharePercent(share)}</Pill>)}
          </div>
        </Card>
      </div>
      <Card>
        <CardTitle>New jobs per week (last 12 weeks)</CardTitle>
        {hasTrend ? (
          <div className="mt-4 h-56" role="img" aria-label={`New jobs per week: ${trend.map((point) => `${point.week} ${point.jobs}`).join(", ")}`}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--muted)" />
                <XAxis dataKey="week" tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} width={28} />
                <Tooltip contentStyle={{ background: "var(--card)", border: "1px solid var(--border)", borderRadius: 8, color: "var(--card-foreground)" }} cursor={{ fill: "var(--muted)" }} />
                <Bar dataKey="jobs" fill="var(--chart-1)" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : <p className="mt-3 text-sm text-muted-foreground">No new jobs seen in the last 12 weeks.</p>}
      </Card>
      <Card>
        <CardTitle>Benefits found in job descriptions</CardTitle>
        {profile.benefits.length ? (
          <ul className="mt-4 grid gap-2 sm:grid-cols-2">
            {profile.benefits.map((benefit) => (
              <li key={benefit.key} className="rounded-lg border p-3 text-sm">
                <p className="font-semibold">{benefit.label}</p>
                <p className="text-xs text-muted-foreground">Mentioned in {benefit.jobs} {benefit.jobs === 1 ? "job" : "jobs"} ({sharePercent(benefit.share)}). Example: “{benefit.evidence}”</p>
              </li>
            ))}
          </ul>
        ) : <p className="mt-3 text-sm text-muted-foreground">No benefits stated in the current job descriptions.</p>}
      </Card>
      {payGap || house ? (
        <Card>
          <CardTitle>HR facts</CardTitle>
          {payGap ? (
            <div className="mt-4 text-sm">
              <p className="font-semibold">Gender pay gap{typeof payGap.reporting_year === "number" ? ` (${payGap.reporting_year})` : ""}</p>
              <p>Mean hourly {pct(payGap.mean_hourly_percent)}, median hourly {pct(payGap.median_hourly_percent)}, median bonus {pct(payGap.median_bonus_percent)}. A positive figure means women are paid less.</p>
              <p className="text-xs text-muted-foreground">Source: {String(payGap.source ?? "UK Government gender pay gap service, Open Government Licence v3.0")}</p>
            </div>
          ) : null}
          {house ? (
            <div className="mt-4 text-sm">
              <p className="font-semibold">Companies House</p>
              <p>Status: {String(house.status ?? "n/a")}{house.incorporated ? `, incorporated ${String(house.incorporated)}` : ""}.</p>
              <p className="text-xs text-muted-foreground">Source: Companies House public data, contains public sector information under the Open Government Licence v3.0.</p>
            </div>
          ) : null}
        </Card>
      ) : null}
      <Card>
        <CardTitle>Open roles</CardTitle>
        {openRoles.length ? (
          <ul className="mt-4 divide-y text-sm">
            {openRoles.map((job) => (
              <li key={job.id} className="flex justify-between gap-3 py-2">
                <Link href={`/jobs/${job.id}`} className="font-medium text-primary hover:underline">{job.title}</Link>
                <span className="shrink-0 text-muted-foreground">{[job.city, job.country].filter(Boolean).join(", ")}</span>
              </li>
            ))}
          </ul>
        ) : <p className="mt-3 text-sm text-muted-foreground">No open roles could be listed.</p>}
        <p className="mt-3 text-sm"><Link href={`/jobs?company=${encodeURIComponent(profile.name)}`} className="font-semibold text-primary hover:underline">See all jobs at {profile.name}</Link></p>
      </Card>
      <ReviewsSection companyId={profile.id} summary={profile.reviews} reviews={reviews} minCount={REVIEW_MIN} />
    </div>
  );
}
