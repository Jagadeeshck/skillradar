import { ApiError, type CandidateSearchHit } from "@skillradar/shared";
import { useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, Field, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { describeSearchError, EMPTY_SEARCH_FORM, hitSubtitle, toSearchRequest, type SearchForm } from "../../src/lib/people-search";

export default function Search() {
  const [form, setForm] = useState<SearchForm>(EMPTY_SEARCH_FORM);
  const [hits, setHits] = useState<CandidateSearchHit[] | null>(null);
  const [total, setTotal] = useState(0);
  const [next, setNext] = useState<unknown[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(searchAfter: unknown[] | null) {
    setError(null);
    setBusy(true);
    try {
      const result = await api.searchCandidates(toSearchRequest(form, searchAfter));
      const page = result.hits ?? [];
      setHits((current) => (searchAfter && current ? [...current, ...page] : page));
      setTotal(result.total);
      setNext(result.next_search_after ?? null);
    } catch (caught) {
      setError(describeSearchError(caught instanceof ApiError ? caught.status : undefined));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Candidate search</Text>
        <View style={styles.card}>
          <Field label="Keyword" value={form.keyword} onChangeText={(keyword) => setForm({ ...form, keyword })} />
          <Field label="Skills (comma separated, all required)" value={form.skills} onChangeText={(skills) => setForm({ ...form, skills })} />
          <Field label="Country" value={form.country} onChangeText={(country) => setForm({ ...form, country })} />
          <Button title={busy ? "Searching…" : "Search"} disabled={busy} onPress={() => run(null)} />
        </View>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {hits ? <Text style={styles.muted}>{total} candidates (synthetic data)</Text> : null}
        {(hits ?? []).map((hit) => (
          <View key={hit.candidate_id} style={styles.card}>
            <Text style={styles.heading}>{hit.display_name ?? hit.candidate_id}</Text>
            {hit.headline ? <Text style={styles.body}>{hit.headline}</Text> : null}
            <Text style={styles.muted}>{hitSubtitle(hit)}</Text>
            <View style={styles.row}>
              {(hit.skills ?? []).slice(0, 6).map((skill) => (
                <Chip key={skill}>{skill}</Chip>
              ))}
            </View>
          </View>
        ))}
        {hits && hits.length === 0 && !error ? <Text style={styles.muted}>No candidates match.</Text> : null}
        {next ? <Button title="Next page" variant="secondary" disabled={busy} onPress={() => run(next)} /> : null}
      </ScrollView>
    </SafeAreaView>
  );
}
