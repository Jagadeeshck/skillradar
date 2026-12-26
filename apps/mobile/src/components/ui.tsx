import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, type TextInputProps } from "react-native";

export function Button({ title, onPress, disabled, variant = "primary" }: {
  title: string;
  onPress: () => void;
  disabled?: boolean;
  variant?: "primary" | "secondary";
}) {
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      disabled={disabled}
      style={[styles.button, variant === "secondary" && styles.buttonSecondary, disabled && styles.disabled]}
    >
      <Text style={[styles.buttonText, variant === "secondary" && styles.buttonTextSecondary]}>{title}</Text>
    </Pressable>
  );
}

export function Field(props: TextInputProps & { label: string }) {
  const { label, ...rest } = props;
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput autoCapitalize="none" style={styles.input} placeholderTextColor="#94a3b8" {...rest} />
    </View>
  );
}

export function Chip({ children }: { children: ReactNode }) {
  return <Text style={styles.chip}>{children}</Text>;
}

export function Loading() {
  return (
    <View style={styles.center}>
      <ActivityIndicator />
    </View>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  return <Text style={styles.error}>{children}</Text>;
}

export const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#f8fafc" },
  content: { padding: 16, gap: 12 },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  title: { fontSize: 24, fontWeight: "700", color: "#0f172a" },
  heading: { fontSize: 16, fontWeight: "600", color: "#0f172a", marginTop: 8 },
  body: { fontSize: 14, color: "#334155" },
  muted: { fontSize: 13, color: "#64748b" },
  card: { backgroundColor: "#fff", borderRadius: 10, padding: 14, gap: 4, borderWidth: 1, borderColor: "#e2e8f0" },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  field: { gap: 4 },
  label: { fontSize: 13, fontWeight: "600", color: "#334155" },
  input: { backgroundColor: "#fff", borderWidth: 1, borderColor: "#cbd5e1", borderRadius: 8, padding: 10, fontSize: 15 },
  button: { backgroundColor: "#0f172a", borderRadius: 8, padding: 12, alignItems: "center" },
  buttonSecondary: { backgroundColor: "#fff", borderWidth: 1, borderColor: "#cbd5e1" },
  buttonText: { color: "#fff", fontWeight: "600" },
  buttonTextSecondary: { color: "#0f172a" },
  disabled: { opacity: 0.5 },
  chip: { backgroundColor: "#e2e8f0", color: "#0f172a", borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3, fontSize: 12, overflow: "hidden" },
  error: { color: "#b91c1c", fontSize: 13 },
});
