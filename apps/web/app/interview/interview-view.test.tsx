// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { InterviewView } from "./interview-view";

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("./prep-detail", () => ({ PrepDetail: () => null }));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  listInterviewPreps: vi.fn().mockResolvedValue([]),
  createInterviewPrep: vi.fn(),
  deleteInterviewPrep: vi.fn(),
  searchJobsByKeyword: vi.fn().mockResolvedValue([]),
}));

afterEach(cleanup);

describe("InterviewView empty state", () => {
  it("invites the user to create a first preparation", () => {
    render(<InterviewView />);
    expect(screen.getByRole("heading", { level: 1, name: "Interview preparation" })).toBeTruthy();
    expect(screen.getByText("No preparations yet")).toBeTruthy();
  });
});
