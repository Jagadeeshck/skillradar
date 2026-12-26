"use client";

import Link from "next/link";
import { useAuth } from "@/components/auth/auth-provider";
import type { Role } from "@/lib/nav";

export function RoleGuard({ role, children }: { role: Role; children: React.ReactNode }) {
  const auth = useAuth();
  if (auth.loading) return <p className="text-sm text-muted-foreground">Loading…</p>;
  if (!auth.session) return <p className="text-sm">Please <Link className="font-semibold text-primary hover:underline" href="/login">sign in</Link> to continue.</p>;
  if (auth.role !== role) {
    const who = role === "job_seeker" ? "job seekers" : role === "recruiter" ? "recruiters" : "administrators";
    return <p className="text-sm font-medium text-red-600">This page is only available to {who}.</p>;
  }
  return <>{children}</>;
}
