import { describe, expect, it } from "vitest";
import { relativeTime } from "@/lib/freshness";
const now = new Date("2026-03-01T12:00:00Z");
describe("relativeTime", () => {
  it.each([
    ["2026-03-01T11:59:40Z", "just now"],
    ["2026-03-01T11:15:00Z", "45 min ago"],
    ["2026-03-01T09:00:00Z", "3 h ago"],
    ["2026-02-26T12:00:00Z", "3 days ago"],
  ])("formats %s", (iso, text) => expect(relativeTime(iso, now)).toBe(text));
  it("returns null for missing or invalid values", () => {
    expect(relativeTime(null, now)).toBeNull();
    expect(relativeTime("nope", now)).toBeNull();
  });
});
