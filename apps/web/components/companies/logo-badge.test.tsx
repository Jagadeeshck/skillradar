// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { CompanyListItem } from "@skillradar/shared";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LogoBadge } from "@/components/companies/logo-badge";
import { CompanyTable } from "@/components/companies/company-table";
import { initialsBadgeDataUri, initialsFor, logoSrc } from "@/lib/logo";

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));

afterEach(cleanup);

describe("initials", () => {
  it("builds two letters and never returns an empty string", () => {
    expect(initialsFor("Mistral AI")).toBe("MA");
    expect(initialsFor("Monzo")).toBe("MO");
    expect(initialsFor("Acme Synthetic Ltd")).toBe("AS");
    expect(initialsFor("Ltd")).toBe("?");
    expect(initialsFor("  ")).toBe("?");
  });
  it("escapes the name in the SVG fallback and uses the brand gradient", () => {
    const svg = decodeURIComponent(initialsBadgeDataUri('<script>x</script> & "Co"').split(",").slice(1).join(","));
    expect(svg).not.toContain("<script>");
    expect(svg).toContain("#6366F1");
    expect(svg).toContain("#06B6D4");
  });
  it("prefixes API paths and keeps absolute URLs", () => {
    expect(logoSrc(null)).toBeNull();
    expect(logoSrc("/companies/3/logo?v=ab")).toMatch(/\/companies\/3\/logo\?v=ab$/);
    expect(logoSrc("https://cdn.example/x.png")).toBe("https://cdn.example/x.png");
  });
});

describe("LogoBadge", () => {
  it("renders initials in the brand gradient when there is no logo", () => {
    render(<LogoBadge name="Mistral AI" logoUrl={null} />);
    expect(screen.getByTestId("logo-initials").textContent).toBe("MA");
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByTestId("logo-badge").innerHTML).toContain("linear-gradient");
  });
  it("renders the cached logo when present and shows the hiring dot on request", () => {
    const { container } = render(<LogoBadge name="Monzo" logoUrl="/companies/1/logo?v=abc" hiring />);
    const img = container.querySelector("img");
    expect(img?.getAttribute("src")).toMatch(/\/companies\/1\/logo\?v=abc$/);
    expect(screen.queryByTestId("logo-initials")).toBeNull();
    expect(screen.getByTestId("hiring-dot")).toBeTruthy();
  });
  it("falls back to initials when the image fails to load", () => {
    const { container } = render(<LogoBadge name="Monzo" logoUrl="/companies/1/logo" />);
    fireEvent.error(container.querySelector("img")!);
    expect(screen.getByTestId("logo-initials").textContent).toBe("MO");
  });
});

describe("CompanyTable", () => {
  it("shows a badge next to every company name, with initials when no logo is cached", () => {
    const base = { origin: "live", remote_share: 0, role_mix: [], top_skills: [], cities: [], countries: ["GB"], salary: null, reviews: null, created_at: "", updated_at: "" };
    const items = [
      { ...base, id: 1, name: "Acme Synthetic", open_jobs: 4, logo_url: "/companies/1/logo?v=1" },
      { ...base, id: 2, name: "Zed Synthetic", open_jobs: 2, logo_url: null },
    ] as unknown as CompanyListItem[];
    render(<CompanyTable items={items} />);
    expect(screen.getAllByTestId("logo-badge")).toHaveLength(2);
    expect(screen.getAllByTestId("logo-initials").map((node) => node.textContent)).toEqual(["ZS"]);
    expect(screen.getByRole("link", { name: "Acme Synthetic" }).getAttribute("href")).toBe("/companies/1");
  });
});
