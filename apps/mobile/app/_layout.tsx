import { DarkTheme, DefaultTheme, Stack, ThemeProvider } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useColorScheme } from "react-native";
import { getPalette } from "../src/lib/theme";
import { Loading } from "../src/components/ui";
import { SessionProvider, useSession } from "../src/providers/session";

function RootStack() {
  const { loading, session, profile } = useSession();
  if (loading) return <Loading />;
  const signedIn = !!session;
  const registered = signedIn && !!profile;
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Protected guard={!signedIn}>
        <Stack.Screen name="(auth)" />
      </Stack.Protected>
      <Stack.Protected guard={signedIn && !registered}>
        <Stack.Screen name="register" />
      </Stack.Protected>
      <Stack.Protected guard={registered}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="jobs/[id]" options={{ headerShown: true, title: "Job" }} />
        <Stack.Screen name="resume/versions" options={{ headerShown: true, title: "CV versions" }} />
        <Stack.Screen name="interview/[id]" options={{ headerShown: true, title: "Interview preparation" }} />
        <Stack.Screen name="agent/[id]" options={{ headerShown: true, title: "Review job" }} />
        <Stack.Screen name="agent/settings" options={{ headerShown: true, title: "Agent settings" }} />
        <Stack.Screen name="companies" options={{ headerShown: true, title: "Companies" }} />
        <Stack.Screen name="companies/[id]" options={{ headerShown: true, title: "Company" }} />
        <Stack.Screen name="graph" options={{ headerShown: true, title: "Skill network" }} />
      </Stack.Protected>
    </Stack>
  );
}

export default function RootLayout() {
  const scheme = useColorScheme() === "dark" ? "dark" : "light";
  const colors = getPalette(scheme);
  const base = scheme === "dark" ? DarkTheme : DefaultTheme;
  const navTheme = { ...base, colors: { ...base.colors, primary: colors.primary, background: colors.background, card: colors.card, text: colors.foreground, border: colors.border, notification: colors.danger } };
  return (
    // Keyed on the scheme so every screen re-reads its colours when the OS theme changes.
    <ThemeProvider key={scheme} value={navTheme}>
      <SessionProvider>
        <StatusBar style="auto" />
        <RootStack />
      </SessionProvider>
    </ThemeProvider>
  );
}
