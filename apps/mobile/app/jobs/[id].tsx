import { ApiError, fractionToPercent, type JobMatchResponse, type JobRead } from "@skillradar/shared";
import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, SafeAreaView, ScrollView, Text, View } from "react-native";
import { ApplicationDocuments } from "../../src/components/application-documents";
import { Button, Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { isMockOrigin, jobSalaryText } from "../../src/lib/insights";
import { useSession } from "../../src/providers/session";

export default function JobDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [job, setJob] = useState<JobRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const isSeeker = useSession().profile?.role === "job_seeker";
  const [match, setMatch] = useState<JobMatchResponse | null>(null);
  const [matchNote, setMatchNote] = useState<string | null>(null);
  const [saveNote, setSaveNote] = useState<string | null>(null);

  useEffect(() => {
    api.getJob(id).then(setJob, () => setError("Could not load this job."));
  }, [id]);
  useEffect(() => {
    if (!isSeeker) return;
    api.getJobMatch(id).then(setMatch, (e) =>
      setMatchNote(e instanceof ApiError && e.status === 404 ? "Upload a resume to see your match." : "Could not load your match."),
    );
  }, [id, isSeeker]);
  async function save() {
    setSaveNote(null);
    try {
      await api.createApplication({ job_id: Number(id), status: "saved" });
      setSaveNote("Saved to your applications.");
    } catch {
      setSaveNote("Could not save this job.");
    }
  }

  if (error) return <ErrorText>{error}</ErrorText>;
  if (!job) return <Loading />;

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>{job.title}</Text>
        <Text style={styles.body}>{job.company?.name ?? "Unknown company"}</Text>
        <Text style={styles.muted}>
          {[job.city, job.country, job.remote_policy, job.seniority].filter(Boolean).join(" · ")}
        </Text>
        <Text style={styles.muted}>SkillRadar score {job.skillradar_score}</Text>
        {isMockOrigin(job.data_origin) ? <Chip>Mock data</Chip> : null}
        {jobSalaryText({ salary_min_annual: job.salary_min_annual ?? null, salary_max_annual: job.salary_max_annual ?? null, currency: job.currency ?? null }) ? (
          <Text style={styles.muted}>{jobSalaryText({ salary_min_annual: job.salary_min_annual ?? null, salary_max_annual: job.salary_max_annual ?? null, currency: job.currency ?? null })}</Text>
        ) : null}
        <View style={styles.row}>
          {(job.skills ?? []).map((skill) => (
            <Chip key={skill.id}>{skill.skill.name}</Chip>
          ))}
        </View>
        {isSeeker ? (
          <View style={styles.card}>
            <Text style={styles.heading}>Your match</Text>
            {matchNote ? <Text style={styles.muted}>{matchNote}</Text> : null}
            {match ? (
              <>
                <Text style={styles.title}>{fractionToPercent(match.score)}%</Text>
                <Text style={styles.body}>{match.summary}</Text>
                <View style={styles.row}>
                  {match.skills.map((skill) => (
                    <Chip key={`${skill.status}-${skill.name}`}>{`${skill.name} · ${skill.status}`}</Chip>
                  ))}
                </View>
                {match.action_plan.length ? <Text style={styles.heading}>Action plan</Text> : null}
                {match.action_plan.map((item) => (
                  <View key={item.skill}>
                    <Text style={styles.body}>{`${item.skill} (${item.priority} priority, ${item.effort} effort)`}</Text>
                    <Text style={styles.muted}>{item.reason}</Text>
                    {item.steps.map((step) => (
                      <Text key={step} style={styles.muted}>{`• ${step}`}</Text>
                    ))}
                  </View>
                ))}
              </>
            ) : null}
          </View>
        ) : null}
        {isSeeker ? <ApplicationDocuments jobId={Number(id)} /> : null}
        {isSeeker ? <Button title="Save job" variant="secondary" onPress={save} /> : null}
        {saveNote ? <Text style={styles.muted}>{saveNote}</Text> : null}
        <Text style={styles.body}>{job.description}</Text>
        {job.apply_url ? <Button title="Open application page" onPress={() => Linking.openURL(job.apply_url as string)} /> : null}
      </ScrollView>
    </SafeAreaView>
  );
}
