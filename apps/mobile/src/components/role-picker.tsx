import type { SignupRole } from "@skillradar/shared";
import { Text, View } from "react-native";
import { allowRecruiterSignup } from "../lib/config";
import { ROLE_LABELS, signupRoles } from "../lib/roles";
import { Button, styles } from "./ui";

// Expo only inlines literal `process.env.EXPO_PUBLIC_*` reads.
const ALLOW_RECRUITER = allowRecruiterSignup({
  EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP: process.env.EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP,
});

export function RolePicker({ value, onChange }: { value: SignupRole; onChange: (role: SignupRole) => void }) {
  return (
    <View style={{ gap: 8 }}>
      <View style={[styles.row, { gap: 8 }]}>
        {signupRoles(ALLOW_RECRUITER).map((role) => (
          <View key={role} style={{ flex: 1 }}>
            <Button
              title={ROLE_LABELS[role]}
              variant={value === role ? "primary" : "secondary"}
              onPress={() => onChange(role)}
            />
          </View>
        ))}
      </View>
      {!ALLOW_RECRUITER ? <Text style={styles.muted}>Recruiter access is granted by an administrator.</Text> : null}
    </View>
  );
}
