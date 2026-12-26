import type { JobRead } from "@skillradar/shared";
import { useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { FlatList, Pressable, SafeAreaView, Text } from "react-native";
import { Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { isMockOrigin } from "../../src/lib/insights";

export default function Jobs() {
  const router = useRouter();
  const [jobs, setJobs] = useState<JobRead[] | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setJobs(await api.listJobs());
    } catch {
      setError("Could not load jobs. Check that the API is reachable.");
      setJobs((current) => current ?? []);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function onRefresh() {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  }

  if (!jobs) return <Loading />;

  return (
    <SafeAreaView style={styles.screen}>
      <FlatList
        contentContainerStyle={styles.content}
        data={jobs}
        keyExtractor={(job) => String(job.id)}
        refreshing={refreshing}
        onRefresh={onRefresh}
        ListHeaderComponent={error ? <ErrorText>{error}</ErrorText> : undefined}
        ListEmptyComponent={error ? undefined : <Text style={styles.muted}>No jobs yet.</Text>}
        renderItem={({ item }) => (
          <Pressable style={styles.card} onPress={() => router.push(`/jobs/${item.id}`)}>
            <Text style={styles.heading}>{item.title}</Text>
            <Text style={styles.body}>{item.company?.name ?? "Unknown company"}</Text>
            <Text style={styles.muted}>
              {[item.city, item.country, item.remote_policy].filter(Boolean).join(" · ") || "Location not listed"}
            </Text>
            <Text style={styles.muted}>Score {item.skillradar_score}</Text>
            {isMockOrigin(item.data_origin) ? <Chip>Mock data</Chip> : null}
          </Pressable>
        )}
      />
    </SafeAreaView>
  );
}
