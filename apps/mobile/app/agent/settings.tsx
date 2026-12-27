import type { AgentPreferencesRead, NotificationSettingsRead } from "@skillradar/shared";
import { useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Switch, Text, View } from "react-native";
import { Button, ErrorText, Field, Loading, styles } from "../../src/components/ui";
import { NOTIFICATION_KIND_LABELS, formatList, normaliseTime, preferencesPatch } from "../../src/lib/agent";
import { api } from "../../src/lib/api";
import { PUSH_STATUS_TEXT, registerForPush, type PushStatus } from "../../src/lib/push";

function SwitchRow({ label, value, onChange }: { label: string; value: boolean; onChange: (value: boolean) => void }) {
  return (
    <View style={[styles.row, { alignItems: "center", justifyContent: "space-between" }]}>
      <Text style={[styles.body, { flex: 1 }]}>{label}</Text>
      <Switch value={value} onValueChange={onChange} />
    </View>
  );
}

export default function AgentSettings() {
  const [prefs, setPrefs] = useState<AgentPreferencesRead | null>(null);
  const [notify, setNotify] = useState<NotificationSettingsRead | null>(null);
  const [edits, setEdits] = useState({ titles: "", countries: "", salaryFloor: "", shortlistSize: "5" });
  const [quiet, setQuiet] = useState({ start: "", end: "" });
  const [pushStatus, setPushStatus] = useState<PushStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([api.getAgentPreferences(), api.getNotificationSettings()]).then(
      ([p, n]) => {
        setPrefs(p);
        setNotify(n);
        setEdits({ titles: formatList(p.titles), countries: formatList(p.countries), salaryFloor: p.salary_floor === null ? "" : String(p.salary_floor), shortlistSize: String(p.shortlist_size) });
        setQuiet({ start: n.quiet_start?.slice(0, 5) ?? "", end: n.quiet_end?.slice(0, 5) ?? "" });
      },
      () => setError("Could not load settings."),
    );
  }, []);

  if (!prefs || !notify) return error ? <SafeAreaView style={styles.screen}><Text style={styles.content}>{error}</Text></SafeAreaView> : <Loading />;

  async function savePreferences() {
    if (!prefs) return;
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      setPrefs(await api.patchAgentPreferences(preferencesPatch(prefs, edits)));
      setNote("Preferences saved.");
    } catch {
      setError("Could not save preferences. Check the country codes and salary.");
    }
    setBusy(false);
  }

  async function saveNotifications() {
    if (!notify) return;
    const start = normaliseTime(quiet.start);
    const end = normaliseTime(quiet.end);
    if (start === "invalid" || end === "invalid") {
      setError("Quiet hours must look like 22:00.");
      return;
    }
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      setNotify(await api.putNotificationSettings({ ...notify, quiet_start: start, quiet_end: end }));
      setNote("Notification settings saved.");
    } catch {
      setError("Could not save notification settings.");
    }
    setBusy(false);
  }

  async function enablePush() {
    setBusy(true);
    setPushStatus((await registerForPush(api)).status);
    setBusy(false);
  }

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {note ? <Text style={styles.body}>{note}</Text> : null}
        <Text style={styles.heading}>Preferences</Text>
        <Text style={styles.muted}>More options (work mode, seniority, profile answers) are in the web app.</Text>
        <SwitchRow label="Agent turned on" value={prefs.enabled} onChange={(enabled) => setPrefs({ ...prefs, enabled })} />
        <Field label="Job titles (comma separated)" value={edits.titles} autoCapitalize="words" onChangeText={(titles) => setEdits({ ...edits, titles })} />
        <Field label="Countries (codes such as GB, IE)" value={edits.countries} autoCapitalize="characters" onChangeText={(countries) => setEdits({ ...edits, countries })} />
        <Field label="Minimum yearly salary" value={edits.salaryFloor} keyboardType="numeric" onChangeText={(salaryFloor) => setEdits({ ...edits, salaryFloor })} />
        <Field label="Jobs per day (1 to 10)" value={edits.shortlistSize} keyboardType="numeric" onChangeText={(shortlistSize) => setEdits({ ...edits, shortlistSize })} />
        <Button title="Save preferences" onPress={savePreferences} disabled={busy} />

        <Text style={styles.heading}>Notifications</Text>
        <SwitchRow label="In-app notifications" value={notify.in_app_enabled} onChange={(in_app_enabled) => setNotify({ ...notify, in_app_enabled })} />
        <SwitchRow label="Push notifications" value={notify.push_enabled} onChange={(push_enabled) => setNotify({ ...notify, push_enabled })} />
        {Object.entries(NOTIFICATION_KIND_LABELS).map(([kind, label]) => (
          <SwitchRow key={kind} label={label} value={notify.kinds[kind] !== false} onChange={(on) => setNotify({ ...notify, kinds: { ...notify.kinds, [kind]: on } })} />
        ))}
        <Field label="Quiet hours start (for example 22:00)" value={quiet.start} onChangeText={(start) => setQuiet({ ...quiet, start })} />
        <Field label="Quiet hours end (for example 07:00)" value={quiet.end} onChangeText={(end) => setQuiet({ ...quiet, end })} />
        <Text style={styles.muted}>Push messages sent during quiet hours wait until they end. Time zone: {notify.timezone}.</Text>
        <Button title="Save notification settings" onPress={saveNotifications} disabled={busy} />

        <Text style={styles.heading}>Push on this phone</Text>
        <Text style={styles.body}>{pushStatus ? PUSH_STATUS_TEXT[pushStatus] : "Not registered yet."}</Text>
        <Button title="Turn on push for this phone" variant="secondary" onPress={enablePush} disabled={busy} />
      </ScrollView>
    </SafeAreaView>
  );
}
