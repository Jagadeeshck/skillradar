"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import {
  deleteResume,
  listResumes,
  reparseResume,
  replaceResumeFile,
  updateResume,
  uploadResume,
  type ResumeList,
  type ResumeSummary,
} from "@/lib/api";

const ACCEPT = ".pdf,.docx,.txt";

function message(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

function ConfirmDelete({ resume, busy, onCancel, onConfirm }: { resume: ResumeSummary; busy: boolean; onCancel: () => void; onConfirm: () => void }) {
  const cancel = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    cancel.current?.focus();
  }, []);
  return (
    <div
      role="alertdialog"
      aria-modal="true"
      aria-labelledby={`delete-title-${resume.id}`}
      aria-describedby={`delete-body-${resume.id}`}
      onKeyDown={(event) => {
        if (event.key === "Escape") onCancel();
      }}
      className="mt-3 rounded-xl border border-danger/40 bg-danger/10 p-4 text-sm"
    >
      <p id={`delete-title-${resume.id}`} className="font-semibold">Delete {resume.label || resume.display_name}?</p>
      <p id={`delete-body-${resume.id}`} className="mt-1 text-muted-foreground">
        The resume text, extracted skills and versions made from it are permanently removed. This cannot be undone.
      </p>
      <div className="mt-3 flex gap-2">
        <button ref={cancel} type="button" onClick={onCancel} className="min-h-10 rounded-lg border bg-card px-4 py-2 text-sm font-semibold">Cancel</button>
        <button type="button" disabled={busy} onClick={onConfirm} className="min-h-10 rounded-lg bg-danger px-4 py-2 text-sm font-semibold text-background disabled:opacity-60">Delete permanently</button>
      </div>
    </div>
  );
}

function Row({ resume, busy, onRun, onDelete }: { resume: ResumeSummary; busy: boolean; onRun: (action: () => Promise<unknown>, fallback: string, done: string) => void; onDelete: (resume: ResumeSummary) => void }) {
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(resume.label ?? "");
  const [confirming, setConfirming] = useState(false);
  const replaceInput = useRef<HTMLInputElement>(null);
  const title = resume.label || resume.display_name;
  return (
    <li className="rounded-xl border p-4">
      <div className="flex flex-wrap items-center gap-2">
        {renaming ? (
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              onRun(() => updateResume(resume.id, { label: name.trim() || null }), "Could not rename this resume.", "Resume renamed.");
              setRenaming(false);
            }}
          >
            <label className="text-sm font-medium" htmlFor={`rename-${resume.id}`}>Name</label>
            <input id={`rename-${resume.id}`} value={name} maxLength={120} onChange={(event) => setName(event.target.value)} className="rounded-lg border bg-card p-1.5 text-sm" />
            <Button type="submit" className="min-h-8 px-3 py-1" disabled={busy}>Save name</Button>
            <Button variant="ghost" className="min-h-8 px-3 py-1" onClick={() => setRenaming(false)}>Cancel</Button>
          </form>
        ) : (
          <h4 className="text-base font-semibold">{title}</h4>
        )}
        {resume.is_primary ? <Pill tone="primary">Primary</Pill> : null}
        {resume.scores ? <Pill tone="neutral">Score {Math.min(100, Math.max(0, Math.round(resume.scores.resume_score)))} · ATS {Math.min(100, Math.max(0, Math.round(resume.scores.ats_score)))}</Pill> : null}
      </div>
      <p className="mt-1 text-sm text-muted-foreground">
        Uploaded {new Date(resume.created_at).toLocaleDateString("en-GB")}
        {resume.original_filename ? ` · ${resume.original_filename}` : ""}
      </p>
      <p className="mt-1 text-sm">
        {(resume.top_titles ?? []).length > 0 ? `Parsed role: ${(resume.top_titles ?? []).slice(0, 2).join(", ")}` : "No role detected"}
        {" · "}
        {resume.skill_count} {resume.skill_count === 1 ? "skill" : "skills"} found
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        {!resume.is_primary ? <Button variant="secondary" className="min-h-8 px-3 py-1" disabled={busy} onClick={() => onRun(() => updateResume(resume.id, { is_primary: true }), "Could not set this resume as primary.", "Primary resume changed.")}>Set as primary</Button> : null}
        <Button variant="secondary" className="min-h-8 px-3 py-1" disabled={busy} onClick={() => setRenaming(true)}>Rename</Button>
        <Button variant="secondary" className="min-h-8 px-3 py-1" disabled={busy} onClick={() => replaceInput.current?.click()}>Replace file</Button>
        <input
          ref={replaceInput}
          type="file"
          accept={ACCEPT}
          className="sr-only"
          tabIndex={-1}
          aria-label={`Replacement file for ${title}`}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) onRun(() => replaceResumeFile(resume.id, file), "Could not replace this resume.", "Resume replaced and re-read.");
          }}
        />
        <Button variant="secondary" className="min-h-8 px-3 py-1" disabled={busy} onClick={() => onRun(() => reparseResume(resume.id), "Could not re-read this resume.", "Resume re-read.")}>Re-parse</Button>
        <Button variant="ghost" className="min-h-8 px-3 py-1 text-danger" disabled={busy} onClick={() => setConfirming(true)}>Delete</Button>
      </div>
      {confirming ? (
        <ConfirmDelete
          resume={resume}
          busy={busy}
          onCancel={() => setConfirming(false)}
          onConfirm={() => {
            setConfirming(false);
            onDelete(resume);
          }}
        />
      ) : null}
    </li>
  );
}

export function ResumesPanelView({ data, busy, error, notice, onRun, onDelete, onUpload }: {
  data: ResumeList;
  busy: boolean;
  error: string | null;
  notice: string | null;
  onRun: (action: () => Promise<unknown>, fallback: string, done: string) => void;
  onDelete: (resume: ResumeSummary) => void;
  onUpload: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const items = data.items ?? [];
  const full = items.length >= data.max_resumes;
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle>Your resumes ({items.length} of {data.max_resumes})</CardTitle>
        <Button disabled={busy || full} onClick={() => input.current?.click()}>Upload a resume</Button>
        <input
          ref={input}
          type="file"
          accept={ACCEPT}
          className="sr-only"
          tabIndex={-1}
          aria-label="Resume file to upload"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) onUpload(file);
          }}
        />
      </div>
      {full ? <p className="mt-2 text-sm text-warning">You have reached the limit of {data.max_resumes} resumes. Delete one to upload another.</p> : null}
      {error ? <p role="alert" className="mt-2 text-sm font-medium text-danger">{error}</p> : null}
      {notice ? <p role="status" className="mt-2 text-sm font-medium text-success">{notice}</p> : null}
      {items.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No resumes yet. Upload a PDF, DOCX or text file and SkillRadar will read it.</p> : null}
      <ul className="mt-3 space-y-3">
        {items.map((resume) => <Row key={resume.id} resume={resume} busy={busy} onRun={onRun} onDelete={onDelete} />)}
      </ul>
      <p className="mt-3 text-xs text-muted-foreground">The primary resume drives your recommendations, scores and agent answers. Your resumes are private to you.</p>
    </Card>
  );
}

export function ResumesPanel({ onChanged, onLoaded }: { onChanged?: () => void; onLoaded?: (list: ResumeList) => void }) {
  const [data, setData] = useState<ResumeList | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let alive = true;
    listResumes().then((result) => {
      if (!alive) return;
      setData(result);
      setError(null);
      onLoaded?.(result);
    }).catch(() => alive && setError("Your resumes could not be loaded. Check your connection and try again."));
    return () => {
      alive = false;
    };
    // Load on mount and on Retry; later loads happen after each action.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);
  const run = useCallback(async (action: () => Promise<unknown>, fallback: string, done: string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      const next = await listResumes();
      setData(next);
      onLoaded?.(next);
      setNotice(done);
      onChanged?.();
    } catch (err) {
      setError(message(err, fallback));
    } finally {
      setBusy(false);
    }
  }, [onChanged, onLoaded]);
  if (!data) {
    return error ? (
      <Card role="alert">
        <CardTitle>Your resumes</CardTitle>
        <p className="mt-3 text-sm text-danger">{error}</p>
        <Button className="mt-3" onClick={() => {
          setError(null);
          setAttempt((n) => n + 1);
        }}>Retry</Button>
      </Card>
    ) : <Card aria-busy="true"><p className="text-sm text-muted-foreground">Loading your resumes…</p></Card>;
  }
  return (
    <ResumesPanelView
      data={data}
      busy={busy}
      error={error}
      notice={notice}
      onRun={(action, fallback, done) => void run(action, fallback, done)}
      onDelete={(resume) => void run(() => deleteResume(resume.id), "Could not delete this resume.", "Resume deleted.")}
      onUpload={(file) => void run(() => uploadResume(file), "Could not upload this resume.", "Resume uploaded and read.")}
    />
  );
}
