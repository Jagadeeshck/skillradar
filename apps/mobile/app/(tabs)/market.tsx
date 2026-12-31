import { formatPercent, formatPointChange, type InsightJobList, type InsightsOverview, type SalaryResponse, type TopCompaniesResponse, type TrendResponse } from "@skillradar/shared";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { jobSalaryText, REGION_OPTIONS, salaryItemText } from "../../src/lib/insights";

type MarketData = {
  overview: InsightsOverview;
  skills: TrendResponse;
  hot: InsightJobList;
  salaries: SalaryResponse;
  companies: TopCompaniesResponse;
};

// Lighter than the web page: five sections with five items each. Remote and contract counts come from the overview.
export default function Market() {
  const router = useRouter();
  const [region, setRegion] = useState<string>("all");
  const [data, setData] = useState<MarketData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedRegion, setLoadedRegion] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api.getInsightsOverview({ region }),
      api.getSkillTrends({ region, limit: 5 }),
      api.getHotJobs({ region, limit: 5 }),
      api.getSalaries({ region, group_by: "role", limit: 5 }),
      api.getTopCompanies({ region, limit: 5 }),
    ]).then(
      ([overview, skills, hot, salaries, companies]) => {
        if (cancelled) return;
        setData({ overview, skills, hot, salaries, companies });
        setError(null);
        setLoadedRegion(region);
      },
      () => {
        if (cancelled) return;
        setError("Could not load market data.");
        setLoadedRegion(region);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [region]);

  const loading = loadedRegion !== region;
  if (loading && !data) return <Loading />;
  const empty = data !== null && data.overview.data_status.real_jobs_count === 0;
  const attribution = data?.overview.data_status.attribution ?? [];

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Market</Text>
        <View style={styles.row}>
          {REGION_OPTIONS.map((option) => (
            <Button key={option.value} title={option.label} variant={region === option.value ? "primary" : "secondary"} onPress={() => setRegion(option.value)} />
          ))}
        </View>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {empty ? <Text style={styles.muted}>No real jobs for this region yet.</Text> : null}
        {data && !empty ? (
          <>
            <View style={styles.card}>
              <Text style={styles.heading}>{data.overview.open_jobs} open jobs</Text>
              <Text style={styles.muted}>
                {`${data.overview.new_last_7_days} new this week`}
              </Text>
              <Text style={styles.muted}>
                {`Remote ${data.overview.remote_jobs} (${formatPercent(data.overview.remote_share)}) · Contract ${data.overview.contract_jobs} (${formatPercent(data.overview.contract_share)}) · Salary stated ${formatPercent(data.overview.salary_disclosed_share)}`}
              </Text>
            </View>
            <View style={styles.card}>
              <Text style={styles.heading}>Skills in demand</Text>
              <Text style={styles.muted}>{data.skills.label}</Text>
              {data.skills.items.map((item) => (
                <Text key={item.name} style={styles.body}>{`${item.name}: ${formatPercent(item.current_share)}${data.skills.trend_available && item.change_pp != null ? ` (${formatPointChange(item.change_pp)})` : ""}`}</Text>
              ))}
            </View>
            <View style={styles.card}>
              <Text style={styles.heading}>Hot jobs</Text>
              {data.hot.items.map((job) => (
                <Pressable key={job.id} onPress={() => router.push(`/jobs/${job.id}`)}>
                  <Text style={styles.body}>{job.title}</Text>
                  <Text style={styles.muted}>{[job.company, job.city, jobSalaryText(job)].filter(Boolean).join(" · ")}</Text>
                </Pressable>
              ))}
            </View>
            <View style={styles.card}>
              <Text style={styles.heading}>Salary by role</Text>
              {data.salaries.items.map((item) => (
                <View key={`${item.group}-${item.currency}`}>
                  <Text style={styles.body}>{item.group}</Text>
                  <Text style={styles.muted}>{salaryItemText(item, data.salaries.min_sample)}</Text>
                </View>
              ))}
            </View>
            <View style={styles.card}>
              <Text style={styles.heading}>Top hiring companies</Text>
              <Button title="Browse all companies" variant="secondary" onPress={() => router.push("/companies")} />
              <View style={styles.row}>
                {data.companies.items.map((item) => (
                  <Chip key={item.company}>{`${item.company} · ${item.open_jobs}`}</Chip>
                ))}
              </View>
            </View>
          </>
        ) : null}
        <Text style={styles.muted}>
          {`Updated ${data?.overview.data_status.last_ingested_at ? new Date(data.overview.data_status.last_ingested_at).toLocaleDateString("en-GB") : "unknown"}. Real jobs only.`}
        </Text>
        {attribution.map((entry) => (
          <Text key={entry.url} style={styles.muted}>{entry.text}</Text>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}
