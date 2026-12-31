"use client";

import Link from "next/link";
import { useAuth } from "@/components/auth/auth-provider";
import { BrandLogo } from "@/components/layout/brand-logo";
import { homeHref, NavLinks } from "@/components/layout/nav-links";
import { ThemeToggle } from "@/components/theme/theme-toggle";

export function Sidebar() {
  const { role } = useAuth();
  return (
    <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col overflow-y-auto border-r bg-card px-4 py-6 lg:flex">
      <Link href={homeHref(role)} className="block px-2" aria-label="SkillRadar home">
        <BrandLogo />
      </Link>
      <div className="mt-8 flex-1">
        <NavLinks />
      </div>
      <div className="mt-6 flex items-center justify-between px-2">
        <span className="text-xs text-muted-foreground">Theme</span>
        <ThemeToggle />
      </div>
    </aside>
  );
}
