import type { SalaryItem } from "@skillradar/shared";
import { formatSalary, isMockOrigin, jobSalaryText, percentText, regionLabel, REGION_OPTIONS, salaryItemText } from "../insights";

const ok: SalaryItem = { group: "Data Engineering", currency: "GBP", status: "ok", sample_size: 12, p25: 60000, median: 70000, p75: 85000 };

describe("insights formatting", () => {
  it("formats amounts with a currency symbol or code", () => {
    expect(formatSalary(70000, "GBP")).toBe("£70,000");
    expect(formatSalary(52500.4, "EUR")).toBe("€52,500");
    expect(formatSalary(900000, "CHF")).toBe("900,000 CHF");
    expect(formatSalary(null, "GBP")).toBe("n/a");
  });

  it("shows the median band when there is enough data", () => {
    expect(salaryItemText(ok, 5)).toBe("£70,000 median (£60,000 to £85,000)");
  });

  it("shows the insufficient data state with the sample count", () => {
    const thin: SalaryItem = { group: "Search Engineering", currency: "EUR", status: "insufficient_data", sample_size: 3, p25: null, median: null, p75: null };
    expect(salaryItemText(thin, 5)).toBe("Not enough data (3 of 5)");
  });

  it("describes a job salary range or nothing", () => {
    expect(jobSalaryText({ salary_min_annual: 60000, salary_max_annual: 80000, currency: "GBP" })).toBe("£60,000 to £80,000 a year");
    expect(jobSalaryText({ salary_min_annual: 60000, salary_max_annual: 60000, currency: "GBP" })).toBe("£60,000 a year");
    expect(jobSalaryText({ salary_min_annual: null, salary_max_annual: null, currency: null })).toBeNull();
  });

  it("formats shares and region labels", () => {
    expect(percentText(0.256)).toBe("26%");
    expect(percentText(0.034)).toBe("3.4%");
    expect(REGION_OPTIONS.map((option) => option.value)).toEqual(["all", "uk", "eu"]);
    expect(regionLabel("uk")).toBe("UK");
    expect(regionLabel("zz")).toBe("UK and Europe");
  });

  it("flags only mock origin", () => {
    expect(isMockOrigin("mock")).toBe(true);
    expect(isMockOrigin("live")).toBe(false);
    expect(isMockOrigin(undefined)).toBe(false);
  });
});
