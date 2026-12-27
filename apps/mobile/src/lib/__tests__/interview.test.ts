import { canSubmitAnswer, checklistProgress, practiceScoreLabel, toggleItem } from "../interview";

describe("interview helpers", () => {
  it("computes checklist progress", () => {
    expect(checklistProgress([])).toEqual({ done: 0, total: 0, percent: 0 });
    expect(checklistProgress([{ done: true }, { done: false }, { done: true }])).toEqual({ done: 2, total: 3, percent: 67 });
  });

  it("toggles one item without mutating the list", () => {
    const items = [{ key: "a", done: false }, { key: "b", done: true }];
    expect(toggleItem(items, "a")).toEqual([{ key: "a", done: true }, { key: "b", done: true }]);
    expect(items[0].done).toBe(false);
  });

  it("labels the score as a keyword and structure score", () => {
    expect(practiceScoreLabel(72.4)).toBe("72/100 keyword and structure score");
  });

  it("allows submitting only a non-empty answer when idle", () => {
    expect(canSubmitAnswer("  ", false)).toBe(false);
    expect(canSubmitAnswer("My answer", true)).toBe(false);
    expect(canSubmitAnswer("My answer", false)).toBe(true);
  });
});
