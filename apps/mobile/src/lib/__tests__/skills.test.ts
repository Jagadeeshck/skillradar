import type { SkillDemandItem, StudyPlanItem } from "@skillradar/shared";
import { clampInt, demandLabel, planItemLabel, sortGap } from "../skills";

function item(skill: string, count: number, gap_score: number, user_has = false): SkillDemandItem {
  return { skill, count, pct: 40, required_count: 1, core_count: 0, user_has, gap_score };
}

describe("skills helpers", () => {
  it("sorts gaps by score, then count, then name", () => {
    const sorted = sortGap([item("b", 5, 2), item("a", 5, 2), item("c", 9, 1), item("d", 1, 7)]);
    expect(sorted.map((row) => row.skill)).toEqual(["d", "a", "b", "c"]);
  });

  it("labels demand and marks skills the user has", () => {
    expect(demandLabel(item("Python", 12, 0, true))).toBe("Python (you have this): 12 jobs, 40.0%");
    expect(demandLabel(item("Spark", 4, 3))).toBe("Spark: 4 jobs, 40.0%");
  });

  it("keeps the percent on 0..100 for 0, 1, 50, 100 and out-of-range values", () => {
    const label = (pct: number) => demandLabel({ ...item("Go", 1, 0), pct });
    expect([0, 1, 50, 100].map(label)).toEqual(["Go: 1 jobs, 0.0%", "Go: 1 jobs, 1.0%", "Go: 1 jobs, 50.0%", "Go: 1 jobs, 100.0%"]);
    expect(label(1727)).toBe("Go: 1 jobs, 100.0%");
    expect(label(-4)).toBe("Go: 1 jobs, 0.0%");
  });
  it("marks suggestions and free or paid resources", () => {
    const base: StudyPlanItem = { skill: "Airflow", title: "Quick start", resource_id: 1, url: "https://example.com", provider: "Apache", type: "docs", level: "beginner", is_free: true, est_hours: 3, is_suggestion: false };
    expect(planItemLabel(base)).toBe("Quick start (Airflow, free, about 3 h)");
    expect(planItemLabel({ ...base, is_free: false, est_hours: null })).toBe("Quick start (Airflow, paid)");
    expect(planItemLabel({ ...base, is_suggestion: true, url: null, resource_id: null })).toBe("Quick start (Airflow, suggestion, no verified link, about 3 h)");
  });

  it("clamps numeric input", () => {
    expect(clampInt("20", 2, 12, 6)).toBe(12);
    expect(clampInt("0", 1, 40, 5)).toBe(1);
    expect(clampInt("abc", 2, 12, 6)).toBe(6);
  });
});
