/**
 * SkillRadar design tokens: the single source of truth for colour, type, spacing, radius, elevation and motion.
 * apps/web/app/globals.css mirrors the colour values by hand (a vitest checks they match); mobile reads these directly.
 * Colours are hex so they can be used in CSS, SVG and React Native alike.
 */
export type ThemeName = "light" | "dark";

export type Palette = {
  background: string;
  foreground: string;
  card: string;
  cardForeground: string;
  popover: string;
  popoverForeground: string;
  muted: string;
  mutedForeground: string;
  border: string;
  /** Brand indigo, safe for text and button fills. */
  primary: string;
  primaryForeground: string;
  /** Brand cyan, safe for text and badges. */
  accent: string;
  accentForeground: string;
  success: string;
  warning: string;
  danger: string;
  ring: string;
  /** Six distinguishable series colours, each at least 3:1 against the card surface. */
  chart1: string;
  chart2: string;
  chart3: string;
  chart4: string;
  chart5: string;
  chart6: string;
};

export const palette: Record<ThemeName, Palette> = {
  light: {
    background: "#F5F7FC",
    foreground: "#0B1020",
    card: "#FFFFFF",
    cardForeground: "#0B1020",
    popover: "#FFFFFF",
    popoverForeground: "#0B1020",
    muted: "#E8ECF6",
    mutedForeground: "#44507A",
    border: "#C9D1E6",
    primary: "#4F46E5",
    primaryForeground: "#FFFFFF",
    accent: "#0E7490",
    accentForeground: "#FFFFFF",
    success: "#166534",
    warning: "#92400E",
    danger: "#B91C1C",
    ring: "#4F46E5",
    chart1: "#4F46E5",
    chart2: "#0E7490",
    chart3: "#166534",
    chart4: "#92400E",
    chart5: "#BE123C",
    chart6: "#7C3AED",
  },
  dark: {
    background: "#0B1020",
    foreground: "#E8ECF8",
    card: "#121A30",
    cardForeground: "#E8ECF8",
    popover: "#161F38",
    popoverForeground: "#E8ECF8",
    muted: "#1B2542",
    mutedForeground: "#A3AFCB",
    border: "#34416E",
    primary: "#818CF8",
    primaryForeground: "#0B1020",
    accent: "#22D3EE",
    accentForeground: "#0B1020",
    success: "#4ADE80",
    warning: "#FBBF24",
    danger: "#F87171",
    ring: "#A5B4FC",
    chart1: "#818CF8",
    chart2: "#22D3EE",
    chart3: "#4ADE80",
    chart4: "#FBBF24",
    chart5: "#FB7185",
    chart6: "#A78BFA",
  },
};

/** Brand gradient stops (decorative only, never carries text). */
export const brand = { from: "#6366F1", to: "#06B6D4" } as const;

/** Colours for the map and network canvases. These stay dark in both themes, so they are not part of the light/dark palette. */
export const canvas = {
  ocean: "#0B1220",
  land: "#1E293B",
  border: "#475569",
  label: "#E2E8F0",
  labelHalo: "#0B1220",
  selected: "#F8FAFC",
  company: "#818CF8",
  skill: "#22D3EE",
  edge: "#64748B",
  nodeBackground: "#FFFFFF",
} as const;
/** Font sizes in px: 12/14/16/18/20/24/32/44/56. */
export const typeScale = { xs: 12, sm: 14, base: 16, lg: 18, xl: 20, "2xl": 24, "3xl": 32, "4xl": 44, "5xl": 56 } as const;

export const fontFamily = {
  sans: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
  mono: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
} as const;

/** 4px base spacing scale, values in px. */
export const spacing = { 0: 0, 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24, 8: 32, 10: 40, 12: 48, 16: 64 } as const;

/** Corner radii in px. */
export const radius = { sm: 6, md: 10, lg: 14, xl: 20, full: 9999 } as const;

/** Elevation as CSS box-shadow strings. */
export const shadow = {
  light: {
    sm: "0 1px 2px rgba(11,16,32,0.06)",
    md: "0 4px 16px rgba(11,16,32,0.08)",
    glow: "0 0 0 1px rgba(79,70,229,0.25), 0 8px 28px rgba(79,70,229,0.18)",
  },
  dark: {
    sm: "0 1px 2px rgba(0,0,0,0.4)",
    md: "0 6px 24px rgba(0,0,0,0.45)",
    glow: "0 0 0 1px rgba(129,140,248,0.35), 0 8px 32px rgba(99,102,241,0.28)",
  },
} as const;

/** Durations in ms and easing curves. Animations must be disabled under prefers-reduced-motion. */
export const motion = {
  fast: 150,
  base: 220,
  slow: 300,
  easing: "cubic-bezier(0.2, 0.7, 0.2, 1)",
} as const;

/** camelCase palette key to the CSS custom property name used in globals.css. */
export function cssVarName(key: keyof Palette): string {
  return `--${key.replace(/[A-Z]/g, (char) => `-${char.toLowerCase()}`).replace(/(\D)(\d)/, "$1-$2")}`;
}

function channel(value: number): number {
  const scaled = value / 255;
  return scaled <= 0.03928 ? scaled / 12.92 : ((scaled + 0.055) / 1.055) ** 2.4;
}

/** WCAG relative luminance of a #RRGGBB colour. */
export function relativeLuminance(hex: string): number {
  const match = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!match) throw new Error(`Expected #RRGGBB, got ${hex}`);
  const n = parseInt(match[1], 16);
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
}

/** WCAG contrast ratio between two #RRGGBB colours (1 to 21). */
export function wcagContrast(a: string, b: string): number {
  const [hi, lo] = [relativeLuminance(a), relativeLuminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
