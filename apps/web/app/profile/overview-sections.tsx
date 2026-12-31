"use client";
import Link from "next/link";
import { useCallback, useState } from "react";
import { Card, CardTitle } from "@/components/ui/card";
import { StatCard } from "@/components/ui/stat-card";
import type { ProfileOverview, ResumeList } from "@/lib/api";
import { clampPercent, formatFractionPercent, fractionToPercent } from "@skillradar/shared";
import { CareerRoles } from "./career-roles";
import { ResumesPanel } from "./resumes-panel";
import { ScoreCards } from "./score-cards";
// Chip colours follow the skill graph palette: emerald strong, amber partial, rose missing.
const CHIP = {
  strong: "bg-success/10 text-success ring-success/30",
  partial: "bg-warning/10 text-warning ring-warning/30",
  missing: "bg-danger/10 text-danger ring-danger/30",
} as const;
export function initials(name: string | null | undefined, email: string | null | undefined): string {
  const source = (name ?? "").trim() || (email ?? "").split("@")[0] || "?";
  const parts = source.split(/[\s._-]+/).filter(Boolean);
  return (parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : source.slice(0, 2)).toUpperCase();
}
function Chip({ kind, children }: { kind: keyof typeof CHIP; children: React.ReactNode }) {
  return <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${CHIP[kind]}`}>{children}</span>;
}
function Ring({ percent }: { percent: number }) {
  const radius = 26;
  const circumference = 2 * Math.PI * radius;
  return (
    <div className="relative h-16 w-16 shrink-0" role="img" aria-label={`Profile ${percent}% complete`}>
      <svg viewBox="0 0 64 64" className="h-16 w-16 -rotate-90">
        <circle cx="32" cy="32" r={radius} fill="none" stroke="var(--muted)" strokeWidth="6" />
        <circle cx="32" cy="32" r={radius} fill="none" stroke="var(--chart-1)" strokeWidth="6" strokeLinecap="round" strokeDasharray={circumference} strokeDashoffset={circumference * (1 - percent / 100)} />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-sm font-semibold">{percent}%</span>
    </div>
  );
}
function Header({ data }: { data: ProfileOverview }) {
  const { account } = data;
  return (
    <Card className="flex items-center gap-4">
      <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-primary text-lg font-semibold text-primary-foreground" aria-hidden="true">{initials(account.display_name, account.email)}</div>
      <div className="min-w-0 flex-1">
        <h2 className="truncate text-xl font-semibold">{account.display_name ?? "Your profile"}</h2>
        <p className="truncate text-sm text-muted-foreground">{account.email ?? "No email"} · Job seeker · Member since {new Date(account.joined).toLocaleDateString()}</p>
        {data.resume?.last_analysed ? <p className="text-xs text-muted-foreground">Resume analysed {new Date(data.resume.last_analysed).toLocaleDateString()}</p> : null}
      </div>
      <Ring percent={data.completeness} />
    </Card>
  );
}
function Summary({ data }: { data: ProfileOverview }) {
  const resume = data.resume;
  if (!resume) return null;
  const score = (value: number | null | undefined) => (value == null ? "Not scored" : `${clampPercent(value)} / 100`);
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <StatCard title="Profile completeness" value={`${clampPercent(data.completeness)}%`} />
      <StatCard title="Resume score" value={score(resume.resume_score)} detail="Estimate" />
      <StatCard title="ATS readiness" value={score(resume.ats_score)} detail="Estimate" />
      <StatCard title="Strong skills" value={String(resume.strong_skills.length)} detail={`${resume.partial_skills.length} partial`} />
    </div>
  );
}
function Onboarding({ data }: { data: ProfileOverview }) {
  return (
    <Card variant="glow" className="border-primary/30 bg-primary/10">
      <h2 className="text-lg font-semibold">Build your profile from your resume</h2>
      <p className="mt-1 text-sm">Upload your resume below and SkillRadar will generate your skills, scores, recommended jobs, learning plan and career paths. Nothing is shown until you do.</p>
      <Checklist data={data} bare />
    </Card>
  );
}
function Checklist({ data, bare = false }: { data: ProfileOverview; bare?: boolean }) {
  const body = (
    <>
      <ul className="mt-3 space-y-1.5 text-sm">
        {data.checklist.map((item) => (
          <li key={item.id} className="flex items-center gap-2">
            <span aria-hidden="true" className={item.done ? "text-success" : "text-muted-foreground"}>{item.done ? "✓" : "○"}</span>
            <span className={item.done ? "text-muted-foreground line-through" : ""}>{item.label}</span>
            <span className="sr-only">{item.done ? "done" : "to do"}</span>
          </li>
        ))}
      </ul>
      {data.next_actions.length > 0 ? (
        <div className="mt-4 flex flex-wrap gap-2">
          {data.next_actions.map((action) => <Link key={action.id} href={action.href} className="rounded-md border border-primary/40 bg-card px-3 py-1.5 text-sm font-semibold text-primary hover:bg-primary/10">{action.label}</Link>)}
        </div>
      ) : null}
    </>
  );
  if (bare) return <div className="mt-5 border-t border-primary/30 pt-4"><p className="text-sm font-medium">Next steps</p>{body}</div>;
  return <Card><CardTitle>Checklist and next best actions</CardTitle>{body}</Card>;
}
function Snapshot({ data }: { data: ProfileOverview }) {
  if (!data.snapshot || !data.resume) return null;
  const { resume, snapshot } = data;
  return (
    <Card>
      <CardTitle>Career snapshot</CardTitle>
      <p className="mt-3 text-base">{snapshot.summary}</p>
      {snapshot.strengths.length > 0 ? <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">{snapshot.strengths.map((s) => <li key={s}>{s}</li>)}</ul> : null}
      <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
        <div><dt className="font-medium">Titles</dt><dd className="text-muted-foreground">{resume.titles.join(", ") || "None detected"}</dd></div>
        <div><dt className="font-medium">Education</dt><dd className="text-muted-foreground">{resume.education.join(", ") || "None detected"}</dd></div>
        <div><dt className="font-medium">Certifications</dt><dd className="text-muted-foreground">{resume.certifications.join(", ") || "None detected"}</dd></div>
      </dl>
    </Card>
  );
}
function Skills({ data }: { data: ProfileOverview }) {
  const resume = data.resume;
  if (!resume) return null;
  const empty = resume.strong_skills.length + resume.partial_skills.length + resume.gaps.length === 0;
  return (
    <Card>
      <CardTitle>Skills</CardTitle>
      {empty ? <p className="mt-3 text-sm text-muted-foreground">No skills were detected in your resume.</p> : null}
      <div className="mt-3 space-y-3">
        {resume.strong_skills.length > 0 ? <div><p className="mb-1 text-xs font-medium text-muted-foreground">Strong</p><div className="flex flex-wrap gap-1.5">{resume.strong_skills.map((s) => <Chip key={s} kind="strong">{s}</Chip>)}</div></div> : null}
        {resume.partial_skills.length > 0 ? <div><p className="mb-1 text-xs font-medium text-muted-foreground">Partial</p><div className="flex flex-wrap gap-1.5">{resume.partial_skills.map((s) => <Chip key={s} kind="partial">{s}</Chip>)}</div></div> : null}
        {resume.gaps.length > 0 ? <div><p className="mb-1 text-xs font-medium text-muted-foreground">Missing for jobs that fit you</p><div className="flex flex-wrap gap-1.5">{resume.gaps.map((s) => <Chip key={s} kind="missing">{s}</Chip>)}</div></div> : null}
      </div>
      {resume.domains.length > 0 ? <p className="mt-4 text-xs text-muted-foreground">Domains: {resume.domains.join(", ")}</p> : null}
      <Link href="/skill-graph" className="mt-3 inline-block text-sm font-semibold text-primary hover:underline">Open skill graph</Link>
    </Card>
  );
}
function Recommended({ data }: { data: ProfileOverview }) {
  if (data.onboarding) return null;
  return (
    <Card>
      <CardTitle>Recommended jobs{data.fit_mode === "keyword" ? " (keyword matching)" : ""}</CardTitle>
      {data.recommended_jobs.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No open jobs match your resume yet. Check back after the next job refresh.</p> : null}
      <ul className="mt-3 space-y-3">
        {data.recommended_jobs.map(({ job, fit, why, missing, locations }) => (
          <li key={job.id} className="rounded-lg border p-3">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <Link href={`/jobs/${job.id}`} className="font-semibold text-primary hover:underline">{job.title}</Link>
                <p className="text-xs text-muted-foreground">{[job.company?.name, job.city, job.country].filter(Boolean).join(" · ")}</p>
              </div>
              <span className="shrink-0 text-sm font-semibold">{fractionToPercent(fit)}%</span>
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={fractionToPercent(fit)} aria-valuemin={0} aria-valuemax={100} aria-label={`Fit ${fractionToPercent(fit)} percent`}>
              <div className="h-full rounded-full bg-primary" style={{ width: `${fractionToPercent(fit)}%` }} />
            </div>
            {(locations ?? []).filter((l) => l.job_id !== job.id).length > 0 ? (
              <details className="mt-2 text-xs">
                <summary className="cursor-pointer text-muted-foreground">+{(locations ?? []).filter((l) => l.job_id !== job.id).length} locations</summary>
                <ul className="mt-1 space-y-0.5">
                  {(locations ?? []).filter((l) => l.job_id !== job.id).map((l) => (
                    <li key={l.job_id}><Link href={`/jobs/${l.job_id}`} className="text-primary hover:underline">{[l.city, l.country_code].filter(Boolean).join(", ") || `Job ${l.job_id}`}</Link></li>
                  ))}
                </ul>
              </details>
            ) : null}
            <ul className="mt-2 list-disc space-y-0.5 pl-4 text-xs text-muted-foreground">{why.map((line) => <li key={line}>{line}</li>)}</ul>
            {missing.length > 0 ? <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs"><span className="text-muted-foreground">Missing:</span>{missing.slice(0, 5).map((s) => <Chip key={s} kind="missing">{s}</Chip>)}</div> : null}
          </li>
        ))}
      </ul>
    </Card>
  );
}
function Build({ data }: { data: ProfileOverview }) {
  if (data.onboarding) return null;
  return (
    <Card>
      <CardTitle>Skills to build</CardTitle>
      {data.skills_to_build.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No skill gaps found yet. Add a target role to see what live jobs in that area ask for.</p> : null}
      <ul className="mt-3 space-y-3 text-sm">
        {data.skills_to_build.map((item) => (
          <li key={item.skill}>
            <p><Chip kind="missing">{item.skill}</Chip> <span className="text-xs text-muted-foreground">{item.basis === "target_roles" ? `asked for in ${item.jobs_asking} open jobs in your target roles` : `asked for in ${item.jobs_asking} of your matches`}</span></p>
            {item.resources.length > 0 ? (
              <ul className="mt-1 list-disc pl-5">
                {item.resources.map((r) => <li key={r.url}><a href={r.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">{r.title}</a> <span className="text-xs text-muted-foreground">{r.provider}{r.is_free ? " · free" : ""}{r.est_hours ? ` · ${r.est_hours} h` : ""}</span></li>)}
              </ul>
            ) : <p className="mt-1 pl-5 text-xs text-muted-foreground">No catalogue resource yet.</p>}
          </li>
        ))}
      </ul>
      <Link href="/study-plans" className="mt-4 inline-block text-sm font-semibold text-primary hover:underline">{data.study_plan ? `Open study plan: ${data.study_plan.title}` : "Create a study plan"}</Link>
    </Card>
  );
}
function Paths({ data }: { data: ProfileOverview }) {
  if (data.career_paths.length === 0) return null;
  return (
    <Card>
      <CardTitle>Career paths</CardTitle>
      <ul className="mt-3 space-y-2 text-sm">
        {data.career_paths.map((path) => (
          <li key={path.name} className="flex items-start justify-between gap-3">
            <div>
              <p className="font-medium capitalize">{path.name}{path.is_current ? <span className="ml-2 rounded-full bg-primary/10 px-2 py-0.5 text-xs font-semibold text-primary normal-case">your area</span> : null}</p>
              <p className="text-xs text-muted-foreground">{path.example_roles.join(", ")}</p>
            </div>
            <span className="shrink-0 text-xs text-muted-foreground">{path.open_jobs} open · {formatFractionPercent(path.share)} of live jobs</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
function Salary({ data }: { data: ProfileOverview }) {
  if (!data.salary) return null;
  const s = data.salary;
  if (s.status !== "ok" || s.market_median == null || !s.currency) {
    return (
      <Card>
        <CardTitle>Salary vs market</CardTitle>
        <p className="mt-3 text-sm text-muted-foreground">{s.reason ?? "Not enough salary data yet."}</p>
      </Card>
    );
  }
  const currency = s.currency;
  const median = s.market_median;
  const money = (value: number, currency: string) => `${currency} ${Math.round(value).toLocaleString()}`;
  return (
    <Card>
      <CardTitle>Salary vs market</CardTitle>
      <p className="mt-3 text-sm">Median for {s.role_family}{s.country ? ` in ${s.country}` : ""}: <span className="font-semibold">{money(median, currency)}</span> <span className="text-xs text-muted-foreground">from {s.sample_size} live listings{s.scope === "all_countries" ? ", all countries (too few in yours)" : ""}</span></p>
      {s.market_p25 != null && s.market_p75 != null ? <p className="text-xs text-muted-foreground">Middle half: {money(s.market_p25, currency)} to {money(s.market_p75, currency)}</p> : null}
      <p className="mt-2 text-sm">{s.your_floor ? `Your minimum: ${money(s.your_floor, s.your_currency ?? currency)}` : "You have not set a minimum salary."}</p>
    </Card>
  );
}
function Activity({ data }: { data: ProfileOverview }) {
  const apps = data.applications;
  const agent = data.agent;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card>
        <CardTitle>Applications</CardTitle>
        {apps.total === 0 ? <p className="mt-3 text-sm text-muted-foreground">No applications tracked yet.</p> : (
          <>
            <ul className="mt-3 flex flex-wrap gap-2 text-sm">{Object.entries(apps.by_status).map(([status, count]) => <li key={status} className="rounded-md bg-muted px-2 py-1 capitalize">{status} {count}</li>)}</ul>
            <p className="mt-2 text-xs text-muted-foreground">{apps.last_30_days} added and {apps.applied_last_30_days} applied in the last 30 days.</p>
          </>
        )}
        <Link href="/applications" className="mt-3 inline-block text-sm font-semibold text-primary hover:underline">Open applications</Link>
      </Card>
      <Card>
        <CardTitle>Agent</CardTitle>
        {!agent.configured ? <p className="mt-3 text-sm text-muted-foreground">The agent is not set up yet.</p> : (
          <p className="mt-3 text-sm">{agent.enabled ? (agent.paused ? "On, paused" : "On") : "Off"}
            {agent.titles && agent.titles.length > 0 ? ` · ${agent.titles.join(", ")}` : ""}
            {agent.countries && agent.countries.length > 0 ? ` · ${agent.countries.join(", ")}` : ""}
            {agent.salary_floor ? ` · from ${agent.currency ?? ""} ${agent.salary_floor.toLocaleString()}` : ""}</p>
        )}
        <Link href="/agent" className="mt-3 inline-block text-sm font-semibold text-primary hover:underline">Agent settings</Link>
      </Card>
    </div>
  );
}
export function OverviewSections({ data, version = 0, onChanged }: { data: ProfileOverview; version?: number; onChanged?: () => void }) {
  const [primaryId, setPrimaryId] = useState<number | null>(null);
  const onLoaded = useCallback((list: ResumeList) => {
    const primary = (list.items ?? []).find((item) => item.is_primary) ?? (list.items ?? [])[0];
    setPrimaryId(primary ? primary.id : null);
  }, []);
  return (
    <div className="space-y-4">
      <Header data={data} />
      {data.onboarding ? <Onboarding data={data} /> : <Summary data={data} />}
      {!data.onboarding && primaryId !== null ? <ScoreCards key={`${primaryId}-${version}`} resumeId={primaryId} /> : null}
      <ResumesPanel onChanged={onChanged} onLoaded={onLoaded} />
      {data.onboarding ? null : (
        <>
          <Snapshot data={data} />
          <CareerRoles key={version} />
          <Skills data={data} />
          <Build data={data} />
          <Recommended data={data} />
          <Paths data={data} />
          <Salary data={data} />
          <Checklist data={data} />
        </>
      )}
      <Activity data={data} />
      <Card>
        <CardTitle>Quick links</CardTitle>
        <div className="mt-3 flex flex-wrap gap-2">
          {data.links.map((link) => <Link key={link.href + link.label} href={link.href} className="rounded-md border px-3 py-1.5 text-sm font-medium hover:bg-muted">{link.label}</Link>)}
        </div>
      </Card>
    </div>
  );
}
