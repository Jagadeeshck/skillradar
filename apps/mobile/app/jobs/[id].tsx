import type { JobRead } from "@skillradar/shared";
import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";

export default function JobDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [job, setJob] = useState<JobRead | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getJob(id).then(setJob, () => setError("Could not load this job."));
  }, [id]);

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
        <View style={styles.row}>
          {(job.skills ?? []).map((skill) => (
            <Chip key={skill.id}>{skill.skill.name}</Chip>
          ))}
        </View>
        <Text style={styles.body}>{job.description}</Text>
        {job.apply_url ? <Button title="Open application page" onPress={() => Linking.openURL(job.apply_url as string)} /> : null}
      </ScrollView>
    </SafeAreaView>
  );
}
