import { ApiError, fractionToPercent, type AtsCheckResponse, type JobRecommendationRead, type ResumeAnalyseResponse, type SpellcheckResponse } from "@skillradar/shared";
import * as DocumentPicker from "expo-document-picker";
import { Link } from "expo-router";
import { useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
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
