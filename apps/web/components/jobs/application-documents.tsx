"use client";
import { useEffect, useState } from "react";
import { RoleGuard } from "@/components/auth/role-guard";
import { SeekerOnly } from "@/components/auth/seeker-only";
import { Card, CardTitle } from "@/components/ui/card";
import {
  createApplication,
  downloadBlob,
  generateApplicationDocument,
  listApplicationDocuments,
  listApplications,
  updateApplicationDocument,
  type ApplicationDocumentKind,
  type ApplicationDocumentRead,
} from "@/lib/api";
const MAILTO_BODY_LIMIT = 1800;
const LABEL: Record<ApplicationDocumentKind, string> = { cover_letter: "Cover letter", recruiter_email: "Recruiter email" };
function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}
const buttonClass = "rounded-lg border px-3 py-1.5 text-sm font-semibold disabled:opacity-60";
function DocumentEditor({ applicationId, kind, ensureApplication }: { applicationId: number | null; kind: ApplicationDocumentKind; ensureApplication: () => Promise<number> }) {
  const [document, setDocument] = useState<ApplicationDocumentRead | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [recipient, setRecipient] = useState("");
  const [flags, setFlags] = useState<string[]>([]);
  const [loading, setLoading] = useState(applicationId !== null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  function load(doc: ApplicationDocumentRead | null) {
    setDocument(doc);
    setSubject(doc?.subject ?? "");
    setBody(doc?.body ?? "");
    setFlags([]);
  }
  useEffect(() => {
    if (applicationId === null) return;
    listApplicationDocuments(applicationId).then(
      (rows) => {
        load(rows.find((row) => row.kind === kind) ?? null);
        setLoading(false);
      },
      (err) => {
        setError(errorMessage(err, "Could not load saved documents."));
        setLoading(false);
      },
    );
  }, [applicationId, kind]);
  async function generate() {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const id = await ensureApplication();
      load(await generateApplicationDocument(id, kind));
    } catch (err) {
      setError(errorMessage(err, "Could not generate this document."));
    } finally {
      setBusy(false);
    }
  }
  async function save() {
    if (!document) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await updateApplicationDocument(document.id, { subject, body });
      setDocument(updated);
      setFlags((updated.flags ?? []).map((flag) => `${flag.kind}: ${flag.value}`));
      setMessage("Saved.");
    } catch (err) {
      setError(errorMessage(err, "Could not save your changes."));
    } finally {
      setBusy(false);
    }
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(kind === "recruiter_email" ? `Subject: ${subject}\n\n${body}` : body);
      setMessage("Copied.");
    } catch {
      setError("Copy is not available in this browser. Select the text and copy it by hand.");
    }
  }
  async function download(format: "docx" | "pdf") {
    if (!document) return;
    setError(null);
    try {
      await downloadBlob("application", document.id, format, "cover-letter");
    } catch (err) {
      setError(errorMessage(err, "Download failed."));
    }
  }
  const truncated = body.length > MAILTO_BODY_LIMIT;
  const mailto = `mailto:${encodeURIComponent(recipient.trim())}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(truncated ? body.slice(0, MAILTO_BODY_LIMIT) : body)}`;
  const field = "mt-1 w-full rounded-lg border p-2 text-sm";
  return (
    <div className="space-y-3 text-sm">
      {loading ? <p className="text-muted-foreground">Loading…</p> : null}
      {!loading && !document ? <p className="text-muted-foreground">Nothing generated yet. It is written from your CV and this job, and never adds facts.</p> : null}
      <button type="button" className={buttonClass} disabled={busy} onClick={() => void generate()}>{busy ? "Working…" : document ? "Regenerate" : "Generate"}</button>
      {document ? (
        <div className="space-y-3">
          <label className="block"><span className="font-medium">Subject</span><input className={field} value={subject} onChange={(event) => setSubject(event.target.value)} /></label>
          <label className="block"><span className="font-medium">Body</span><textarea className={field} rows={kind === "cover_letter" ? 14 : 9} value={body} onChange={(event) => setBody(event.target.value)} /></label>
          {kind === "recruiter_email" ? (
            <label className="block"><span className="font-medium">Recipient email (you type it; nothing is sent from here)</span><input type="email" className={field} value={recipient} onChange={(event) => setRecipient(event.target.value)} /></label>
          ) : null}
          {flags.length > 0 ? (
            <div className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-warning">
              <p className="font-semibold">Check these edits. They are not in your CV or the job.</p>
              <ul className="mt-1 list-disc pl-5">{flags.map((flag) => <li key={flag}>{flag}</li>)}</ul>
            </div>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button type="button" className={buttonClass} disabled={busy} onClick={() => void save()}>Save</button>
            <button type="button" className={buttonClass} onClick={() => void copy()}>Copy</button>
            {kind === "recruiter_email" ? <a className={buttonClass} href={mailto}>Open in email app</a> : null}
            {kind === "cover_letter" ? (
              <>
                <button type="button" className={buttonClass} onClick={() => void download("docx")}>Download DOCX</button>
                <button type="button" className={buttonClass} onClick={() => void download("pdf")}>Download PDF</button>
              </>
            ) : null}
          </div>
          {kind === "recruiter_email" && truncated ? <p className="text-xs text-muted-foreground">The email app link carries only the first {MAILTO_BODY_LIMIT} characters. Use Copy to get the full text.</p> : null}
        </div>
      ) : null}
      {message ? <p className="font-medium text-success">{message}</p> : null}
      {error ? <p className="font-medium text-danger">{error}</p> : null}
    </div>
  );
}
// Cover letter and recruiter email panels. Pass the application id (tracker) or the job id (job page, where
// the application is looked up and created with the Save flow on first generate).
export function ApplicationDocuments({ applicationId, jobId }: { applicationId?: number; jobId?: number }) {
  // The public job page stays quiet for anonymous visitors and other roles; the tracker is already seeker-only.
  if (applicationId === undefined) {
    return (
      <SeekerOnly>
        <Panels applicationId={applicationId} jobId={jobId} />
      </SeekerOnly>
    );
  }
  return (
    <RoleGuard role="job_seeker">
      <Panels applicationId={applicationId} jobId={jobId} />
    </RoleGuard>
  );
}
function Panels({ applicationId, jobId }: { applicationId?: number; jobId?: number }) {
  const [resolved, setResolved] = useState<number | null>(applicationId ?? null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (applicationId !== undefined || jobId === undefined) return;
    listApplications().then(
      (rows) => setResolved(rows.find((row) => row.job_id === jobId)?.id ?? null),
      (err) => setError(errorMessage(err, "Could not check your tracker.")),
    );
  }, [applicationId, jobId]);
  async function ensureApplication(): Promise<number> {
    if (resolved !== null) return resolved;
    if (jobId === undefined) throw new Error("No job to attach this to.");
    const application = await createApplication(jobId, "saved");
    setResolved(application.id);
    return application.id;
  }
  const [open, setOpen] = useState<ApplicationDocumentKind>("cover_letter");
  return (
    <Card>
      <CardTitle>Cover letter and recruiter email</CardTitle>
      <p className="mt-2 text-xs text-muted-foreground">Written from your CV and this job only. Generating saves this job to your tracker. Nothing is sent for you.</p>
      {error ? <p className="mt-2 text-sm font-medium text-danger">{error}</p> : null}
      <div role="tablist" className="mt-3 flex gap-2">
        {(["cover_letter", "recruiter_email"] as const).map((kind) => (
          <button key={kind} type="button" role="tab" aria-selected={open === kind} onClick={() => setOpen(kind)} className={`rounded-full border px-3 py-1 text-sm font-medium ${open === kind ? "bg-primary text-primary-foreground" : "bg-card hover:bg-muted"}`}>{LABEL[kind]}</button>
        ))}
      </div>
      <div className="mt-4">
        <DocumentEditor key={open} applicationId={resolved} kind={open} ensureApplication={ensureApplication} />
      </div>
    </Card>
  );
}
