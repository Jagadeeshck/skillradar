import type { CompanyProfile } from "@skillradar/shared";
import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { remoteText, reviewText } from "../../src/lib/companies";
import { formatSalary } from "../../src/lib/insights";
// A simple read-only profile. Writing a review is on the web.
export default function CompanyDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.getCompanyProfile(Number(id)).then(setProfile, () => setError("Could not load this company."));
  }, [id]);
  if (error) return <ErrorText>{error}</ErrorText>;
  if (!profile) return <Loading />;
  const salary = profile.salary[0];
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>{profile.name}</Text>
        <Text style={styles.muted}>{[profile.industry, profile.hq_country].filter(Boolean).join(" · ")}</Text>
        <View style={styles.card}>
          <Text style={styles.heading}>{`${profile.open_jobs} open jobs`}</Text>
          <Text style={styles.muted}>{remoteText(profile.work_mode_share.remote ?? 0)}</Text>
          {salary ? <Text style={styles.body}>{`Median ${formatSalary(salary.median, salary.currency)} (${salary.sample_size} jobs)`}</Text> : null}
        </View>
        <View style={styles.card}>
          <Text style={styles.heading}>Top skills</Text>
          <View style={styles.row}>{profile.top_skills.map((skill) => <Chip key={skill.name}>{`${skill.name} · ${skill.count}`}</Chip>)}</View>
        </View>
        <View style={styles.card}>
          <Text style={styles.heading}>Benefits</Text>
          {profile.benefits.length === 0 ? <Text style={styles.muted}>None stated in current job descriptions.</Text> : null}
          {profile.benefits.map((benefit) => <Text key={benefit.key} style={styles.body}>{`${benefit.label} (${benefit.jobs} jobs)`}</Text>)}
        </View>
        <View style={styles.card}>
          <Text style={styles.heading}>Employee reviews</Text>
          <Text style={styles.muted}>{reviewText(profile.reviews)}</Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}
