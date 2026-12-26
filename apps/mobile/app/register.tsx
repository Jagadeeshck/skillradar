import { ApiError, type SignupRole } from "@skillradar/shared";
import { useState } from "react";
import { SafeAreaView, ScrollView, Text } from "react-native";
import { RolePicker } from "../src/components/role-picker";
import { Button, ErrorText, Field, styles } from "../src/components/ui";
import { api } from "../src/lib/api";
import { useSession } from "../src/providers/session";

/** Shown when a signed-in user has no role yet (for example after email confirmation). */
export default function Register() {
  const { refreshProfile, signOut } = useSession();
  const [role, setRole] = useState<SignupRole>("job_seeker");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await api.registerMe({ role, display_name: displayName.trim() || null });
      await refreshProfile();
    } catch (e) {
      setError(e instanceof ApiError ? `Could not save your role (${e.status})` : "Could not save your role");
    }
    setBusy(false);
  }

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Choose your role</Text>
        <Text style={styles.muted}>Your role cannot be changed later.</Text>
        <Field label="Name (optional)" value={displayName} onChangeText={setDisplayName} autoCapitalize="words" />
        <RolePicker value={role} onChange={setRole} />
        {error ? <ErrorText>{error}</ErrorText> : null}
        <Button title={busy ? "Saving..." : "Continue"} onPress={submit} disabled={busy} />
        <Button title="Sign out" variant="secondary" onPress={signOut} />
      </ScrollView>
    </SafeAreaView>
  );
}
