import { palette, typeScale, wcagContrast, type ThemeName } from "@skillradar/shared";
import { createStyles, getPalette, stylesFor } from "../theme";

const schemes: ThemeName[] = ["light", "dark"];

describe("mobile theme", () => {
  it.each(schemes)("%s palette is the shared token palette", (scheme) => {
    expect(getPalette(scheme)).toBe(palette[scheme]);
  });

  it.each(schemes)("%s styles take every colour from the shared tokens", (scheme) => {
    const c = palette[scheme];
    const s = createStyles(scheme);
    expect(s.screen.backgroundColor).toBe(c.background);
    expect(s.card.backgroundColor).toBe(c.card);
    expect(s.card.borderColor).toBe(c.border);
    expect(s.body.color).toBe(c.foreground);
    expect(s.muted.color).toBe(c.mutedForeground);
    expect(s.button.backgroundColor).toBe(c.primary);
    expect(s.buttonText.color).toBe(c.primaryForeground);
    expect(s.chip.backgroundColor).toBe(c.muted);
    expect(s.error.color).toBe(c.danger);
    expect(s.title.fontSize).toBe(typeScale["2xl"]);
    expect(s.chip.fontSize).toBe(typeScale.xs);
  });

  it.each(schemes)("%s text pairs meet WCAG AA (4.5:1)", (scheme) => {
    const s = createStyles(scheme);
    const pairs: [string, string][] = [
      [s.body.color as string, s.screen.backgroundColor as string],
      [s.muted.color as string, s.screen.backgroundColor as string],
      [s.muted.color as string, s.card.backgroundColor as string],
      [s.buttonText.color as string, s.button.backgroundColor as string],
      [s.buttonTextSecondary.color as string, s.buttonSecondary.backgroundColor as string],
      [s.chip.color as string, s.chip.backgroundColor as string],
      [s.error.color as string, s.card.backgroundColor as string],
      [s.input.color as string, s.input.backgroundColor as string],
    ];
    for (const [fg, bg] of pairs) expect(wcagContrast(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });

  it("caches one style sheet per scheme", () => {
    expect(stylesFor("dark")).toBe(stylesFor("dark"));
    expect(stylesFor("dark")).not.toBe(stylesFor("light"));
  });
});
