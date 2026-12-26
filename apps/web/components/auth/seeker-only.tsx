"use client";
import { useAuth } from "@/components/auth/auth-provider";
// Renders children for signed-in job seekers and nothing for everyone else (no sign-in prompt),
// so public pages stay clean for anonymous users and recruiters.
export function SeekerOnly({ children }: { children: React.ReactNode }) {
  const auth = useAuth();
  if (auth.loading || !auth.session || auth.role !== "job_seeker") return null;
  return <>{children}</>;
}
