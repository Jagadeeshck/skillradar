// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CompanyTable } from "@/components/companies/company-table";
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
afterEach(cleanup);
describe("CompanyTable", () => {
  it("shows an empty state when no company matches", () => {
    render(<CompanyTable items={[]} />);
    expect(screen.getByText("No companies match these filters")).toBeTruthy();
    expect(screen.getByText("Clear a filter or widen the search.")).toBeTruthy();
  });
});
