import { ApiError, type ApplicationDocumentKind, type ApplicationDocumentRead } from "@skillradar/shared";
import * as Clipboard from "expo-clipboard";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Linking, Text, View } from "react-native";
import { api } from "../lib/api";
import { buildMailto, downloadFileName } from "../lib/documents";
import { downloadAndShare } from "../lib/download";
import { Button, ErrorText, Field, styles } from "./ui";

const LABELS: Record<ApplicationDocumentKind, string> = { cover_letter: "Cover letter", recruiter_email: "Recruiter email" };

/** Cover letter, recruiter email and interview prep for one job. Tracks the job as saved first when needed. */
export function ApplicationDocuments({ jobId }: { jobId: number }) {
  const router = useRouter();
  const [applicationId, setApplicationId] = useState<number | null>(null);
  const [docs, setDocs] = useState<Partial<Record<ApplicationDocumentKind, ApplicationDocumentRead>>>({});
  const [edits, setEdits] = useState<Partial<Record<ApplicationDocumentKind, { subject: string; body: string }>>>({});
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function guard(action: () => Promise<void>, failure: string) {
    setError(null);
    setNote(null);
    setBusy(true);
    try {
      await action();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? "Upload a resume first." : failure);
    }
    setBusy(false);
  }

  async function ensureApplication(): Promise<number> {
    if (applicationId !== null) return applicationId;
    const application = await api.createApplication({ job_id: jobId, status: "saved" });
    setApplicationId(application.id);
    return application.id;
  }

  const generate = (kind: ApplicationDocumentKind) =>
    guard(async () => {
      const doc = await api.generateApplicationDocument(await ensureApplication(), kind);
      setDocs((current) => ({ ...current, [kind]: doc }));
      setEdits((current) => ({ ...current, [kind]: { subject: doc.subject, body: doc.body } }));
    }, "Could not generate the text.");

  const save = (kind: ApplicationDocumentKind) =>
    guard(async () => {
      const doc = docs[kind];
      const edit = edits[kind];
      if (!doc || !edit) return;
      const updated = await api.updateApplicationDocument(doc.id, edit);
      setDocs((current) => ({ ...current, [kind]: updated }));
      setNote(updated.flags?.length ? "Saved. Check the details you added: some are not in your CV." : "Saved.");
    }, "Could not save your edits.");

  const copy = (kind: ApplicationDocumentKind) =>
    guard(async () => {
      const edit = edits[kind];
      if (!edit) return;
      await Clipboard.setStringAsync(`${edit.subject}\n\n${edit.body}`);
      setNote("Copied.");
    }, "Could not copy.");

  const openMail = (kind: ApplicationDocumentKind) =>
    guard(async () => {
      const edit = edits[kind];
      if (edit) await Linking.openURL(buildMailto(edit.subject, edit.body));
    }, "Could not open your mail app.");

  const share = (kind: ApplicationDocumentKind, format: "docx" | "pdf") =>
    guard(async () => {
      const doc = docs[kind];
      if (!doc) return;
      await downloadAndShare(`/application-documents/${doc.id}/download?format=${format}`, downloadFileName(doc.subject, format), format);
    }, "Could not download the file.");

  const interviewPrep = () =>
    guard(async () => {
      const prep = await api.createInterviewPrep({ job_id: jobId });
      router.push(`/interview/${prep.id}`);
    }, "Could not start interview preparation.");

  return (
    <View style={styles.card}>
      <Text style={styles.heading}>Apply with confidence</Text>
      <Text style={styles.muted}>Drafts only use facts from your CV. SkillRadar never sends email for you.</Text>
      {error ? <ErrorText>{error}</ErrorText> : null}
      {note ? <Text style={styles.muted}>{note}</Text> : null}
      {(Object.keys(LABELS) as ApplicationDocumentKind[]).map((kind) => {
        const edit = edits[kind];
        return (
          <View key={kind} style={{ gap: 8 }}>
            <Button title={`${docs[kind] ? "Regenerate" : "Generate"} ${LABELS[kind].toLowerCase()}`} variant="secondary" onPress={() => generate(kind)} disabled={busy} />
            {edit ? (
              <>
                <Field label={`${LABELS[kind]} subject`} value={edit.subject} autoCapitalize="sentences" onChangeText={(subject) => setEdits((c) => ({ ...c, [kind]: { ...edit, subject } }))} />
                <Field label={`${LABELS[kind]} text`} value={edit.body} multiline autoCapitalize="sentences" style={[styles.input, { minHeight: 160 }]} onChangeText={(body) => setEdits((c) => ({ ...c, [kind]: { ...edit, body } }))} />
                <Button title="Save edits" onPress={() => save(kind)} disabled={busy} />
                <Button title="Copy" variant="secondary" onPress={() => copy(kind)} disabled={busy} />
                {kind === "recruiter_email" ? <Button title="Open in mail app" variant="secondary" onPress={() => openMail(kind)} disabled={busy} /> : null}
                {kind === "cover_letter" ? <Button title="Share DOCX" variant="secondary" onPress={() => share(kind, "docx")} disabled={busy} /> : null}
                {kind === "cover_letter" ? <Button title="Share PDF" variant="secondary" onPress={() => share(kind, "pdf")} disabled={busy} /> : null}
              </>
            ) : null}
          </View>
        );
      })}
      <Button title="Interview preparation" onPress={interviewPrep} disabled={busy} />
    </View>
  );
}
