import { ApiError, type SignupRole } from "@skillradar/shared";
import { Link } from "expo-router";
import { useState } from "react";
import { SafeAreaView, ScrollView, Text } from "react-native";
import { RolePicker } from "../../src/components/role-picker";
import { Button, ErrorText, Field, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { supabase } from "../../src/lib/supabase";

export default function SignUp() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<SignupRole>("job_seeker");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError(null);
    setNotice(null);
    const { data, error: authError } = await supabase.auth.signUp({ email: email.trim(), password });
    if (authError) {
      setError(authError.message);
    } else if (data.session) {
      try {
        await api.registerMe({ role, display_name: displayName.trim() || null });
        // The session provider reloads the profile on the auth event; reload once more after registering.
        await supabase.auth.refreshSession();
      } catch (e) {
        setError(e instanceof ApiError ? `Could not save your role (${e.status})` : "Could not save your role");
      }
    } else {
      setNotice("Check your email to confirm your account, then sign in and choose your role.");
    }
    setBusy(false);
  }

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Create your account</Text>
        <Field label="Name (optional)" value={displayName} onChangeText={setDisplayName} autoCapitalize="words" />
        <Field label="Email" value={email} onChangeText={setEmail} keyboardType="email-address" autoComplete="email" />
        <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" />
        <Text style={styles.label}>I am a</Text>
        <RolePicker value={role} onChange={setRole} />
        {error ? <ErrorText>{error}</ErrorText> : null}
        {notice ? <Text style={styles.body}>{notice}</Text> : null}
        <Button title={busy ? "Creating..." : "Sign up"} onPress={submit} disabled={busy || !email || !password} />
        <Link href="/sign-in" style={styles.body}>
          Already have an account? Sign in
        </Link>
      </ScrollView>
    </SafeAreaView>
  );
}
