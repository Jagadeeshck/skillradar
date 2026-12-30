import { describe, expect, it } from "vitest";
import { clampPercent, fractionToPercent } from "./percent";

describe("clampPercent (0-100 inputs)", () => {
  it("keeps 0, 50 and 100", () => {
    expect([0, 50, 100].map(clampPercent)).toEqual([0, 50, 100]);
  });
  it("rounds and clamps out-of-range or invalid values", () => {
    expect(clampPercent(91.3)).toBe(91);
    expect(clampPercent(9130)).toBe(100);
    expect(clampPercent(-5)).toBe(0);
    expect(clampPercent(Number.NaN)).toBe(0);
    expect(clampPercent(null)).toBe(0);
  });
});

describe("fractionToPercent (0-1 inputs)", () => {
  it("maps 0, 0.5 and 1", () => {
    expect([0, 0.5, 1].map(fractionToPercent)).toEqual([0, 50, 100]);
  });
  it("clamps out-of-range inputs", () => {
    expect(fractionToPercent(1.4)).toBe(100);
    expect(fractionToPercent(-1)).toBe(0);
    expect(fractionToPercent(undefined)).toBe(0);
  });
});
