// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LoginForm, SignupForm } from "./auth-form";
import { AuthShell } from "./auth-shell";

const { signIn, signUp } = vi.hoisted(() => ({ signIn: vi.fn(), signUp: vi.fn() }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn(), refresh: vi.fn() }) }));
vi.mock("@/lib/supabase/client", () => ({
  getBrowserAccessToken: vi.fn(),
  getSupabaseBrowserClient: () => ({ auth: { signInWithPassword: signIn, signUp } }),
}));
vi.mock("@/components/auth/auth-provider", () => ({ useAuth: () => ({ refreshProfile: vi.fn() }), registrationErrorMessage: () => "Could not register." }));

afterEach(cleanup);

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("auth forms", () => {
  it("shows a sign-in error as an alert with an icon and text", async () => {
    signIn.mockResolvedValue({ error: { message: "Invalid login credentials" } });
    render(<LoginForm next={null} />);
    fill("Email", "test@example.com");
    fill("Password", "synthetic-password");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Invalid login credentials");
    expect(alert.querySelector("svg")).not.toBeNull();
    expect(alert.className).toContain("text-danger");
  });

  it("shows the confirm-email notice as a success status with an icon", async () => {
    signUp.mockResolvedValue({ data: { session: null }, error: null });
    render(<SignupForm />);
    fill("Email", "test@example.com");
    fill("Password", "synthetic-password");
    fireEvent.click(screen.getByRole("button", { name: "Sign up" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("Check your email"));
    expect(screen.getByRole("status").querySelector("svg")).not.toBeNull();
    expect(screen.getByRole("status").className).toContain("text-success");
  });

  it("disables the button while signing in", async () => {
    signIn.mockReturnValue(new Promise(() => {}));
    render(<LoginForm next={null} />);
    fill("Email", "test@example.com");
    fill("Password", "synthetic-password");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const busy = await screen.findByRole("button", { name: "Signing in…" });
    expect((busy as HTMLButtonElement).disabled).toBe(true);
  });

  it("lays the page out with a radar panel next to the form", () => {
    render(<AuthShell title="Sign in" cardTitle="Welcome back"><p>form</p></AuthShell>);
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
    expect(screen.getByTestId("auth-radar")).toBeTruthy();
    expect(screen.getByText("form")).toBeTruthy();
  });
});
