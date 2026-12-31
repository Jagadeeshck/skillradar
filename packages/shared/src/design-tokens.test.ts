import { describe, expect, it } from "vitest";
import { brand, wcagContrast, cssVarName, motion, palette, radius, shadow, spacing, typeScale } from "./design-tokens";

describe("design tokens", () => {
  it("has the same keys in both themes and only #RRGGBB colours", () => {
    expect(Object.keys(palette.dark)).toEqual(Object.keys(palette.light));
    for (const theme of Object.values(palette)) {
      for (const value of Object.values(theme)) expect(value).toMatch(/^#[0-9A-F]{6}$/);
    }
    expect(brand.from).toBe("#6366F1");
    expect(brand.to).toBe("#06B6D4");
  });

  it("maps palette keys to CSS variable names", () => {
    expect(cssVarName("cardForeground")).toBe("--card-foreground");
    expect(cssVarName("mutedForeground")).toBe("--muted-foreground");
    expect(cssVarName("chart1")).toBe("--chart-1");
    expect(cssVarName("primary")).toBe("--primary");
  });

  it("computes WCAG contrast", () => {
    expect(wcagContrast("#000000", "#FFFFFF")).toBeCloseTo(21, 5);
    expect(wcagContrast("#FFFFFF", "#FFFFFF")).toBeCloseTo(1, 5);
    expect(() => wcagContrast("red", "#FFFFFF")).toThrow();
  });

  it("keeps scales ascending and motion in the 150 to 300 ms range", () => {
    const sizes = Object.values(typeScale);
    expect([...sizes].sort((a, b) => a - b)).toEqual(sizes);
    expect(Object.values(spacing).every((value) => value % 4 === 0)).toBe(true);
    expect(radius.full).toBeGreaterThan(radius.xl);
    expect(shadow.dark.glow).toContain("rgba");
    expect(motion.fast).toBeGreaterThanOrEqual(150);
    expect(motion.slow).toBeLessThanOrEqual(300);
  });
});
