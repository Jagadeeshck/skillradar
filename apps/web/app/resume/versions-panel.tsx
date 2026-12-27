"use client";
import { useState } from "react";
import {
  deleteResumeDocument,
  downloadBlob,
  tailorResumeDocument,
  updateResumeDocument,
  type ResumeDocumentRead,
  type ResumeDocumentUpdated,
} from "@/lib/api";
import { buttonClass, errorMessage, primaryButtonClass, TargetPicker, type Target } from "./shared";
function slug(title: string): string {
  return title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60) || "cv";
}
function lines(value: string): string[] {
  return value.split("\n").map((line) => line.trim()).filter(Boolean);
}
function EditForm({ document, onSaved, onCancel }: { document: ResumeDocumentRead; onSaved: (updated: ResumeDocumentUpdated) => void; onCancel: () => void }) {
  const content = document.content;
  const [title, setTitle] = useState(document.title);
  const [summary, setSummary] = useState(content.summary ?? "");
  const [skills, setSkills] = useState((content.skills ?? []).join(", "));
  const [certifications, setCertifications] = useState((content.certifications ?? []).join("\n"));
  const [projects, setProjects] = useState((content.projects ?? []).join("\n"));
  const [bullets, setBullets] = useState((content.experience ?? []).map((role) => (role.bullets ?? []).join("\n")));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function save() {
    setSaving(true);
    setError(null);
    try {
      const experience = (content.experience ?? []).map((role, index) => ({ ...role, bullets: lines(bullets[index] ?? "") }));
      const updated = await updateResumeDocument(document.id, {
        title,
        content: { ...content, summary, skills: skills.split(",").map((skill) => skill.trim()).filter(Boolean), certifications: lines(certifications), projects: lines(projects), experience },
      });
      onSaved(updated);
    } catch (err) {
      setError(errorMessage(err, "Could not save your changes."));
    } finally {
      setSaving(false);
    }
  }
  const field = "mt-1 w-full rounded-lg border p-2 text-sm";
  return (
    <div className="mt-3 space-y-3 rounded-xl border bg-muted/30 p-4 text-sm">
      <label className="block"><span className="font-medium">Title</span><input className={field} value={title} onChange={(event) => setTitle(event.target.value)} /></label>
      <label className="block"><span className="font-medium">Personal profile</span><textarea className={field} rows={4} value={summary} onChange={(event) => setSummary(event.target.value)} /></label>
      <label className="block"><span className="font-medium">Key skills (comma separated)</span><input className={field} value={skills} onChange={(event) => setSkills(event.target.value)} /></label>
      {(content.experience ?? []).map((role, index) => (
        <label key={index} className="block">
          <span className="font-medium">{[role.title, role.employer].filter(Boolean).join(", ") || `Role ${index + 1}`}: one bullet per line</span>
          <textarea className={field} rows={4} value={bullets[index] ?? ""} onChange={(event) => setBullets((current) => current.map((value, i) => (i === index ? event.target.value : value)))} />
        </label>
      ))}
      <label className="block"><span className="font-medium">Certifications (one per line)</span><textarea className={field} rows={2} value={certifications} onChange={(event) => setCertifications(event.target.value)} /></label>
      <label className="block"><span className="font-medium">Projects (one per line)</span><textarea className={field} rows={2} value={projects} onChange={(event) => setProjects(event.target.value)} /></label>
      {error ? <p className="font-medium text-red-600">{error}</p> : null}
      <div className="flex gap-2">
        <button type="button" className={primaryButtonClass} disabled={saving} onClick={() => void save()}>{saving ? "Saving…" : "Save changes"}</button>
        <button type="button" className={buttonClass} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}
export function VersionsPanel({ documents, onChanged }: { documents: ResumeDocumentRead[]; onChanged: () => void }) {
  const [target, setTarget] = useState<Target>({});
  const [editing, setEditing] = useState<number | null>(null);
  const [flags, setFlags] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const base = documents.find((doc) => doc.kind === "base");
  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err, fallback));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">Your stored CV versions. Downloads are generated when you ask and are not kept on the server.</p>
      {base ? (
        <div className="space-y-2 rounded-xl border p-4">
          <TargetPicker value={target} onChange={setTarget} />
          <button type="button" className={primaryButtonClass} disabled={busy || !target.jobId} onClick={() => void run(async () => { await tailorResumeDocument(base.id, target.jobId as number); onChanged(); }, "Could not tailor your CV.")}>
            Tailor for this job
          </button>
          {!target.jobId ? <p className="text-xs text-muted-foreground">Tailoring needs a job. It only reorders your own skills.</p> : null}
        </div>
      ) : null}
      {error ? <p className="text-sm font-medium text-red-600">{error}</p> : null}
      <ul className="space-y-3">
        {documents.map((doc) => (
          <li key={doc.id} className="rounded-xl border p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-semibold">{doc.title}</p>
                <p className="text-xs text-muted-foreground">{doc.kind === "base" ? "Base CV" : "Tailored"} · {doc.variant} · updated {new Date(doc.updated_at).toLocaleDateString("en-GB")}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={buttonClass} disabled={busy} onClick={() => void run(() => downloadBlob("resume", doc.id, "docx", slug(doc.title)), "Download failed.")}>Download DOCX</button>
                <button type="button" className={buttonClass} disabled={busy} onClick={() => void run(() => downloadBlob("resume", doc.id, "pdf", slug(doc.title)), "Download failed.")}>Download PDF</button>
                <button type="button" className={buttonClass} onClick={() => { setEditing(editing === doc.id ? null : doc.id); setFlags([]); }}>{editing === doc.id ? "Close editor" : "Edit"}</button>
                <button type="button" className={`${buttonClass} text-red-600`} disabled={busy} onClick={() => void run(async () => { await deleteResumeDocument(doc.id); onChanged(); }, "Could not delete this version.")}>Delete</button>
              </div>
            </div>
            {editing === doc.id ? (
              <EditForm
                document={doc}
                onCancel={() => setEditing(null)}
                onSaved={(updated) => {
                  setFlags((updated.flags ?? []).flatMap((flag) => flag.violations.map((violation) => `${flag.path}: ${violation.kind} "${violation.value}" is not in your original resume`)));
                  setEditing(null);
                  onChanged();
                }}
              />
            ) : null}
            {flags.length > 0 && editing === null ? (
              <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
                <p className="font-semibold">Check these edits</p>
                <ul className="mt-1 list-disc pl-5">{flags.map((flag) => <li key={flag}>{flag}</li>)}</ul>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
