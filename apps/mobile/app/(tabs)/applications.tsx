import type { ApplicationRead, ApplicationStatus } from "@skillradar/shared";
import { Link } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { groupByStatus, nextStatus, STATUS_LABELS } from "../../src/lib/applications";
export default function Applications() {
  const [items, setItems] = useState<ApplicationRead[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api.listApplications().then(setItems, () => setError("Could not load applications."));
  }, []);
  useEffect(load, [load]);
  async function move(item: ApplicationRead, status: ApplicationStatus) {
    setError(null);
    try {
      const updated = await api.updateApplication(item.id, { status });
      setItems((current) => (current ?? []).map((row) => (row.id === item.id ? { ...row, ...updated } : row)));
    } catch {
      setError("Could not update status.");
    }
  }
  async function remove(item: ApplicationRead) {
    setError(null);
    try {
      await api.deleteApplication(item.id);
      setItems((current) => (current ?? []).filter((row) => row.id !== item.id));
    } catch {
      setError("Could not delete.");
    }
  }
  if (!items && !error) return <Loading />;
  const groups = groupByStatus(items ?? []);
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Applications</Text>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {items && items.length === 0 ? <Text style={styles.muted}>Nothing tracked yet. Save a job from its detail page.</Text> : null}
        {groups.map((group) => (
          <View key={group.status} style={{ gap: 8 }}>
            <Text style={styles.heading}>{STATUS_LABELS[group.status]} ({group.items.length})</Text>
            {group.items.map((item) => {
              const next = nextStatus(item.status);
              return (
                <View key={item.id} style={styles.card}>
                  <Link href={`/jobs/${item.job_id}`} style={styles.heading}>{item.job.title}</Link>
                  <Text style={styles.muted}>{item.job.company_name ?? "Unknown company"}</Text>
                  {item.notes ? <Text style={styles.body}>{item.notes}</Text> : null}
                  <View style={styles.row}>
                    <Chip>{STATUS_LABELS[item.status]}</Chip>
                  </View>
                  {next ? <Button title={`Move to ${STATUS_LABELS[next]}`} onPress={() => move(item, next)} /> : null}
                  {item.status !== "rejected" && item.status !== "offer" ? (
                    <Button title="Mark rejected" variant="secondary" onPress={() => move(item, "rejected")} />
                  ) : null}
                  <Button title="Delete" variant="secondary" onPress={() => remove(item)} />
                </View>
              );
            })}
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}
