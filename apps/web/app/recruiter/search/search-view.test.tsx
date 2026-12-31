// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SearchView } from "./search-view";

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("@/lib/api", () => ({ listSavedSearches: vi.fn().mockResolvedValue([]), searchCandidates: vi.fn(), createSavedSearch: vi.fn(), deleteSavedSearch: vi.fn() }));

afterEach(cleanup);

describe("recruiter SearchView", () => {
  it("shows the page header and an empty state before the first search", () => {
    render(<SearchView />);
    expect(screen.getByRole("heading", { level: 1, name: "Candidate search" })).toBeTruthy();
    expect(screen.getByText("Run a search to see candidates")).toBeTruthy();
  });
});
