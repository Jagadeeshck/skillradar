import type { ReactNode } from "react";
import { currentScheme, stylesFor, usePalette, type Styles } from "../lib/theme";
import { ActivityIndicator, Pressable, Text, TextInput, View, type TextInputProps } from "react-native";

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
  const colors = usePalette();
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput autoCapitalize="none" style={styles.input} placeholderTextColor={colors.mutedForeground} {...rest} />
    </View>
  );
}

export function Chip({ children }: { children: ReactNode }) {
  return <Text style={styles.chip}>{children}</Text>;
}

export function Loading() {
  const colors = usePalette();
  return (
    <View style={styles.center}>
      <ActivityIndicator color={colors.primary} />
    </View>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  return <Text style={styles.error}>{children}</Text>;
}

/**
 * Resolved against the active colour scheme each time a style is read, so screens keep writing `styles.card`.
 * The root layout remounts the tree when the scheme changes, which re-reads every style.
 */
export const styles: Styles = new Proxy({} as Styles, {
  get: (_target, key: string) => stylesFor(currentScheme())[key as keyof Styles],
});
