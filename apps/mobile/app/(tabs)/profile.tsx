import { SafeAreaView, ScrollView, Text } from "react-native";
import { Button, styles } from "../../src/components/ui";
import { ROLE_LABELS } from "../../src/lib/roles";
import { useSession } from "../../src/providers/session";

export default function Profile() {
  const { profile, signOut } = useSession();
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Profile</Text>
        <Text style={styles.body}>{profile?.display_name ?? "No name set"}</Text>
        <Text style={styles.body}>{profile?.email ?? ""}</Text>
        <Text style={styles.muted}>Role: {profile ? ROLE_LABELS[profile.role] : "unknown"}</Text>
        <Button title="Sign out" variant="secondary" onPress={signOut} />
      </ScrollView>
    </SafeAreaView>
  );
}
