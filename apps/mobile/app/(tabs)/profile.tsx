import type { ProfileOverview } from "@skillradar/shared";
import { Link } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { agentText, applicationsText, completenessText, fitPercent, pathText, salaryText } from "../../src/lib/profile";
import { ROLE_LABELS } from "../../src/lib/roles";
import { useSession } from "../../src/providers/session";
export default function Profile() {
  const { profile, signOut } = useSession();
  const isSeeker = profile?.role === "job_seeker";
  const [data, setData] = useState<ProfileOverview | null>(null);
  const [error, setError] = useState(false);
  const load = useCallback(() => {
    setError(false);
    api.getProfileOverview().then(setData).catch(() => setError(true));
  }, []);
  useEffect(() => {
    if (isSeeker) load();
  }, [isSeeker, load]);
  const salary = data ? salaryText(data.salary) : null;
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Profile</Text>
        <Text style={styles.body}>{profile?.display_name ?? "No name set"}</Text>
        <Text style={styles.body}>{profile?.email ?? ""}</Text>
        <Text style={styles.muted}>Role: {profile ? ROLE_LABELS[profile.role] : "unknown"}</Text>
        {isSeeker && !data && !error ? <Loading /> : null}
        {isSeeker && error ? (
          <View style={styles.card}>
            <ErrorText>Your profile could not be loaded.</ErrorText>
            <Button title="Try again" variant="secondary" onPress={load} />
          </View>
        ) : null}
        {data ? <Text style={styles.muted}>{completenessText(data)}</Text> : null}
        {data?.onboarding ? (
          <View style={styles.card}>
            <Text style={styles.heading}>Build your profile from your resume</Text>
            <Text style={styles.body}>Upload your resume on the website or in the Resume area to get skills, jobs and a learning plan.</Text>
            {data.next_actions.map((action) => <Text key={action.id} style={styles.body}>• {action.label}</Text>)}
          </View>
        ) : null}
        {data?.resume && data.snapshot ? (
          <>
            <View style={styles.card}>
              <Text style={styles.heading}>Career snapshot</Text>
              <Text style={styles.body}>{data.snapshot.summary}</Text>
              {data.snapshot.strengths.map((s) => <Text key={s} style={styles.muted}>• {s}</Text>)}
            </View>
            <View style={styles.card}>
              <Text style={styles.heading}>Skills</Text>
              <View style={styles.row}>{data.resume.strong_skills.map((s) => <Chip key={`s-${s}`}>{`✓ ${s}`}</Chip>)}</View>
              <View style={styles.row}>{data.resume.partial_skills.map((s) => <Chip key={`p-${s}`}>{`~ ${s}`}</Chip>)}</View>
              {data.resume.gaps.length > 0 ? <Text style={styles.muted}>Missing for jobs that fit you</Text> : null}
              <View style={styles.row}>{data.resume.gaps.map((s) => <Chip key={`g-${s}`}>{`+ ${s}`}</Chip>)}</View>
            </View>
            <Text style={styles.heading}>Recommended jobs</Text>
            {data.recommended_jobs.length === 0 ? <Text style={styles.muted}>No open jobs match your resume yet.</Text> : null}
            {data.recommended_jobs.map(({ job, fit, why }) => (
              <Link key={job.id} href={`/jobs/${job.id}`} style={styles.card}>
                <Text style={styles.body}>{job.title} · {fitPercent(fit)}</Text>
                <Text style={styles.muted}>{[job.company?.name, job.city].filter(Boolean).join(" · ")}{why[0] ? `\n${why[0]}` : ""}</Text>
              </Link>
            ))}
            {data.skills_to_build.length > 0 ? (
              <View style={styles.card}>
                <Text style={styles.heading}>Skills to build</Text>
                {data.skills_to_build.map((item) => (
                  <Text key={item.skill} style={styles.body}>{item.skill} ({item.jobs_asking} {item.basis === "target_roles" ? "open jobs in your target roles" : "of your matches"}){item.resources[0] ? `: ${item.resources[0].title} (${item.resources[0].provider})` : ""}</Text>
                ))}
              </View>
            ) : null}
            {data.career_paths.length > 0 ? (
              <View style={styles.card}>
                <Text style={styles.heading}>Career paths</Text>
                {data.career_paths.map((p) => <Text key={p.name} style={styles.body}>{pathText(p)}</Text>)}
              </View>
            ) : null}
            {salary ? <View style={styles.card}><Text style={styles.heading}>Salary vs market</Text><Text style={styles.body}>{salary}</Text></View> : null}
          </>
        ) : null}
        {data ? (
          <View style={styles.card}>
            <Text style={styles.heading}>Activity</Text>
            <Text style={styles.body}>Applications: {applicationsText(data.applications)}</Text>
            <Text style={styles.body}>Agent: {agentText(data.agent)}</Text>
            {!data.onboarding && data.next_actions.length > 0 ? <Text style={styles.muted}>Next: {data.next_actions.map((a) => a.label).join("; ")}</Text> : null}
          </View>
        ) : null}
        <Button title="Sign out" variant="secondary" onPress={signOut} />
      </ScrollView>
    </SafeAreaView>
  );
}
