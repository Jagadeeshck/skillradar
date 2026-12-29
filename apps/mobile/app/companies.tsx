import type { CompanyListItem } from "@skillradar/shared";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { FlatList, Pressable, SafeAreaView, Text, View } from "react-native";
import { Button, ErrorText, Field, Loading, styles } from "../src/components/ui";
import { api } from "../src/lib/api";
import { appendUnique, companyListQuery, companySubtitle, COUNTRY_CHIPS, reviewText } from "../src/lib/companies";
const PAGE = 30;
// Lighter than the web page: a searchable list with a country chip. The map and the skill network are web only.
export default function Companies() {
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [country, setCountry] = useState("");
  const [items, setItems] = useState<CompanyListItem[]>([]);
  const [loaded, setLoaded] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const key = `${search}|${country}`;
  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      api.listCompanies(companyListQuery(search, country)).then(
        (page) => {
          if (cancelled) return;
          setItems(page);
          setMore(page.length === PAGE);
          setError(null);
          setLoaded(key);
        },
        () => {
          if (cancelled) return;
          setError("Could not load companies.");
          setLoaded(key);
        },
      );
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [search, country, key]);
  async function loadMore() {
    try {
      const page = await api.listCompanies(companyListQuery(search, country, items.length));
      setItems((current) => appendUnique(current, page));
      setMore(page.length === PAGE);
    } catch {
      setError("Could not load more companies.");
    }
  }
  return (
    <SafeAreaView style={styles.screen}>
      <FlatList
        contentContainerStyle={styles.content}
        data={items}
        keyExtractor={(item) => String(item.id)}
        ListHeaderComponent={
          <View>
            <Text style={styles.title}>Companies</Text>
            <Field label="Search" value={search} onChangeText={setSearch} autoCapitalize="none" />
            <View style={styles.row}>
              {COUNTRY_CHIPS.map((chip) => (
                <Button key={chip.value || "all"} title={chip.label} variant={country === chip.value ? "primary" : "secondary"} onPress={() => setCountry(chip.value)} />
              ))}
            </View>
            {error ? <ErrorText>{error}</ErrorText> : null}
            {loaded !== key && items.length === 0 && !error ? <Loading /> : null}
          </View>
        }
        renderItem={({ item }) => (
          <Pressable style={styles.card} accessibilityRole="button" onPress={() => router.push(`/companies/${item.id}`)}>
            <Text style={styles.heading}>{item.name}</Text>
            <Text style={styles.muted}>{companySubtitle(item)}</Text>
            <Text style={styles.muted}>{reviewText(item.reviews)}</Text>
          </Pressable>
        )}
        ListEmptyComponent={loaded === key && !error ? <Text style={styles.muted}>No companies match.</Text> : undefined}
        ListFooterComponent={more ? <Button title="Show more" variant="secondary" onPress={loadMore} /> : undefined}
      />
    </SafeAreaView>
  );
}
