import { ApiError, fractionToPercent, type AtsCheckResponse, type JobRecommendationRead, type ResumeAnalyseResponse, type ResumeList, type SpellcheckResponse } from "@skillradar/shared";
import * as DocumentPicker from "expo-document-picker";
import { Link } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Alert, SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { resumeScoresText, resumeTitle } from "../../src/lib/profile";
import { BAND_LABELS, CHECK_STATUS_LABELS, spellingSummary } from "../../src/lib/resume-tools";

const RESUME_TYPES = [
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "text/plain",
];

export default function Resume() {
  const [result, setResult] = useState<ResumeAnalyseResponse | null>(null);
  const [recommendations, setRecommendations] = useState<JobRecommendationRead[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ats, setAts] = useState<AtsCheckResponse | null>(null);
  const [spelling, setSpelling] = useState<SpellcheckResponse | null>(null);

  const [library, setLibrary] = useState<ResumeList | null>(null);
  const reload = useCallback(() => api.listResumes().then(setLibrary, () => setError("Could not load your resumes.")), []);
  useEffect(() => {
    void reload();
  }, [reload]);
  async function change(action: () => Promise<unknown>, failure: string) {
    setError(null);
    setBusy(true);
    try {
      await action();
      await reload();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? "You are at the resume limit. Delete one first." : failure);
    }
    setBusy(false);
  }
  const makePrimary = (id: number) => change(() => api.updateResume(id, { is_primary: true }), "Could not set the primary resume.");
  function confirmDelete(id: number, title: string) {
    Alert.alert(
      "Delete this resume?",
      `${title} and every CV version made from it will be deleted. Application documents already created for tracked applications are kept.`,
      [
        { text: "Cancel", style: "cancel" },
        { text: "Delete", style: "destructive", onPress: () => void change(() => api.deleteResume(id), "Could not delete the resume.") },
      ],
    );
  }
  async function pickAndUpload() {
    setError(null);
    const picked = await DocumentPicker.getDocumentAsync({ type: RESUME_TYPES, copyToCacheDirectory: true });
    if (picked.canceled || !picked.assets[0]) return;
    const asset = picked.assets[0];
    setBusy(true);
    try {
      const analysed = await api.analyseResume({
        uri: asset.uri,
        name: asset.name,
        type: asset.mimeType ?? "application/octet-stream",
      });
      setResult(analysed);
      await reload();
      const matches = await api.getJobRecommendations(analysed.profile.id);
      setRecommendations(matches.recommendations ?? []);
    } catch (e) {
      setError(e instanceof ApiError ? `Upload failed (${e.status})` : "Upload failed");
    }
    setBusy(false);
  }

  async function checkAts() {
    setError(null);
    const picked = await DocumentPicker.getDocumentAsync({ type: RESUME_TYPES, copyToCacheDirectory: true });
    if (picked.canceled || !picked.assets[0]) return;
    const asset = picked.assets[0];
    setBusy(true);
    try {
      setAts(await api.atsCheck({ uri: asset.uri, name: asset.name, type: asset.mimeType ?? "application/octet-stream" }));
      setSpelling(await api.spellcheck());
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? "Analyse a resume first, then check it." : "Check failed");
    }
    setBusy(false);
  }

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Resume</Text>
        <Text style={styles.muted}>Upload a PDF, DOCX or TXT file (max 5 MB).</Text>
        <Button title={busy ? "Analysing..." : "Choose resume"} onPress={pickAndUpload} disabled={busy} />
        <Button title={busy ? "Checking..." : "Check ATS and spelling"} variant="secondary" onPress={checkAts} disabled={busy} />
        {error ? <ErrorText>{error}</ErrorText> : null}
        {library ? (
          <>
            <Text style={styles.heading}>{`Your resumes (${(library.items ?? []).length} of ${library.max_resumes})`}</Text>
            {(library.items ?? []).length === 0 ? <Text style={styles.muted}>No resume yet. Choose one above.</Text> : null}
            {(library.items ?? []).map((resume) => (
              <View key={resume.id} style={styles.card}>
                <View style={styles.row}>
                  <Text style={styles.heading}>{resumeTitle(resume)}</Text>
                  {resume.is_primary ? <Chip>Primary</Chip> : null}
                </View>
                {resumeScoresText(resume.scores) ? <Text style={styles.muted}>{resumeScoresText(resume.scores)}</Text> : <Text style={styles.muted}>No scores yet: this resume has no text.</Text>}
                {resume.is_primary ? null : <Button title="Make primary" variant="secondary" onPress={() => void makePrimary(resume.id)} disabled={busy} />}
                <Button title="Delete" variant="secondary" onPress={() => confirmDelete(resume.id, resumeTitle(resume))} disabled={busy} />
              </View>
            ))}
          </>
        ) : null}
        {ats ? (
          <View style={styles.card}>
            <Text style={styles.title}>{`${ats.score}/100 · ${BAND_LABELS[ats.band]}`}</Text>
            <Text style={styles.muted}>{ats.disclaimer}</Text>
            {ats.checks.map((check) => (
              <View key={check.id}>
                <Text style={styles.body}>{`${check.label}: ${CHECK_STATUS_LABELS[check.status]}`}</Text>
                <Text style={styles.muted}>{check.message}</Text>
              </View>
            ))}
            {ats.missing_keywords.length ? <Text style={styles.heading}>Missing keywords</Text> : null}
            <View style={styles.row}>
              {ats.missing_keywords.map((keyword) => (
                <Chip key={keyword.name}>{keyword.name}</Chip>
              ))}
            </View>
          </View>
        ) : null}
        {spelling ? (
          <View style={styles.card}>
            <Text style={styles.heading}>Spelling and grammar</Text>
            <Text style={styles.body}>{spellingSummary(spelling)}</Text>
            {spelling.issues.slice(0, 20).map((issue) => (
              <Text key={`${issue.offset}-${issue.kind}`} style={styles.muted}>{`${issue.kind}: ${issue.message}${issue.suggestions?.length ? ` Try: ${issue.suggestions.slice(0, 3).join(", ")}` : ""}`}</Text>
            ))}
          </View>
        ) : null}
        <Link href="/resume/versions" style={styles.heading}>CV versions, suggestions and downloads</Link>
        <Link href="/graph" style={styles.heading}>Skill network</Link>
        {result ? (
          <View style={styles.card}>
            <Text style={styles.body}>{result.summary}</Text>
            <Text style={styles.muted}>Seniority: {result.seniority ?? "unknown"}</Text>
            <Text style={styles.heading}>Skills</Text>
            <View style={styles.row}>
              {(result.extracted_skills ?? []).map((skill) => (
                <Chip key={skill}>{skill}</Chip>
              ))}
            </View>
            <Text style={styles.heading}>Target roles</Text>
            <View style={styles.row}>
              {(result.target_roles ?? []).map((role) => (
                <Chip key={role}>{role}</Chip>
              ))}
            </View>
          </View>
        ) : null}
        {recommendations.length ? <Text style={styles.heading}>Recommended jobs</Text> : null}
        {recommendations.map((rec) => (
          <View key={rec.id} style={styles.card}>
            <Text style={styles.heading}>{rec.job?.title ?? `Job ${rec.job_id}`}</Text>
            <Text style={styles.muted}>Match {fractionToPercent(rec.match_score)}%</Text>
            {rec.match_summary ? <Text style={styles.body}>{rec.match_summary}</Text> : null}
            {(rec.missing_skills ?? []).length ? (
              <Text style={styles.muted}>Missing: {(rec.missing_skills ?? []).join(", ")}</Text>
            ) : null}
            {(rec.recommended_actions ?? []).map((action) => (
              <Text key={action} style={styles.body}>
                • {action}
              </Text>
            ))}
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}
