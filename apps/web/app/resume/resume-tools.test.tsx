// @vitest-environment jsdom
import { ApiError } from "@skillradar/shared";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ResumeTools } from "./resume-tools";

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("@/lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api")>()), listResumeDocuments: vi.fn().mockRejectedValue(new ApiError(404, "none")), createResumeDocument: vi.fn() }));

afterEach(cleanup);

describe("ResumeTools empty state", () => {
  it("offers to create a CV when none exists", async () => {
    render(<ResumeTools />);
    fireEvent.click(screen.getByRole("tab", { name: "Versions and downloads" }));
    expect(await screen.findByText("You have no editable CV yet")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Create my CV" })).toBeTruthy();
  });
});
