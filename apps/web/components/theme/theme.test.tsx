// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { resolveDark, THEME_INIT_SCRIPT, THEME_STORAGE_KEY } from "@/components/theme/theme-script";

function mockMatchMedia(dark: boolean) {
  const listeners = new Set<() => void>();
  const state = { dark };
  vi.stubGlobal("matchMedia", (query: string) => ({
    get matches() {
      return query.includes("dark") && state.dark;
    },
    media: query,
    addEventListener: (_: string, fn: () => void) => listeners.add(fn),
    removeEventListener: (_: string, fn: () => void) => listeners.delete(fn),
  }));
  return { flip: (next: boolean) => { state.dark = next; listeners.forEach((fn) => fn()); } };
}

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.className = "";
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("theme resolution", () => {
  it("resolves system against the OS setting", () => {
    expect(resolveDark("system", true)).toBe(true);
    expect(resolveDark("system", false)).toBe(false);
    expect(resolveDark("light", true)).toBe(false);
    expect(resolveDark("dark", false)).toBe(true);
  });

  it("init script applies a stored dark choice before paint", () => {
    mockMatchMedia(false);
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    new Function(THEME_INIT_SCRIPT)();
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });

  it("init script follows the OS when nothing is stored or the value is invalid", () => {
    mockMatchMedia(true);
    window.localStorage.setItem(THEME_STORAGE_KEY, "purple");
    new Function(THEME_INIT_SCRIPT)();
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });
});

describe("ThemeToggle", () => {
  it("defaults to system and reflects it", () => {
    mockMatchMedia(false);
    render(<ThemeToggle />);
    expect(screen.getByRole("radio", { name: "System theme" }).getAttribute("aria-checked")).toBe("true");
  });

  it("switches to dark, persists, and switches back to light", () => {
    mockMatchMedia(false);
    render(<ThemeToggle />);
    fireEvent.click(screen.getByRole("radio", { name: "Dark theme" }));
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    fireEvent.click(screen.getByRole("radio", { name: "Light theme" }));
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
  });

  it("restores the stored choice and follows OS changes in system mode", () => {
    const media = mockMatchMedia(false);
    window.localStorage.setItem(THEME_STORAGE_KEY, "system");
    render(<ThemeToggle />);
    media.flip(true);
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    cleanup();
    window.localStorage.setItem(THEME_STORAGE_KEY, "light");
    render(<ThemeToggle />);
    expect(screen.getByRole("radio", { name: "Light theme" }).getAttribute("aria-checked")).toBe("true");
  });
});
