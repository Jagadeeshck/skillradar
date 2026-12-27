import { ApiError, type AgentActivityRead, type AgentDashboard, type AgentItemRead, type AgentOutcomes } from "@skillradar/shared";
import { Link } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, Loading, styles } from "../../src/components/ui";
import { itemSubtitle, percent, queueSummary, runErrorMessage, whyPicked } from "../../src/lib/agent";
import { api } from "../../src/lib/api";

export default function Agent() {
  const [dashboard, setDashboard] = useState<AgentDashboard | null>(null);
  const [pending, setPending] = useState<AgentItemRead[]>([]);
  const [activity, setActivity] = useState<AgentActivityRead[]>([]);
  const [outcomes, setOutcomes] = useState<AgentOutcomes | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [dash, queue, log, stats] = await Promise.all([api.getAgentDashboard(), api.getAgentQueue("pending"), api.getAgentActivity(8), api.getAgentOutcomes()]);
      setDashboard(dash);
      setPending(queue);
      setActivity(log);
      setOutcomes(stats);
    } catch {
      setError("Could not load the agent.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function runNow() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await api.runAgentShortlist();
      setNotice(result.skipped_reason ? `Nothing added: ${result.skipped_reason.replace(/_/g, " ")}.` : `${result.created} new job(s) shortlisted.`);
      await load();
    } catch (e) {
      setError(runErrorMessage(e instanceof ApiError ? e.status : undefined));
    }
    setBusy(false);
  }

  async function togglePause() {
    if (!dashboard) return;
    setBusy(true);
    setError(null);
    try {
      await api.patchAgentPreferences({ paused: !dashboard.paused });
      await load();
    } catch {
      setError("Could not change the agent state.");
    }
    setBusy(false);
  }

  if (!dashboard && !error) return <Loading />;

  const outcomeRows = outcomes?.by_role_family ?? [];

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Agent</Text>
        <Text style={styles.muted}>Picks jobs for you each day and prepares your application. You review, approve and apply yourself. Nothing is sent for you.</Text>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {notice ? <Text style={styles.body}>{notice}</Text> : null}
        {dashboard ? (
          <>
            <View style={styles.card}>
              <Text style={styles.heading}>{dashboard.paused ? "Paused" : dashboard.enabled ? "Running" : "Turned off"}</Text>
              <Text style={styles.muted}>{queueSummary(dashboard.queue)}</Text>
              <Text style={styles.muted}>Manual runs left today: {dashboard.manual_runs_left}. Last shortlist: {dashboard.last_shortlist_on ?? "never"}.</Text>
              <Button title="Run now" onPress={runNow} disabled={busy || dashboard.paused || dashboard.manual_runs_left === 0} />
              <Button title={dashboard.paused ? "Resume agent" : "Pause agent"} variant="secondary" onPress={togglePause} disabled={busy} />
              <Link href="/agent/settings" style={styles.heading}>Agent settings</Link>
            </View>
            <Text style={styles.heading}>Shortlist to review ({pending.length})</Text>
            {pending.length === 0 ? <Text style={styles.muted}>Nothing waiting. Choose Run now, or check your preferences in settings.</Text> : null}
            {pending.map((item) => (
              <View key={item.id} style={styles.card}>
                <Link href={`/agent/${item.id}`} style={styles.heading}>{item.job.title}</Link>
                <Text style={styles.muted}>{itemSubtitle(item)}</Text>
                {whyPicked(item) ? <Text style={styles.body}>{whyPicked(item)}</Text> : null}
                <View style={styles.row}>
                  <Chip>Score {item.score}</Chip>
                  {item.pack?.needs_input?.length ? <Chip>{item.pack.needs_input.length} need your input</Chip> : null}
                </View>
              </View>
            ))}
            <Text style={styles.heading}>Pipeline</Text>
            <View style={styles.row}>
              {Object.entries(dashboard.pipeline).map(([state, count]) => <Chip key={state}>{state} {String(count)}</Chip>)}
            </View>
            <Text style={styles.heading}>Outcomes by role family</Text>
            {outcomeRows.length === 0 ? <Text style={styles.muted}>Appears after you mark applications as applied.</Text> : null}
            {outcomeRows.map((row) => (
              <Text key={row.group} style={styles.body}>{row.group}: {row.applied} applied, response {percent(row.response_rate)}, interview {percent(row.interview_rate)}</Text>
            ))}
            <Text style={styles.heading}>Recent activity</Text>
            {activity.length === 0 ? <Text style={styles.muted}>No activity yet.</Text> : null}
            {activity.map((row) => (
              <Text key={row.id} style={styles.muted}>{new Date(row.created_at).toLocaleDateString()} · {row.kind.replace(/_/g, " ")}{typeof row.detail?.title === "string" ? `: ${row.detail.title}` : ""}</Text>
            ))}
          </>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}
