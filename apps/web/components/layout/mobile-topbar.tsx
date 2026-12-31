"use client";

import Link from "next/link";
import { Menu, X } from "lucide-react";
import { useCallback, useEffect, useRef } from "react";
import { useAuth } from "@/components/auth/auth-provider";
import { BrandLogo } from "@/components/layout/brand-logo";
import { homeHref, NavLinks } from "@/components/layout/nav-links";
import { ThemeToggle } from "@/components/theme/theme-toggle";

/** Topbar below the lg breakpoint with a navigation drawer. The native dialog traps focus and closes on Escape. */
export function MobileTopbar() {
  const { role } = useAuth();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLButtonElement>(null);

  const open = useCallback(() => {
    const dialog = dialogRef.current;
    if (!dialog || dialog.open) return;
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
  }, []);

  const close = useCallback(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (typeof dialog.close === "function") dialog.close();
    else dialog.removeAttribute("open");
    openerRef.current?.focus();
  }, []);

  useEffect(() => {
    // Close the drawer when the viewport grows to the desktop layout.
    const query = window.matchMedia("(min-width: 1024px)");
    const onChange = () => {
      if (query.matches) close();
    };
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, [close]);

  return (
    <header className="glass sticky top-0 z-30 flex items-center justify-between border-b px-4 py-2 lg:hidden">
      <Link href={homeHref(role)} className="block" aria-label="SkillRadar home">
        <BrandLogo width={140} height={32} />
      </Link>
      <div className="flex items-center gap-2">
        <ThemeToggle />
        <button ref={openerRef} type="button" onClick={open} aria-label="Open navigation menu" aria-haspopup="dialog" className="grid h-11 w-11 place-items-center rounded-lg border bg-card">
          <Menu className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
      <dialog
        ref={dialogRef}
        aria-label="Navigation menu"
        onClick={(event) => {
          if (event.target === event.currentTarget) close();
        }}
        className="m-0 ml-auto h-full max-h-none w-72 max-w-[85vw] border-l bg-card p-4 text-card-foreground backdrop:bg-black/50"
      >
        <div className="flex items-center justify-between">
          <span className="text-sm font-semibold">Menu</span>
          <button type="button" onClick={close} aria-label="Close navigation menu" className="grid h-11 w-11 place-items-center rounded-lg border">
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>
        <div className="mt-4">
          <NavLinks onNavigate={close} />
        </div>
      </dialog>
    </header>
  );
}
