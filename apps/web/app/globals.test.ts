// @vitest-environment node
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { wcagContrast, cssVarName, palette, type Palette, type ThemeName } from "@skillradar/shared";
import { describe, expect, it } from "vitest";

const css = readFileSync(fileURLToPath(new URL("./globals.css", import.meta.url)), "utf8");

function block(selector: string): string {
  const start = css.indexOf(`${selector} {`);
  expect(start).toBeGreaterThan(-1);
  return css.slice(start, css.indexOf("\n}", start));
}

function cssValue(theme: ThemeName, key: keyof Palette): string | undefined {
  const match = new RegExp(`${cssVarName(key)}:\\s*(#[0-9A-Fa-f]{6});`).exec(block(theme === "light" ? ":root" : ".dark"));
  return match?.[1].toUpperCase();
}

describe("globals.css mirrors the shared design tokens", () => {
  for (const theme of ["light", "dark"] as const) {
    it(`has every ${theme} palette value`, () => {
      for (const key of Object.keys(palette[theme]) as (keyof Palette)[]) {
        expect(cssValue(theme, key), `${theme} ${key}`).toBe(palette[theme][key].toUpperCase());
      }
    });
  }

  it("keeps the dark variant and a reduced motion block", () => {
    expect(css).toContain("@custom-variant dark");
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\)[\s\S]*animation-duration/);
    expect(css).toContain(":focus-visible");
    for (const name of ["fade-up", "radar-sweep", "pulse-dot", "shimmer"]) expect(css).toContain(`@keyframes ${name}`);
  });

  it("maps every palette key to a Tailwind colour", () => {
    for (const key of Object.keys(palette.light) as (keyof Palette)[]) {
      const name = cssVarName(key).slice(2);
      expect(css, name).toContain(`--color-${name}: var(--${name});`);
    }
  });
});

type Pair = [fg: keyof Palette, bg: keyof Palette, minimum: number];
const TEXT = 4.5;
const NON_TEXT = 3;
const pairs: Pair[] = [
  ["foreground", "background", TEXT],
  ["cardForeground", "card", TEXT],
  ["popoverForeground", "popover", TEXT],
  ["mutedForeground", "background", TEXT],
  ["mutedForeground", "card", TEXT],
  ["mutedForeground", "muted", TEXT],
  ["foreground", "muted", TEXT],
  ["primaryForeground", "primary", TEXT],
  ["accentForeground", "accent", TEXT],
  ["primary", "background", TEXT],
  ["primary", "card", TEXT],
  ["accent", "background", TEXT],
  ["accent", "card", TEXT],
  ["success", "background", TEXT],
  ["success", "card", TEXT],
  ["warning", "background", TEXT],
  ["warning", "card", TEXT],
  ["danger", "background", TEXT],
  ["danger", "card", TEXT],
  ["ring", "background", NON_TEXT],
  ["ring", "card", NON_TEXT],
  ["border", "background", 1.2],
  ["chart1", "card", NON_TEXT],
  ["chart2", "card", NON_TEXT],
  ["chart3", "card", NON_TEXT],
  ["chart4", "card", NON_TEXT],
  ["chart5", "card", NON_TEXT],
  ["chart6", "card", NON_TEXT],
];

describe("WCAG contrast", () => {
  for (const theme of ["light", "dark"] as const) {
    for (const [fg, bg, minimum] of pairs) {
      it(`${theme}: ${fg} on ${bg} is at least ${minimum}:1`, () => {
        expect(wcagContrast(palette[theme][fg], palette[theme][bg])).toBeGreaterThanOrEqual(minimum);
      });
    }
  }

  it("keeps tinted pill text readable (text colour over a 10% tint of itself on the card)", () => {
    for (const theme of ["light", "dark"] as const) {
      const card = palette[theme].card;
      for (const key of ["primary", "accent", "success", "warning", "danger"] as const) {
        const fg = palette[theme][key];
        const mix = (a: string, b: string, ratio: number) => {
          const channels = [1, 3, 5].map((index) => Math.round(parseInt(a.slice(index, index + 2), 16) * ratio + parseInt(b.slice(index, index + 2), 16) * (1 - ratio)));
          return `#${channels.map((value) => value.toString(16).padStart(2, "0")).join("")}`;
        };
        expect(wcagContrast(fg, mix(fg, card, 0.1)), `${theme} ${key} pill`).toBeGreaterThanOrEqual(TEXT);
      }
    }
  });
});
