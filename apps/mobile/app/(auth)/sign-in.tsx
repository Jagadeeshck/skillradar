import { Link } from "expo-router";
import { useState } from "react";
import { SafeAreaView, ScrollView, Text } from "react-native";
import { Button, ErrorText, Field, styles } from "../../src/components/ui";
import { supabase } from "../../src/lib/supabase";

export default function SignIn() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError(null);
    const { error: authError } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    if (authError) setError(authError.message);
    setBusy(false);
  }

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Sign in to SkillRadar</Text>
        <Field label="Email" value={email} onChangeText={setEmail} keyboardType="email-address" autoComplete="email" />
        <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" />
        {error ? <ErrorText>{error}</ErrorText> : null}
        <Button title={busy ? "Signing in..." : "Sign in"} onPress={submit} disabled={busy || !email || !password} />
        <Link href="/sign-up" style={styles.body}>
          No account? Sign up
        </Link>
      </ScrollView>
    </SafeAreaView>
  );
}
