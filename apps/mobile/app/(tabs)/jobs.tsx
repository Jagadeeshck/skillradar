import type { JobRead } from "@skillradar/shared";
import { useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { FlatList, Pressable, SafeAreaView, Text } from "react-native";
import { Button, Chip, ErrorText, Field, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { isMockOrigin } from "../../src/lib/insights";

export default function Jobs() {
  const router = useRouter();
  const [jobs, setJobs] = useState<JobRead[] | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"hybrid" | "keyword" | null>(null);
  const [semanticIds, setSemanticIds] = useState<Set<number>>(new Set());

  const load = useCallback(async (text = "") => {
    setError(null);
    try {
      if (text.trim()) {
        // Natural-language search: hybrid when the server has the embedding model, keyword otherwise.
        const result = await api.searchJobs({ q: text.trim(), limit: 50 });
        setJobs(result.items.map((hit) => hit.job));
        setMode(result.mode);
        setSemanticIds(new Set(result.items.filter((hit) => hit.match_type !== "keyword").map((hit) => hit.job.id)));
      } else {
        setJobs(await api.listJobs());
        setMode(null);
        setSemanticIds(new Set());
      }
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
    await load(query);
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
        ListHeaderComponent={
          <>
            <Field label="Describe the job you want" value={query} onChangeText={setQuery} />
            <Button title="Search" onPress={() => void load(query)} />
            {mode ? <Chip>{mode === "hybrid" ? "Hybrid search" : "Keyword only"}</Chip> : null}
            {error ? <ErrorText>{error}</ErrorText> : null}
          </>
        }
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
            {semanticIds.has(item.id) ? <Chip>Semantic match</Chip> : null}
          </Pressable>
        )}
      />
    </SafeAreaView>
  );
}
