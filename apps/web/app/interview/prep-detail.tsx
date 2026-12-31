"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  getInterviewPrep,
  listInterviewAttempts,
  practiceInterviewAnswer,
  updateInterviewChecklist,
  type InterviewAttemptRead,
  type InterviewPrepRead,
} from "@/lib/api";
const TABS = ["Topics", "Technical questions", "Behavioural", "Company summary", "Checklist", "Practice"] as const;
type Tab = (typeof TABS)[number];
function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}
export function PrepDetail({ id, onChecklistChange }: { id: number; onChecklistChange: () => void }) {
  const [prep, setPrep] = useState<InterviewPrepRead | null>(null);
  const [tab, setTab] = useState<Tab>("Topics");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    getInterviewPrep(id).then(setPrep, (err) => setError(errorMessage(err, "Could not load this preparation.")));
  }, [id]);
  if (error) return <p className="text-sm font-medium text-danger">{error}</p>;
  if (!prep) return <div role="status" aria-label="Loading preparation" className="space-y-3"><Skeleton className="h-24" /><Skeleton className="h-48" /></div>;
  const content = prep.content;
  async function toggle(key: string, done: boolean) {
    setError(null);
    try {
      setPrep(await updateInterviewChecklist(id, [{ key, done }]));
      onChecklistChange();
    } catch (err) {
      setError(errorMessage(err, "Could not update the checklist."));
    }
  }
  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold tracking-tight">{prep.title}</h2>
      <div role="tablist" aria-label="Interview preparation sections" className="flex flex-wrap gap-2">
        {TABS.map((name) => (
          <button key={name} type="button" role="tab" aria-selected={tab === name} onClick={() => setTab(name)} className={`rounded-lg border px-3 py-1.5 text-sm font-semibold ${tab === name ? "bg-primary text-primary-foreground" : "bg-card"}`}>
            {name}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "Topics" ? (
          <Card>
            <CardTitle>Topics to revise, most important first</CardTitle>
            <ul className="mt-3 flex flex-wrap gap-2">
              {content.topics.map((topic) => (
                <li key={topic.skill} className={`rounded-full px-3 py-1 text-sm font-medium ${topic.user_has ? "bg-success/10 text-success" : "bg-warning/10 text-warning"}`}>
                  {topic.skill} · {topic.user_has ? "on your resume" : "not on your resume"}
                </li>
              ))}
            </ul>
            {content.topics.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No topics found for this target.</p> : null}
          </Card>
        ) : null}
        {tab === "Technical questions" ? (
          <ul className="space-y-3">
            {content.technical.map((q) => (
              <li key={q.key}>
                <Card>
                  <CardTitle>{q.skill ?? "General"}</CardTitle>
                  <p className="mt-2 font-medium">{q.question}</p>
                  <p className="mt-2 text-sm text-muted-foreground">A good answer touches on:</p>
                  <ul className="list-disc pl-5 text-sm">{q.expected_points.map((point) => <li key={point}>{point}</li>)}</ul>
                </Card>
              </li>
            ))}
          </ul>
        ) : null}
        {tab === "Behavioural" ? (
          <ul className="space-y-3">
            {content.behavioural.map((q) => (
              <li key={q.key}>
                <Card>
                  <CardTitle>{q.competency}</CardTitle>
                  <p className="mt-2 font-medium">{q.prompt}</p>
                  <p className="mt-2 text-sm text-muted-foreground">Structure your answer as Situation, Task, Action, Result.</p>
                  {q.experience ? (
                    <p className="mt-2 rounded-lg bg-muted p-2 text-sm">
                      From your resume: {[q.experience.title, q.experience.employer].filter(Boolean).join(" at ")}
                    </p>
                  ) : null}
                </Card>
              </li>
            ))}
          </ul>
        ) : null}
        {tab === "Company summary" ? (
          <Card>
            {content.company_summary ? (
              <div className="space-y-2 text-sm">
                <h3 className="text-lg font-semibold">{content.company_summary.name}</h3>
                <p className="text-muted-foreground">{[content.company_summary.industry, content.company_summary.company_size, content.company_summary.hq_country].filter(Boolean).join(" · ") || "No company profile details held."}</p>
                <p>Open jobs here: {content.company_summary.open_jobs}</p>
                {content.company_summary.top_skills.length > 0 ? <p>Most requested skills: {content.company_summary.top_skills.map((s) => `${s.skill} (${s.count})`).join(", ")}</p> : null}
                {content.company_summary.locations.length > 0 ? <p>Locations: {content.company_summary.locations.map((l) => l.location).join(", ")}</p> : null}
                {Object.keys(content.company_summary.work_modes).length > 0 ? <p>Work modes: {Object.entries(content.company_summary.work_modes).map(([mode, n]) => `${mode} (${n})`).join(", ")}</p> : null}
                {content.company_summary.salary ? <p>Advertised pay ({content.company_summary.salary.sample} jobs): {content.company_summary.salary.min ?? "?"} to {content.company_summary.salary.max ?? "?"} {content.company_summary.salary.currency}</p> : null}
                {content.company_summary.website ? <a href={content.company_summary.website} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">{content.company_summary.website}</a> : null}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No company summary. Prepare for a specific job to get one.</p>
            )}
          </Card>
        ) : null}
        {tab === "Checklist" ? (
          <Card>
            <CardTitle>Checklist</CardTitle>
            {prep.application_id ? (
              <p className="mt-2 text-sm text-muted-foreground">Linked to your <Link href="/applications" className="font-semibold text-primary hover:underline">application</Link> for this job.</p>
            ) : null}
            <ul className="mt-3 space-y-2">
              {content.checklist.map((item) => (
                <li key={item.key}>
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={item.done ?? false} onChange={(event) => void toggle(item.key, event.target.checked)} />
                    <span className={item.done ? "text-muted-foreground line-through" : ""}>{item.label}</span>
                  </label>
                </li>
              ))}
            </ul>
          </Card>
        ) : null}
        {tab === "Practice" ? <Practice prep={prep} /> : null}
      </div>
    </div>
  );
}
function Practice({ prep }: { prep: InterviewPrepRead }) {
  const questions = [
    ...prep.content.technical.map((q) => ({ key: q.key, label: `Technical: ${q.question}` })),
    ...prep.content.behavioural.map((q) => ({ key: q.key, label: `${q.competency}: ${q.prompt}` })),
  ];
  const [questionKey, setQuestionKey] = useState(questions[0]?.key ?? "");
  const [answer, setAnswer] = useState("");
  const [latest, setLatest] = useState<InterviewAttemptRead | null>(null);
  const [attempts, setAttempts] = useState<InterviewAttemptRead[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    listInterviewAttempts(prep.id).then(setAttempts, (err) => setError(errorMessage(err, "Could not load attempts.")));
  }, [prep.id]);
  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const attempt = await practiceInterviewAnswer(prep.id, { question_key: questionKey, answer });
      setLatest(attempt);
      setAttempts((current) => [attempt, ...current]);
    } catch (err) {
      setError(errorMessage(err, "Could not score your answer."));
    } finally {
      setBusy(false);
    }
  }
  const labelFor = (key: string) => questions.find((q) => q.key === key)?.label ?? key;
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle>Practise an answer</CardTitle>
        <form onSubmit={onSubmit} className="mt-4 space-y-3">
          <label className="block text-sm">
            <span className="font-medium">Question</span>
            <select value={questionKey} onChange={(event) => setQuestionKey(event.target.value)} className="mt-1 w-full rounded-lg border bg-card p-2">
              {questions.map((q) => <option key={q.key} value={q.key}>{q.label}</option>)}
            </select>
          </label>
          <label className="block text-sm">
            <span className="font-medium">Your answer</span>
            <textarea value={answer} onChange={(event) => setAnswer(event.target.value)} rows={8} maxLength={8000} className="mt-1 w-full rounded-lg border p-2" />
          </label>
          <button type="submit" disabled={busy || !answer.trim() || !questionKey} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60">{busy ? "Scoring…" : "Score my answer"}</button>
        </form>
        {error ? <p className="mt-3 text-sm font-medium text-danger">{error}</p> : null}
      </Card>
      {latest ? (
        <Card>
          <CardTitle>Keyword and structure score</CardTitle>
          <div className="mt-2 text-4xl font-semibold">{latest.score}/100</div>
          <p className="mt-1 text-xs text-muted-foreground">This checks for expected points and answer structure. It does not judge whether your answer is correct.</p>
          <dl className="mt-3 grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
            {Object.entries(latest.feedback.breakdown).map(([name, value]) => (
              <div key={name} className="rounded-lg bg-muted p-2"><dt className="text-xs text-muted-foreground">{name.replace(/_/g, " ")}</dt><dd className="font-semibold">{value}</dd></div>
            ))}
          </dl>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <div><h4 className="text-sm font-semibold text-success">Covered</h4><ul className="list-disc pl-5 text-sm">{latest.feedback.covered.length ? latest.feedback.covered.map((p) => <li key={p}>{p}</li>) : <li className="list-none text-muted-foreground">Nothing yet</li>}</ul></div>
            <div><h4 className="text-sm font-semibold text-danger">Missed</h4><ul className="list-disc pl-5 text-sm">{latest.feedback.missed.length ? latest.feedback.missed.map((p) => <li key={p}>{p}</li>) : <li className="list-none text-muted-foreground">Nothing missed</li>}</ul></div>
          </div>
          {latest.feedback.tips.length > 0 ? (
            <div className="mt-3"><h4 className="text-sm font-semibold">Tips</h4><ul className="list-disc pl-5 text-sm">{latest.feedback.tips.map((tip) => <li key={tip}>{tip}</li>)}</ul></div>
          ) : null}
          {latest.feedback.ai_feedback ? <p className="mt-3 rounded-lg bg-muted p-2 text-sm">{latest.feedback.ai_feedback}</p> : null}
        </Card>
      ) : null}
      {attempts.length > 0 ? (
        <Card>
          <CardTitle>Attempt history</CardTitle>
          <ul className="mt-3 space-y-2">
            {attempts.map((attempt) => (
              <li key={attempt.id} className="flex items-center justify-between gap-3 rounded-lg bg-muted px-3 py-2 text-sm">
                <span className="truncate">{labelFor(attempt.question_key)}</span>
                <span className="shrink-0 font-semibold">{attempt.score}/100 <span className="text-xs font-normal text-muted-foreground">{new Date(attempt.created_at).toLocaleDateString("en-GB")}</span></span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}
