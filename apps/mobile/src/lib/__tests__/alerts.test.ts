import { EMPTY_ALERT_FORM, toCriteria, validateAlert } from "../alerts";
describe("alert criteria", () => {
  it("drops empty fields", () => {
    expect(toCriteria(EMPTY_ALERT_FORM)).toEqual({});
  });
  it("builds criteria from form values", () => {
    const criteria = toCriteria({
      ...EMPTY_ALERT_FORM,
      keyword: " data ",
      skills: "Python, , SQL",
      min_match_score: "70",
      min_skillradar_score: "55.4",
    });
    expect(criteria).toEqual({ keyword: "data", skills: ["Python", "SQL"], min_match_score: 0.7, min_skillradar_score: 55 });
  });
  it("requires a name and at least one criterion", () => {
    expect(validateAlert("", { keyword: "x" })).toBe("Give the alert a name.");
    expect(validateAlert("A", {})).toBe("Add at least one criterion.");
    expect(validateAlert("A", { keyword: "x" })).toBeNull();
  });
});
