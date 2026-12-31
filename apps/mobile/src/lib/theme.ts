import { palette, radius, typeScale, type Palette, type ThemeName } from "@skillradar/shared";
import { Appearance, StyleSheet, useColorScheme } from "react-native";

/** Colours and type sizes come from the shared design tokens, the same source as the web app. */
export function getPalette(scheme: ThemeName): Palette {
  return palette[scheme];
}

export function currentScheme(): ThemeName {
  return Appearance.getColorScheme() === "dark" ? "dark" : "light";
}

/** Palette for the active colour scheme; re-renders when the OS theme changes. */
export function usePalette(): Palette {
  return getPalette(useColorScheme() === "dark" ? "dark" : "light");
}

export function createStyles(scheme: ThemeName) {
  const c = getPalette(scheme);
  return StyleSheet.create({
    screen: { flex: 1, backgroundColor: c.background },
    content: { padding: 16, gap: 12 },
    center: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: c.background },
    title: { fontSize: typeScale["2xl"], fontWeight: "700", color: c.foreground },
    heading: { fontSize: typeScale.base, fontWeight: "600", color: c.foreground, marginTop: 8 },
    body: { fontSize: typeScale.sm, color: c.foreground },
    muted: { fontSize: 13, color: c.mutedForeground },
    card: { backgroundColor: c.card, borderRadius: radius.md, padding: 14, gap: 4, borderWidth: 1, borderColor: c.border },
    row: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
    field: { gap: 4 },
    label: { fontSize: 13, fontWeight: "600", color: c.foreground },
    input: { backgroundColor: c.card, color: c.foreground, borderWidth: 1, borderColor: c.border, borderRadius: 8, padding: 10, fontSize: 15 },
    button: { backgroundColor: c.primary, borderRadius: 8, padding: 12, alignItems: "center" },
    buttonSecondary: { backgroundColor: c.card, borderWidth: 1, borderColor: c.border },
    buttonText: { color: c.primaryForeground, fontWeight: "600" },
    buttonTextSecondary: { color: c.foreground },
    disabled: { opacity: 0.5 },
    chip: { backgroundColor: c.muted, color: c.foreground, borderRadius: radius.full, paddingHorizontal: 10, paddingVertical: 3, fontSize: typeScale.xs, overflow: "hidden" },
    error: { color: c.danger, fontSize: 13 },
    /** Highlight for a card that needs the user's input. */
    attention: { borderColor: c.warning, backgroundColor: c.muted },
  });
}

export type Styles = ReturnType<typeof createStyles>;

const sheets: Partial<Record<ThemeName, Styles>> = {};

/** Style sheet for a scheme, built once and cached. */
export function stylesFor(scheme: ThemeName): Styles {
  return (sheets[scheme] ??= createStyles(scheme));
}
