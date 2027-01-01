"use client";
import { useEffect, useState } from "react";
import { clampPercent } from "@skillradar/shared";
import { RadialGauge } from "@/components/charts/radial-gauge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import { getResumeScores, type ResumeScores, type ScoreReport } from "@/lib/api";

const BAND_TONE = { good: "success", needs_work: "warning", at_risk: "danger" } as const;
const BAND_LABEL: Record<string, string> = { good: "Good", needs_work: "Needs work", at_risk: "At risk" };
const STATUS_ICON: Record<string, { icon: string; text: string; className: string }> = {
  pass: { icon: "✓", text: "Passed", className: "text-success" },
  warn: { icon: "!", text: "Needs attention", className: "text-warning" },
  fail: { icon: "✕", text: "Not met", className: "text-danger" },
  not_assessed: { icon: "–", text: "Not assessed", className: "text-muted-foreground" },
};

function tone(band: string): "success" | "warning" | "danger" | "neutral" {
  return (BAND_TONE as Record<string, "success" | "warning" | "danger">)[band.toLowerCase()] ?? "neutral";
}

/** Scores arrive as 0..100 integers; clamp before drawing so a bad value cannot overflow the gauge. */
export function ScoreGauge({ title, report }: { title: string; report: ScoreReport }) {
  const percent = clampPercent(report.score);
  return (
    <section aria-label={title} className="rounded-xl border p-4">
      <div className="flex items-center gap-4">
        <RadialGauge fraction={percent / 100} label={title} />
        <div>
          <h4 className="text-base font-semibold">{title}</h4>
          <Pill tone={tone(report.band)}>{BAND_LABEL[report.band] ?? report.band}</Pill>
          <p className="mt-1 text-xs text-muted-foreground">{percent} out of 100</p>
        </div>
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-medium text-primary">How this is worked out</summary>
        <ul className="mt-2 space-y-2">
          {report.checks?.map((check) => {
            const status = STATUS_ICON[check.status] ?? STATUS_ICON.not_assessed;
            return (
              <li key={check.id} className="rounded-lg bg-muted/40 p-2">
                <p className="flex flex-wrap items-center gap-2">
                  <span aria-hidden="true" className={`font-bold ${status.className}`}>{status.icon}</span>
                  <span className="font-medium">{check.label}</span>
                  <span className="sr-only">{status.text}</span>
                  <span className="text-xs text-muted-foreground">weight {check.weight}</span>
                </p>
                <p className="mt-0.5 text-muted-foreground">{check.detail}</p>
                {check.fix ? <p className="mt-0.5"><span className="font-medium">Fix: </span>{check.fix}</p> : null}
              </li>
            );
          })}
        </ul>
        {report.not_assessed && report.not_assessed.length > 0 ? <p className="mt-2 text-xs text-muted-foreground">Not assessed: {report.not_assessed.join(", ")}. The score is worked out from the other checks.</p> : null}
      </details>
    </section>
  );
}

export function ScoreCardsView({ scores }: { scores: ResumeScores }) {
  return (
    <Card>
      <CardTitle>Resume scores</CardTitle>
      {!scores.resume_score && !scores.ats_score ? <p className="mt-3 text-sm text-muted-foreground">This resume has no readable text yet, so it cannot be scored. Replace the file or try another format.</p> : (
        <div className="mt-3 grid gap-4 md:grid-cols-2">
          {scores.resume_score ? <ScoreGauge title="Resume score" report={scores.resume_score} /> : null}
          {scores.ats_score ? <ScoreGauge title="ATS readiness" report={scores.ats_score} /> : null}
        </div>
      )}
      <p className="mt-3 text-xs text-muted-foreground">{scores.disclaimer || "These scores are SkillRadar's own estimates from rules you can read above. They are not a real applicant tracking system and no employer sees them."}</p>
    </Card>
  );
}

/** The parent remounts this with a key when the resume changes, so state starts fresh each time. */
export function ScoreCards({ resumeId }: { resumeId: number }) {
  const [scores, setScores] = useState<ResumeScores | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let alive = true;
    getResumeScores(resumeId).then((result) => alive && setScores(result)).catch(() => alive && setError(true));
    return () => {
      alive = false;
    };
  }, [resumeId, attempt]);
  if (error) return <Card role="alert"><CardTitle>Resume scores</CardTitle><p className="mt-3 text-sm text-muted-foreground">Your scores could not be loaded. Try again shortly.</p><Button className="mt-3" onClick={() => {
    setError(false);
    setAttempt((n) => n + 1);
  }}>Retry</Button></Card>;
  if (!scores) return <Card aria-busy="true"><CardTitle>Resume scores</CardTitle><p className="mt-3 text-sm text-muted-foreground">Working out your scores…</p></Card>;
  return <ScoreCardsView scores={scores} />;
}
