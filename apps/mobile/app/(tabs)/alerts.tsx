import type { JobAlertRead, NotificationRead } from "@skillradar/shared";
import { useCallback, useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, ErrorText, Field, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { EMPTY_ALERT_FORM, toCriteria, validateAlert, type AlertForm } from "../../src/lib/alerts";
export default function Alerts() {
  const [alerts, setAlerts] = useState<JobAlertRead[] | null>(null);
  const [notifications, setNotifications] = useState<NotificationRead[]>([]);
  const [name, setName] = useState("");
  const [form, setForm] = useState<AlertForm>(EMPTY_ALERT_FORM);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const load = useCallback(() => {
    Promise.all([api.listAlerts(), api.listNotifications()]).then(
      ([alertRows, notificationRows]) => {
        setAlerts(alertRows);
        setNotifications(notificationRows);
      },
      () => setError("Could not load alerts."),
    );
  }, []);
  useEffect(load, [load]);
  function bind(key: keyof AlertForm, label: string) {
    return <Field label={label} value={form[key]} onChangeText={(value) => setForm({ ...form, [key]: value })} />;
  }
  async function create() {
    setError(null);
    const criteria = toCriteria(form);
    const problem = validateAlert(name, criteria);
    if (problem) return setError(problem);
    try {
      const created = await api.createAlert({ name: name.trim(), criteria });
      setAlerts((current) => [created, ...(current ?? [])]);
      setName("");
      setForm(EMPTY_ALERT_FORM);
    } catch {
      setError("Could not create the alert.");
    }
  }
  async function toggle(alert: JobAlertRead) {
    try {
      const updated = await api.updateAlert(alert.id, { is_active: !alert.is_active });
      setAlerts((current) => (current ?? []).map((row) => (row.id === alert.id ? updated : row)));
    } catch {
      setError("Could not update the alert.");
    }
  }
  async function remove(alert: JobAlertRead) {
    try {
      await api.deleteAlert(alert.id);
      setAlerts((current) => (current ?? []).filter((row) => row.id !== alert.id));
    } catch {
      setError("Could not delete the alert.");
    }
  }
  async function runNow() {
    setStatus(null);
    try {
      const result = await api.runAlertsNow();
      setStatus(`Run complete: ${result.created} new notification${result.created === 1 ? "" : "s"}.`);
      setNotifications(await api.listNotifications());
    } catch {
      setError("Could not run alerts.");
    }
  }
  async function markRead(item: NotificationRead) {
    try {
      const updated = await api.markNotificationRead(item.id);
      setNotifications((current) => current.map((row) => (row.id === item.id ? updated : row)));
    } catch {
      setError("Could not mark as read.");
    }
  }
  async function markAllRead() {
    try {
      await api.markAllNotificationsRead();
      const now = new Date().toISOString();
      setNotifications((current) => current.map((row) => ({ ...row, read_at: row.read_at ?? now })));
    } catch {
      setError("Could not mark all as read.");
    }
  }
  if (!alerts && !error) return <Loading />;
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Alerts</Text>
        {error ? <ErrorText>{error}</ErrorText> : null}
        {status ? <Text style={styles.muted}>{status}</Text> : null}
        <View style={styles.card}>
          <Field label="Alert name" value={name} onChangeText={setName} />
          {bind("keyword", "Keyword")}
          {bind("skills", "Skills (comma separated, all required)")}
          {bind("role_family", "Role family")}
          {bind("country", "Country")}
          {bind("city", "City")}
          {bind("remote_policy", "Remote policy")}
          {bind("min_match_score", "Minimum match (%)")}
          {bind("min_skillradar_score", "Minimum SkillRadar score")}
          <Button title="Create alert" onPress={create} />
        </View>
        <Button title="Run alerts now" variant="secondary" onPress={runNow} />
        {(alerts ?? []).map((alert) => (
          <View key={alert.id} style={styles.card}>
            <Text style={styles.heading}>{alert.name}</Text>
            <Text style={styles.muted}>{alert.is_active ? "Active" : "Paused"}</Text>
            <Button title={alert.is_active ? "Pause" : "Resume"} variant="secondary" onPress={() => toggle(alert)} />
            <Button title="Delete" variant="secondary" onPress={() => remove(alert)} />
          </View>
        ))}
        <Text style={styles.heading}>Notifications</Text>
        {notifications.length === 0 ? <Text style={styles.muted}>No notifications yet.</Text> : null}
        {notifications.length ? <Button title="Mark all as read" variant="secondary" onPress={markAllRead} /> : null}
        {notifications.map((item) => (
          <View key={item.id} style={styles.card}>
            <Text style={styles.heading}>{item.read_at ? item.title : `● ${item.title}`}</Text>
            {item.body ? <Text style={styles.body}>{item.body}</Text> : null}
            {!item.read_at ? <Button title="Mark read" variant="secondary" onPress={() => markRead(item)} /> : null}
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}
