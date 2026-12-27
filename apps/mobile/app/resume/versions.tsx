import {
  ApiError,
  type ResumeDocumentRead,
  type RewriteSuggestionRead,
} from "@skillradar/shared";
import { useCallback, useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { downloadAndShare } from "../../src/lib/download";
import { downloadFileName } from "../../src/lib/documents";
import { canDecide, pendingCount } from "../../src/lib/resume-tools";

export default function CvVersions() {
  const [docs, setDocs] = useState<ResumeDocumentRead[] | null>(null);
  const [suggestions, setSuggestions] = useState<Record<number, RewriteSuggestionRead[]>>({});
  const [tips, setTips] = useState<string[]>([]);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.listResumeDocuments().then(setDocs, () => setError("Could not load your CV versions."));
  }, []);
  useEffect(load, [load]);

  async function run(action: () => Promise<void>, failure: string) {
    setError(null);
    setNote(null);
    setBusy(true);
    try {
      await action();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? "Upload a resume first." : e instanceof ApiError && e.status === 409 ? "That suggestion can no longer be applied." : failure);
    }
    setBusy(false);
  }

  const createBase = () =>
    run(async () => {
      await api.createResumeDocument();
      load();
    }, "Could not create a CV from your resume.");

  const suggest = (doc: ResumeDocumentRead) =>
    run(async () => {
      const result = await api.createRewriteSuggestions(doc.id);
      setSuggestions((current) => ({ ...current, [doc.id]: result.suggestions }));
      setTips(result.tips.map((t) => t.tip));
    }, "Could not make suggestions.");

  const decide = (doc: ResumeDocumentRead, suggestion: RewriteSuggestionRead, accept: boolean) =>
    run(async () => {
      const updated = accept ? (await api.acceptRewriteSuggestion(suggestion.id)).suggestion : await api.rejectRewriteSuggestion(suggestion.id);
      setSuggestions((current) => ({ ...current, [doc.id]: (current[doc.id] ?? []).map((row) => (row.id === updated.id ? updated : row)) }));
      if (accept) load();
    }, "Could not save your decision.");

  const download = (doc: ResumeDocumentRead, format: "docx" | "pdf") =>
    run(async () => {
      const result = await downloadAndShare(`/resume-documents/${doc.id}/download?format=${format}`, downloadFileName(doc.title, format), format);
      if (result === "unavailable") setNote("Sharing is not available on this device.");
    }, "Could not download the file.");

  if (!docs && !error) return <Loading />;
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>CV versions</Text>
        <Text style={styles.muted}>Suggestions only reuse facts already in your CV. Nothing changes until you accept it.</Text>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {note ? <Text style={styles.muted}>{note}</Text> : null}
        {docs && docs.length === 0 ? <Button title="Create CV from my resume" onPress={createBase} disabled={busy} /> : null}
        {(docs ?? []).map((doc) => {
          const rows = suggestions[doc.id] ?? [];
          return (
            <View key={doc.id} style={styles.card}>
              <Text style={styles.heading}>{doc.title}</Text>
              <View style={styles.row}>
                <Chip>{doc.kind === "base" ? "Base CV" : "Tailored"}</Chip>
                <Chip>{doc.variant}</Chip>
              </View>
              <Button title="Download DOCX" variant="secondary" onPress={() => download(doc, "docx")} disabled={busy} />
              <Button title="Download PDF" variant="secondary" onPress={() => download(doc, "pdf")} disabled={busy} />
              <Button title="Suggest improvements" onPress={() => suggest(doc)} disabled={busy} />
              {rows.length ? <Text style={styles.muted}>{pendingCount(rows)} waiting for your decision</Text> : null}
              {rows.map((row) => (
                <View key={row.id} style={styles.card}>
                  <Text style={styles.muted}>{row.section}</Text>
                  <Text style={styles.body}>Before: {row.before}</Text>
                  <Text style={styles.body}>After: {row.after}</Text>
                  <Text style={styles.muted}>{row.reason}</Text>
                  {row.status === "blocked" ? <ErrorText>Blocked: it adds facts that are not in your CV.</ErrorText> : null}
                  {canDecide(row) ? (
                    <View style={styles.row}>
                      <Button title="Accept" onPress={() => decide(doc, row, true)} disabled={busy} />
                      <Button title="Reject" variant="secondary" onPress={() => decide(doc, row, false)} disabled={busy} />
                    </View>
                  ) : (
                    <Chip>{row.status}</Chip>
                  )}
                </View>
              ))}
            </View>
          );
        })}
        {tips.map((tip) => (
          <Text key={tip} style={styles.muted}>{`Tip: ${tip}`}</Text>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}
