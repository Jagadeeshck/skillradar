import { ApiError, type SkillDemandResponse, type StudyPlanRead } from "@skillradar/shared";
import { useEffect, useState } from "react";
import { Linking, SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, ErrorText, Field, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { REGION_OPTIONS } from "../../src/lib/insights";
import { clampInt, demandLabel, planItemLabel, sortGap } from "../../src/lib/skills";

export default function Skills() {
  const [region, setRegion] = useState<string>("all");
  const [data, setData] = useState<SkillDemandResponse | null>(null);
  const [noResume, setNoResume] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadedRegion, setLoadedRegion] = useState<string | null>(null);
  const [weeks, setWeeks] = useState("6");
  const [hours, setHours] = useState("5");
  const [plan, setPlan] = useState<StudyPlanRead | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.getSkillDemand({ region, top_n: 50 }).then(
      (result) => {
        if (cancelled) return;
        setData(result);
        setNoResume(false);
        setError(null);
        setLoadedRegion(region);
      },
      (e: unknown) => {
        if (cancelled) return;
        if (e instanceof ApiError && e.status === 404) setNoResume(true);
        else setError("Could not load skill demand.");
        setLoadedRegion(region);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [region]);

  async function createPlan() {
    setBusy(true);
    setError(null);
    try {
      setPlan(await api.createStudyPlan({ weeks: clampInt(weeks, 2, 12, 6), hours_per_week: clampInt(hours, 1, 40, 5), free_only: true, use_ai: true }));
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? "Upload a resume first." : "Could not create the study plan.");
    } finally {
      setBusy(false);
    }
  }

  if (loadedRegion === null && !error) return <Loading />;

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Skills</Text>
        <View style={styles.row}>
          {REGION_OPTIONS.map((option) => (
            <Button key={option.value} title={option.label} variant={region === option.value ? "primary" : "secondary"} onPress={() => setRegion(option.value)} />
          ))}
        </View>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {noResume ? <Text style={styles.muted}>Upload a resume on the Resume tab to see skill demand.</Text> : null}
        {data && !noResume ? (
          <>
            <View style={styles.card}>
              <Text style={styles.heading}>Demand</Text>
              <Text style={styles.muted}>{`Across ${data.matched_jobs_count} matching jobs`}</Text>
              {data.skills.slice(0, 10).map((item) => (
                <Text key={item.skill} style={styles.body}>{demandLabel(item)}</Text>
              ))}
            </View>
            <View style={styles.card}>
              <Text style={styles.heading}>Your gaps</Text>
              {data.gap.length === 0 ? <Text style={styles.muted}>No gaps found.</Text> : null}
              {sortGap(data.gap).slice(0, 10).map((item) => (
                <Text key={item.skill} style={styles.body}>{demandLabel(item)}</Text>
              ))}
            </View>
            <View style={styles.card}>
              <Text style={styles.heading}>Study plan</Text>
              <Field label="Weeks (2 to 12)" keyboardType="number-pad" value={weeks} onChangeText={setWeeks} />
              <Field label="Hours per week (1 to 40)" keyboardType="number-pad" value={hours} onChangeText={setHours} />
              <Button title={busy ? "Creating..." : "Create free study plan"} onPress={createPlan} disabled={busy} />
            </View>
          </>
        ) : null}
        {plan ? (
          <View style={styles.card}>
            <Text style={styles.heading}>{plan.title}</Text>
            {plan.plan.weeks.map((week) => (
              <View key={week.week}>
                <Text style={styles.body}>{`Week ${week.week} · ${week.hours} h · ${week.focus.join(", ")}`}</Text>
                {week.items.map((item, index) => (
                  <Text
                    key={`${item.resource_id ?? "s"}-${index}`}
                    style={styles.muted}
                    onPress={item.url && !item.is_suggestion ? () => Linking.openURL(item.url as string) : undefined}
                  >
                    {`• ${planItemLabel(item)}`}
                  </Text>
                ))}
              </View>
            ))}
            {plan.plan.uncovered_skills.length ? <Text style={styles.muted}>{`No resource yet: ${plan.plan.uncovered_skills.join(", ")}`}</Text> : null}
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}
