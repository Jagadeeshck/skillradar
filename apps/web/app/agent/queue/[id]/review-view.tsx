"use client";

import Link from "next/link";
import { ClosedChip } from "@/components/freshness/closed-chip";
import { useCallback, useEffect, useState } from "react";
import { Card, CardTitle } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import {
  approveAgentItem,
  dismissAgentItem,
  downloadBlob,
  getAgentItem,
  markAgentItemApplied,
  updateAgentPack,
  type AgentDismiss,
  type AgentItemRead,
} from "@/lib/api";
import { DISMISS_REASONS, ROUTE_LABELS, errorMessage, packLetterText, safeHttpUrl } from "@/lib/agent";

type Letter = { subject: string; body: string };
type Violation = { kind?: string; value?: string };

function letterOf(value: Record<string, unknown> | undefined): Letter {
  return { subject: typeof value?.subject === "string" ? value.subject : "", body: typeof value?.body === "string" ? value.body : "" };
}

function violationsOf(value: unknown): Violation[] {
  const list = (value as { violations?: unknown } | undefined)?.violations;
  return Array.isArray(list) ? (list as Violation[]) : [];
}

const EVIDENCE_LABEL: Record<string, string> = {
  employer: "Employer", title: "Job title", dates: "Dates", skill: "Skill on your CV", not_on_cv: "Not on your CV",
  linkedin: "LinkedIn", github: "GitHub", portfolio: "Portfolio", other: "Link",
};
export function AnswerEvidence({ evidence, missing }: { evidence?: Record<string, string>[]; missing?: string[] }) {
  const rows = evidence ?? [];
  const absent = missing ?? [];
  if (rows.length === 0 && absent.length === 0) return null;
  return (
    <div className="mt-2 text-xs text-muted-foreground">
      {rows.length > 0 ? (
        <ul aria-label="Evidence from your CV" className="space-y-0.5">
          {rows.map((row, index) => <li key={`${row.kind}-${index}`}><span className="font-medium">{EVIDENCE_LABEL[row.kind] ?? "Evidence"}:</span> {row.text}</li>)}
        </ul>
      ) : null}
      {absent.length > 0 ? (
        <p className="mt-1 flex flex-wrap items-center gap-1.5">
          <span className="font-medium">Asked for but not on your CV:</span>
          {absent.map((skill) => <Pill key={skill} tone="warning">{skill}</Pill>)}
        </p>
      ) : null}
    </div>
  );
}
function CopyButton({ label, value }: { label: string; value: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      onClick={() => {
        void navigator.clipboard.writeText(value).then(() => {
          setDone(true);
          window.setTimeout(() => setDone(false), 1500);
        });
      }}
      className="rounded-lg border px-3 py-1 text-sm font-semibold"
    >
      {done ? "Copied" : label}
    </button>
  );
}

function Flags({ violations }: { violations: Violation[] }) {
  if (violations.length === 0) return null;
  return (
    <p role="alert" className="mt-1 text-sm font-medium text-warning">
      Guardrail flag: {violations.map((v) => `${v.kind ?? "issue"}${v.value ? ` (${v.value})` : ""}`).join(", ")}. Check this text against your real experience before you use it.
    </p>
  );
}

export function ReviewView({ id }: { id: number }) {
  const [item, setItem] = useState<AgentItemRead | null>(null);
  const [cover, setCover] = useState<Letter>({ subject: "", body: "" });
  const [email, setEmail] = useState<Letter>({ subject: "", body: "" });
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [flags, setFlags] = useState<Violation[]>([]);
  const [reason, setReason] = useState<AgentDismiss["reason"]>("not_interested");
  const [note, setNote] = useState("");
  const [showDismiss, setShowDismiss] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const apply = useCallback((next: AgentItemRead) => {
    setItem(next);
    setCover(letterOf(next.pack?.cover_letter));
    setEmail(letterOf(next.pack?.recruiter_email));
    setAnswers(Object.fromEntries((next.pack?.screening_answers ?? []).map((a) => [a.key, a.answer ?? ""])));
  }, []);

  useEffect(() => {
    getAgentItem(id).then(apply, (err) => setError(errorMessage(err, "Could not load this item.")));
  }, [id, apply]);

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err, fallback));
    } finally {
      setBusy(false);
    }
  }

  const save = () =>
    run(async () => {
      if (!item?.pack) return;
      const changed = (item.pack.screening_answers ?? [])
        .filter((a) => (answers[a.key] ?? "") !== (a.answer ?? "") && (answers[a.key] ?? "") !== "")
        .map((a) => ({ key: a.key, answer: answers[a.key] }));
      const updated = await updateAgentPack(item.id, {
        cover_letter: cover,
        recruiter_email: email,
        ...(changed.length > 0 ? { screening_answers: changed } : {}),
      });
      setFlags((updated.flags ?? []).map((f) => ({ kind: f.kind, value: `${f.part}: ${f.value}` })));
      apply(updated);
      setNotice((updated.flags ?? []).length > 0 ? "Saved. Some text was flagged." : "Saved.");
    }, "Could not save your edits.");

  const approve = () =>
    run(async () => {
      if (!item) return;
      apply(await approveAgentItem(item.id));
    }, "Could not approve.");
  const approveAnswer = (key: string, original: string | null | undefined) =>
    run(async () => {
      if (!item) return;
      const text = answers[key] ?? "";
      // Edited text is saved (which approves it); unchanged text is approved as it stands.
      const patch = text !== (original ?? "") ? { key, answer: text } : { key, approve: true };
      apply(await updateAgentPack(item.id, { screening_answers: [patch] }));
      setNotice("Answer approved.");
    }, "Could not approve this answer.");

  const dismiss = () =>
    run(async () => {
      if (!item) return;
      apply(await dismissAgentItem(item.id, { reason, note: note.trim() || null }));
      setShowDismiss(false);
    }, "Could not dismiss.");

  const markApplied = () =>
    run(async () => {
      if (!item) return;
      apply(await markAgentItemApplied(item.id));
    }, "Could not mark as applied.");

  const downloadCv = () =>
    run(async () => {
      if (item?.pack?.resume_document_id) await downloadBlob("resume", item.pack.resume_document_id, "pdf", `cv-${item.job.id}`);
    }, "Could not download the CV.");

  if (!item) return error ? <p className="text-sm font-medium text-danger">{error}</p> : <p className="text-sm text-muted-foreground">Loading…</p>;

  const pack = item.pack;
  const editable = item.status === "pending";
  const applyUrl = safeHttpUrl(item.job.apply_url);
  const explanation = item.explanation as Record<string, unknown>;
  const matched = Array.isArray(explanation.matched_skills) ? (explanation.matched_skills as string[]) : [];
  const missing = Array.isArray(explanation.missing_skills) ? (explanation.missing_skills as string[]) : [];
  const needsInput = new Set(pack?.needs_input ?? []);

  return (
    <div className="space-y-6">
      <div>
        <Link href="/agent" className="text-sm font-semibold text-primary hover:underline">Back to the agent</Link>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">{item.job.title}</h1>
        <p className="text-muted-foreground">{item.job.company_name ?? "Unknown company"}{item.job.city ? ` · ${item.job.city}` : ""}{item.job.work_mode ? ` · ${item.job.work_mode}` : ""} · status <span className="font-semibold capitalize">{item.status}</span></p>
        {!item.job.is_open ? <p className="mt-1 flex items-center gap-2 text-sm font-medium text-warning"><ClosedChip closedAt={item.job.closed_at} /> This job is no longer open. The apply link is disabled.</p> : null}
      </div>
      {error ? <p role="alert" className="text-sm font-medium text-danger">{error}</p> : null}
      {notice ? <p className="text-sm font-medium text-success">{notice}</p> : null}

      <Card>
        <CardTitle>Why it was picked (score {item.score})</CardTitle>
        {typeof explanation.why === "string" ? <p className="mt-2 text-sm">{explanation.why}</p> : null}
        <ul className="mt-2 space-y-1 text-sm text-muted-foreground">
          {typeof explanation.salary === "string" ? <li>Salary: {explanation.salary}</li> : null}
          {typeof explanation.work_mode === "string" ? <li>Work mode: {explanation.work_mode}</li> : null}
          {typeof explanation.visa === "string" ? <li>Visa: {explanation.visa}</li> : null}
          {matched.length > 0 ? <li>Matched skills: {matched.join(", ")}</li> : null}
        </ul>
        {missing.length > 0 ? (
          <p className="mt-2 flex flex-wrap items-center gap-1.5 text-sm">
            <span className="text-muted-foreground">Missing skills:</span>
            {missing.map((skill) => <Pill key={skill} tone="warning">{skill} · not on your CV</Pill>)}
          </p>
        ) : null}
      </Card>

      {!pack ? (
        <Card><p className="text-sm text-muted-foreground">No application pack was built for this job.</p></Card>
      ) : (
        <>
          <Card>
            <CardTitle>Tailored CV</CardTitle>
            {pack.resume_document_id ? (
              <div className="mt-2 flex flex-wrap items-center gap-3 text-sm">
                <button type="button" disabled={busy} onClick={() => void downloadCv()} className="rounded-lg border px-3 py-1 font-semibold">Download PDF</button>
                <Link href="/resume" className="font-semibold text-primary hover:underline">Open your CV versions</Link>
              </div>
            ) : <p className="mt-2 text-sm text-warning">The tailored CV could not be built. Your base CV is unchanged.</p>}
          </Card>

          <Card>
            <CardTitle>Cover letter</CardTitle>
            <label className="mt-2 block text-sm"><span className="font-medium">Subject</span>
              <input value={cover.subject} disabled={!editable} onChange={(e) => setCover({ ...cover, subject: e.target.value })} maxLength={300} className="mt-1 w-full rounded-lg border p-2 disabled:bg-muted" />
            </label>
            <label className="mt-2 block text-sm"><span className="font-medium">Body</span>
              <textarea value={cover.body} disabled={!editable} onChange={(e) => setCover({ ...cover, body: e.target.value })} maxLength={6000} rows={10} className="mt-1 w-full rounded-lg border p-2 disabled:bg-muted" />
            </label>
            <Flags violations={violationsOf(pack.cover_letter?.guardrail)} />
          </Card>

          <Card>
            <CardTitle>Recruiter email</CardTitle>
            <label className="mt-2 block text-sm"><span className="font-medium">Subject</span>
              <input value={email.subject} disabled={!editable} onChange={(e) => setEmail({ ...email, subject: e.target.value })} maxLength={300} className="mt-1 w-full rounded-lg border p-2 disabled:bg-muted" />
            </label>
            <label className="mt-2 block text-sm"><span className="font-medium">Body</span>
              <textarea value={email.body} disabled={!editable} onChange={(e) => setEmail({ ...email, body: e.target.value })} maxLength={6000} rows={6} className="mt-1 w-full rounded-lg border p-2 disabled:bg-muted" />
            </label>
            <Flags violations={violationsOf(pack.recruiter_email?.guardrail)} />
          </Card>

          <Card>
            <CardTitle>Screening answers</CardTitle>
            {(pack.screening_answers ?? []).length === 0 ? <p className="mt-2 text-sm text-muted-foreground">No screening questions were prepared.</p> : null}
            <div className="mt-2 space-y-3">
              {(pack.screening_answers ?? []).map((a) => {
                const missingFact = a.needs_input && (answers[a.key] ?? "") === "";
                const awaiting = Boolean(a.suggested) && !a.approved;
                const box = missingFact ? "border-warning/40 bg-warning/10" : awaiting ? "border-dashed border-accent/60 bg-accent/10" : "";
                return (
                  <div key={a.key} className={`rounded-lg border p-3 ${box}`}>
                    <label className="block text-sm"><span className="font-medium">{a.label}</span> <span className="text-xs text-muted-foreground">(from {a.source})</span>
                      <textarea value={answers[a.key] ?? ""} disabled={!editable} onChange={(e) => setAnswers({ ...answers, [a.key]: e.target.value })} maxLength={2000} rows={2} className="mt-1 w-full rounded-lg border p-2 disabled:bg-muted" />
                    </label>
                    {awaiting ? (
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-sm">
                        <Pill tone="accent">Suggestion: edit or approve</Pill>
                        <span className="text-xs text-muted-foreground">Drafted from your CV. It is not used until you approve it.</span>
                        {editable ? <button type="button" disabled={busy || (answers[a.key] ?? "") === ""} onClick={() => void approveAnswer(a.key, a.answer)} className="rounded-lg border px-3 py-1 text-sm font-semibold disabled:opacity-60">Approve this answer</button> : null}
                      </div>
                    ) : a.suggested ? <p className="mt-1"><Pill tone="success">Approved by you</Pill></p> : null}
                    <AnswerEvidence evidence={a.evidence} missing={a.missing} />
                    {missingFact ? <p className="mt-1 text-sm font-medium text-warning">Needs your input. The agent does not guess facts about you.</p> : null}
                    <Flags violations={violationsOf(a.guardrail)} />
                  </div>
                );
              })}
            </div>
            {needsInput.size > 0 ? <p className="mt-3 text-xs text-muted-foreground">Open items: {Array.from(needsInput).join(", ")}</p> : null}
          </Card>
          <Flags violations={flags} />
        </>
      )}

      {editable ? (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" disabled={busy || !pack} onClick={() => void save()} className="rounded-lg border px-4 py-2 text-sm font-semibold disabled:opacity-60">Save edits</button>
          <button type="button" disabled={busy} onClick={() => void approve()} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60">Approve</button>
          <button type="button" disabled={busy} onClick={() => setShowDismiss((v) => !v)} className="rounded-lg border px-4 py-2 text-sm font-semibold text-danger">Dismiss</button>
          <p className="w-full text-xs text-muted-foreground">Approving saves the job to your applications and unlocks the apply steps. It does not send anything. Save your edits first.</p>
        </div>
      ) : null}

      {showDismiss && editable ? (
        <Card>
          <CardTitle>Why are you dismissing this job?</CardTitle>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <label className="text-sm"><span className="font-medium">Reason</span>
              <select value={reason} onChange={(e) => setReason(e.target.value as AgentDismiss["reason"])} className="mt-1 w-full rounded-lg border bg-card p-2">
                {DISMISS_REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
              </select>
            </label>
            <label className="text-sm"><span className="font-medium">Note (optional)</span>
              <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} className="mt-1 w-full rounded-lg border p-2" />
            </label>
          </div>
          <button type="button" disabled={busy} onClick={() => void dismiss()} className="mt-3 rounded-lg bg-danger px-4 py-2 text-sm font-semibold text-background disabled:opacity-60">Confirm dismiss</button>
        </Card>
      ) : null}

      {item.status === "approved" || item.status === "applied" ? (
        <Card>
          <CardTitle>Apply: {ROUTE_LABELS[item.ats.route]}</CardTitle>
          <div className="mt-3 space-y-3 text-sm">
            {applyUrl && item.job.is_open ? (
              <p><a href={applyUrl} target="_blank" rel="noopener noreferrer" className="rounded-lg bg-primary px-4 py-2 font-semibold text-primary-foreground">Open the apply page</a></p>
            ) : item.job.is_open ? <p className="text-muted-foreground">This job has no apply link. Use the copy buttons below and apply through the employer.</p> : <p className="text-muted-foreground">This job has closed, so there is nothing to apply to.</p>}
            {item.ats.route === "extension" ? (
              <ol className="list-decimal space-y-1 pl-5 text-muted-foreground">
                <li>Pair the SkillRadar extension in <Link className="font-semibold text-primary hover:underline" href="/agent/settings">agent settings</Link> (one time).</li>
                <li>Open the apply page above and click the SkillRadar toolbar button.</li>
                <li>Check every filled field, attach your CV, and press the employer&apos;s submit button yourself. The extension never submits.</li>
              </ol>
            ) : null}
            {pack ? (
              <div className="flex flex-wrap gap-2">
                <CopyButton label="Copy cover letter" value={packLetterText(pack.cover_letter)} />
                <CopyButton label="Copy recruiter email" value={packLetterText(pack.recruiter_email)} />
                {(pack.screening_answers ?? []).filter((a) => a.answer && !(a.suggested && !a.approved)).map((a) => <CopyButton key={a.key} label={`Copy: ${a.label}`} value={a.answer as string} />)}
              </div>
            ) : null}
            {pack?.interview_link ? <p><Link className="font-semibold text-primary hover:underline" href={pack.interview_link}>Prepare for the interview</Link></p> : null}
            {item.status === "approved" ? (
              <button type="button" disabled={busy} onClick={() => void markApplied()} className="rounded-lg border px-4 py-2 font-semibold disabled:opacity-60">I applied</button>
            ) : <p className="font-semibold text-success">Marked as applied.</p>}
          </div>
        </Card>
      ) : null}
      {item.status === "dismissed" ? <p className="text-sm text-muted-foreground">Dismissed{item.dismiss_reason ? `: ${item.dismiss_reason.replace(/_/g, " ")}` : ""}. This job will not be suggested again.</p> : null}
      {item.status === "expired" ? <p className="text-sm text-muted-foreground">This item expired.</p> : null}
    </div>
  );
}
