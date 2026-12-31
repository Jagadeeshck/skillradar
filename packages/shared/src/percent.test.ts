import { describe, expect, it } from "vitest";
import { boundedPercent, clampPercent, formatFractionPercent, formatPercent, formatPointChange, fractionToPercent } from "./percent";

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

describe("formatPercent (0-100 inputs, one decimal)", () => {
  it("formats 0, 1, 50 and 100", () => {
    expect([0, 1, 50, 100].map((v) => formatPercent(v))).toEqual(["0.0%", "1.0%", "50.0%", "100.0%"]);
  });
  it("keeps the real example on the right scale", () => {
    expect(formatPercent((685 / 3846) * 100)).toBe("17.8%");
    expect(formatPercent((994 / 3846) * 100)).toBe("25.8%");
    expect(formatPercent((39 / 3846) * 100)).toBe("1.0%");
  });
  it("clamps out-of-range or invalid values", () => {
    expect(formatPercent(1780)).toBe("100.0%");
    expect(formatPercent(-3)).toBe("0.0%");
    expect(formatPercent(Number.NaN)).toBe("0.0%");
    expect(formatPercent(undefined)).toBe("0.0%");
    expect(formatPercent(12.34, 0)).toBe("12%");
    expect(boundedPercent(101)).toBe(100);
    expect(boundedPercent(17.27)).toBe(17.27);
  });
});
describe("formatFractionPercent (0-1 inputs)", () => {
  it("formats 0, 0.01, 0.5 and 1", () => {
    expect([0, 0.01, 0.5, 1].map((v) => formatFractionPercent(v))).toEqual(["0%", "1%", "50%", "100%"]);
    expect(formatFractionPercent(0.256, 1)).toBe("25.6%");
  });
  it("clamps out-of-range or invalid values", () => {
    expect(formatFractionPercent(1.5)).toBe("100%");
    expect(formatFractionPercent(-1)).toBe("0%");
    expect(formatFractionPercent(null)).toBe("0%");
  });
});
describe("formatPointChange", () => {
  it("signs and limits deltas", () => {
    expect(formatPointChange(16)).toBe("+16.0 pp");
    expect(formatPointChange(-5.46)).toBe("-5.5 pp");
    expect(formatPointChange(0)).toBe("0.0 pp");
    expect(formatPointChange(-0.001)).toBe("0.0 pp");
    expect(formatPointChange(250)).toBe("+100.0 pp");
    expect(formatPointChange(-250)).toBe("-100.0 pp");
    expect(formatPointChange(Number.NaN)).toBe("0.0 pp");
  });
});
