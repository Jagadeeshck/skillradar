// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MobileTopbar } from "@/components/layout/mobile-topbar";
import { isActivePath } from "@/components/layout/nav-links";
import { Sidebar } from "@/components/layout/sidebar";

const auth = vi.hoisted(() => ({ value: { session: null as unknown, role: null as string | null, loading: false, signOut: vi.fn() } }));
const path = vi.hoisted(() => ({ value: "/" }));

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("next/navigation", () => ({ usePathname: () => path.value }));
vi.mock("@/components/auth/auth-provider", () => ({ useAuth: () => auth.value }));
vi.mock("@/lib/use-unread-count", () => ({ useUnreadCount: () => 0 }));

beforeEach(() => {
  auth.value = { session: null, role: null, loading: false, signOut: vi.fn() };
  path.value = "/";
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: false, media: query, addEventListener: () => undefined, removeEventListener: () => undefined }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("isActivePath", () => {
  it("matches the root exactly and other sections by prefix", () => {
    expect(isActivePath("/", "/")).toBe(true);
    expect(isActivePath("/jobs/3", "/")).toBe(false);
    expect(isActivePath("/jobs/3", "/jobs")).toBe(true);
    expect(isActivePath("/jobsx", "/jobs")).toBe(false);
  });
});

describe("Sidebar", () => {
  it("marks the current page and offers sign in when anonymous", () => {
    path.value = "/jobs";
    render(<Sidebar />);
    expect(screen.getByRole("link", { name: "Jobs" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Market" }).getAttribute("aria-current")).toBeNull();
    expect(screen.getByRole("link", { name: "Sign in" }).getAttribute("href")).toBe("/login");
    expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
  });

  it("offers sign out when signed in", () => {
    auth.value = { session: { user: {} }, role: "job_seeker", loading: false, signOut: vi.fn() };
    render(<Sidebar />);
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(auth.value.signOut).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
    expect(screen.getByRole("link", { name: "Career" })).toBeTruthy();
  });
});

describe("MobileTopbar", () => {
  it("opens a navigation drawer with the same links and closes after choosing one", () => {
    const { container } = render(<MobileTopbar />);
    const dialog = container.querySelector("dialog") as HTMLDialogElement;
    expect(dialog.open).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Open navigation menu" }));
    expect(dialog.open).toBe(true);
    expect(dialog.querySelector('a[href="/jobs"]')).not.toBeNull();
    fireEvent.click(dialog.querySelector('a[href="/jobs"]') as HTMLElement);
    expect(dialog.open).toBe(false);
  });

  it("closes from the close button", () => {
    const { container } = render(<MobileTopbar />);
    const dialog = container.querySelector("dialog") as HTMLDialogElement;
    fireEvent.click(screen.getByRole("button", { name: "Open navigation menu" }));
    fireEvent.click(screen.getByRole("button", { name: "Close navigation menu", hidden: true }));
    expect(dialog.open).toBe(false);
  });
});
