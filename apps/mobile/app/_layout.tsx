import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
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
      </Stack.Protected>
    </Stack>
  );
}

export default function RootLayout() {
  return (
    <SessionProvider>
      <StatusBar style="dark" />
      <RootStack />
    </SessionProvider>
  );
}
