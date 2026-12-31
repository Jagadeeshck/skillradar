import type { CompanyListItem } from "@skillradar/shared";
import { appendUnique, companyListQuery, companySubtitle, remoteText, reviewText } from "../companies";
const company = (id: number): CompanyListItem => ({ id, name: `Company ${id}`, open_jobs: 1, remote_share: 0.5, countries: ["GB"] }) as unknown as CompanyListItem;
describe("companies helpers", () => {
  it("builds the list query without empty values", () => {
    expect(companyListQuery("  ", "")).toEqual({ limit: 30, offset: 0 });
    expect(companyListQuery(" elastic ", "GB", 30)).toEqual({ q: "elastic", country: "GB", limit: 30, offset: 30 });
    expect(companyListQuery("x".repeat(150), "").q).toHaveLength(100);
  });
  it("describes a company in one line", () => {
    expect(remoteText(0.256)).toBe("26% remote");
    expect([0, 0.01, 0.5, 1, 1.4, -1].map(remoteText)).toEqual(["0% remote", "1% remote", "50% remote", "100% remote", "100% remote", "0% remote"]);
    expect(companySubtitle({ open_jobs: 1, remote_share: 0, countries: [] })).toBe("1 open job · 0% remote");
    expect(companySubtitle({ open_jobs: 12, remote_share: 0.5, countries: ["GB", "DE"] })).toBe("12 open jobs · 50% remote · GB, DE");
  });
  it("shows the review threshold message until enough reviews exist", () => {
    expect(reviewText(null)).toBe("Not enough reviews yet (0 of 5)");
    expect(reviewText({ count: 3, thin: true, overall: null })).toBe("Not enough reviews yet (3 of 5)");
    expect(reviewText({ count: 8, thin: false, overall: 4.25 })).toBe("4.3 of 5 from 8 reviews");
  });
  it("appends a page without duplicates", () => {
    expect(appendUnique([company(1), company(2)], [company(2), company(3)]).map((c) => c.id)).toEqual([1, 2, 3]);
  });
});
