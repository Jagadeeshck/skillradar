import { ApiError, type AgentDismissReason, type AgentItemRead } from "@skillradar/shared";
import * as Clipboard from "expo-clipboard";
import * as ExpoLinking from "expo-linking";
import { Link, useLocalSearchParams } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Text, TextInput, View } from "react-native";
import { Button, Chip, ErrorText, Field, Loading, styles } from "../../src/components/ui";
import { usePalette } from "../../src/lib/theme";
import {
  DISMISS_REASONS,
  ROUTE_LABELS,
  awaitingApproval,
  changedAnswers,
  evidenceLines,
  guardrailFlags,
  itemSubtitle,
  letterFields,
  letterText,
  missingLine,
  openAnswerKeys,
  safeHttpUrl,
  whyPicked,
} from "../../src/lib/agent";
import { api } from "../../src/lib/api";

export default function AgentReview() {
  const colors = usePalette();
  const { id } = useLocalSearchParams<{ id: string }>();
  const itemId = Number(id);
  const [item, setItem] = useState<AgentItemRead | null>(null);
  const [cover, setCover] = useState({ subject: "", body: "" });
  const [email, setEmail] = useState({ subject: "", body: "" });
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [reason, setReason] = useState<AgentDismissReason>("not_interested");
  const [showDismiss, setShowDismiss] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const apply = useCallback((next: AgentItemRead) => {
    setItem(next);
    setCover(letterFields(next.pack?.cover_letter));
    setEmail(letterFields(next.pack?.recruiter_email));
    setAnswers(Object.fromEntries((next.pack?.screening_answers ?? []).map((a) => [a.key, a.answer ?? ""])));
  }, []);

  useEffect(() => {
    api.getAgentItem(itemId).then(apply, (e) => setError(e instanceof ApiError && e.status === 404 ? "Item not found." : "Could not load this job."));
  }, [itemId, apply]);

  async function guard(action: () => Promise<void>, failure: string) {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await action();
    } catch {
      setError(failure);
    }
    setBusy(false);
  }

  const save = () =>
    guard(async () => {
      if (!item) return;
      const changed = changedAnswers(item, answers);
      const updated = await api.updateAgentPack(item.id, { cover_letter: cover, recruiter_email: email, ...(changed.length ? { screening_answers: changed } : {}) });
      apply(updated);
      setNote(updated.flags?.length ? "Saved. Some text was flagged: check it against your real experience." : "Saved.");
    }, "Could not save your edits.");

  const approveAnswer = (key: string) =>
    guard(async () => {
      if (!item) return;
      const typed = answers[key];
      const original = (item.pack?.screening_answers ?? []).find((a) => a.key === key)?.answer ?? "";
      const entry = typed !== undefined && typed.trim() !== "" && typed !== original ? { key, answer: typed } : { key, approve: true };
      apply(await api.updateAgentPack(item.id, { screening_answers: [entry] }));
    }, "Could not approve this answer.");
  const approve = () => guard(async () => {
    if (item) apply(await api.approveAgentItem(item.id));
  }, "Could not approve.");
  const markApplied = () => guard(async () => {
    if (item) apply(await api.markAgentItemApplied(item.id));
  }, "Could not mark as applied.");
  const dismiss = () =>
    guard(async () => {
      if (!item) return;
      apply(await api.dismissAgentItem(item.id, { reason }));
      setShowDismiss(false);
    }, "Could not dismiss.");

  async function copy(label: string, value: string) {
    await Clipboard.setStringAsync(value);
    setNote(`${label} copied.`);
  }

  if (!item) return error ? <SafeAreaView style={styles.screen}><Text style={styles.content}>{error}</Text></SafeAreaView> : <Loading />;

  const pack = item.pack;
  const editable = item.status === "pending";
  const applyUrl = safeHttpUrl(item.job.apply_url);
  const open = new Set(openAnswerKeys(item, answers));

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>{item.job.title}</Text>
        <Text style={styles.muted}>{itemSubtitle(item)}</Text>
        <View style={styles.row}><Chip>{item.status}</Chip><Chip>Score {item.score}</Chip></View>
        {whyPicked(item) ? <Text style={styles.body}>{whyPicked(item)}</Text> : null}
        {error ? <ErrorText>{error}</ErrorText> : null}
        {note ? <Text style={styles.body}>{note}</Text> : null}
        {!pack ? <Text style={styles.muted}>No application pack was built for this job.</Text> : (
          <>
            <Text style={styles.heading}>Tailored CV</Text>
            <Text style={styles.muted}>{pack.resume_document_id ? "A tailored CV is ready. Open it in CV versions." : "The tailored CV could not be built. Your base CV is unchanged."}</Text>
            {pack.resume_document_id ? <Link href="/resume/versions" style={styles.body}>Open CV versions</Link> : null}
            <Text style={styles.heading}>Cover letter</Text>
            <Field label="Subject" value={cover.subject} editable={editable} autoCapitalize="sentences" onChangeText={(subject) => setCover({ ...cover, subject })} />
            <Field label="Body" value={cover.body} editable={editable} multiline autoCapitalize="sentences" style={[styles.input, { minHeight: 160 }]} onChangeText={(body) => setCover({ ...cover, body })} />
            {guardrailFlags(pack.cover_letter?.guardrail).map((flag) => <ErrorText key={flag}>Flag: {flag}</ErrorText>)}
            <Text style={styles.heading}>Recruiter email</Text>
            <Field label="Subject" value={email.subject} editable={editable} autoCapitalize="sentences" onChangeText={(subject) => setEmail({ ...email, subject })} />
            <Field label="Body" value={email.body} editable={editable} multiline autoCapitalize="sentences" style={[styles.input, { minHeight: 120 }]} onChangeText={(body) => setEmail({ ...email, body })} />
            {guardrailFlags(pack.recruiter_email?.guardrail).map((flag) => <ErrorText key={flag}>Flag: {flag}</ErrorText>)}
            <Text style={styles.heading}>Screening answers</Text>
            {(pack.screening_answers ?? []).map((a) => (
              <View key={a.key} style={[styles.card, open.has(a.key) && styles.attention]}>
                <Text style={styles.label}>{a.label} (from {a.source})</Text>
                <TextInput value={answers[a.key] ?? ""} editable={editable} multiline onChangeText={(value) => setAnswers({ ...answers, [a.key]: value })} style={styles.input} placeholder={open.has(a.key) ? "Needs your input" : undefined} placeholderTextColor={colors.mutedForeground} />
                {open.has(a.key) ? <Text style={styles.error}>Needs your input. The agent does not guess facts about you.</Text> : null}
                {evidenceLines(a).map((line) => <Text key={line} style={styles.muted}>{line}</Text>)}
                {missingLine(a) ? <Text style={styles.muted}>{missingLine(a)}</Text> : null}
                {awaitingApproval(a) ? (
                  <>
                    <Chip>Suggestion: edit or approve</Chip>
                    {editable ? <Button title="Approve this answer" variant="secondary" onPress={() => approveAnswer(a.key)} disabled={busy} /> : null}
                  </>
                ) : null}
                {guardrailFlags(a.guardrail).map((flag) => <ErrorText key={flag}>Flag: {flag}</ErrorText>)}
              </View>
            ))}
          </>
        )}
        {editable ? (
          <>
            <Button title="Save edits" variant="secondary" onPress={save} disabled={busy || !pack} />
            <Button title="Approve" onPress={approve} disabled={busy} />
            <Button title="Dismiss" variant="secondary" onPress={() => setShowDismiss((v) => !v)} disabled={busy} />
            <Text style={styles.muted}>Approving saves the job to your applications. It does not send anything. Save edits first.</Text>
            {showDismiss ? (
              <View style={styles.card}>
                <Text style={styles.label}>Why?</Text>
                <View style={styles.row}>
                  {DISMISS_REASONS.map((r) => (
                    <Button key={r.value} title={reason === r.value ? `✓ ${r.label}` : r.label} variant="secondary" onPress={() => setReason(r.value)} />
                  ))}
                </View>
                <Button title="Confirm dismiss" onPress={dismiss} disabled={busy} />
              </View>
            ) : null}
          </>
        ) : null}
        {item.status === "approved" || item.status === "applied" ? (
          <View style={styles.card}>
            <Text style={styles.heading}>Apply: {ROUTE_LABELS[item.ats.route]}</Text>
            {applyUrl ? <Button title="Open the apply page" onPress={() => void ExpoLinking.openURL(applyUrl)} /> : <Text style={styles.muted}>No apply link. Copy the text below and apply through the employer.</Text>}
            {item.ats.route === "extension" ? <Text style={styles.muted}>To fill the form automatically, use the SkillRadar browser extension on a computer. Otherwise copy and paste below.</Text> : null}
            {pack ? (
              <>
                <Button title="Copy cover letter" variant="secondary" onPress={() => void copy("Cover letter", letterText(pack.cover_letter))} />
                <Button title="Copy recruiter email" variant="secondary" onPress={() => void copy("Recruiter email", letterText(pack.recruiter_email))} />
                {(pack.screening_answers ?? []).filter((a) => a.answer && !awaitingApproval(a)).map((a) => (
                  <Button key={a.key} title={`Copy: ${a.label}`} variant="secondary" onPress={() => void copy(a.label, a.answer as string)} />
                ))}
              </>
            ) : null}
            {item.status === "approved" ? <Button title="I applied" onPress={markApplied} disabled={busy} /> : <Text style={styles.body}>Marked as applied.</Text>}
          </View>
        ) : null}
        {item.status === "dismissed" ? <Text style={styles.muted}>Dismissed. This job will not be suggested again.</Text> : null}
      </ScrollView>
    </SafeAreaView>
  );
}
