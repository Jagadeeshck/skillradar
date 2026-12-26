import type { UserRole } from "@skillradar/shared";
import { View } from "react-native";
import { ROLE_LABELS } from "../lib/roles";
import { Button, styles } from "./ui";

export function RolePicker({ value, onChange }: { value: UserRole; onChange: (role: UserRole) => void }) {
  return (
    <View style={[styles.row, { gap: 8 }]}>
      {(Object.keys(ROLE_LABELS) as UserRole[]).map((role) => (
        <View key={role} style={{ flex: 1 }}>
          <Button
            title={ROLE_LABELS[role]}
            variant={value === role ? "primary" : "secondary"}
            onPress={() => onChange(role)}
          />
        </View>
      ))}
    </View>
  );
}
