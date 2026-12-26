"use client";

import { Card, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/components/auth/auth-provider";

export function ProfileView() {
  const { loading, profile } = useAuth();
  if (loading) return <p className="text-sm text-muted-foreground">Loading…</p>;
  if (!profile) return <p className="text-sm text-muted-foreground">No profile loaded. The API may be unreachable or registration is incomplete.</p>;
  return (
    <Card>
      <CardTitle>Account</CardTitle>
      <dl className="mt-4 space-y-3 text-sm">
        <div><dt className="font-medium">Display name</dt><dd className="text-muted-foreground">{profile.display_name ?? "Not set"}</dd></div>
        <div><dt className="font-medium">Email</dt><dd className="text-muted-foreground">{profile.email ?? "Not set"}</dd></div>
        <div><dt className="font-medium">Role</dt><dd className="text-muted-foreground">{profile.role === "recruiter" ? "Recruiter" : profile.role === "admin" ? "Administrator" : "Job seeker"}</dd></div>
        <div><dt className="font-medium">Member since</dt><dd className="text-muted-foreground">{new Date(profile.created_at).toLocaleDateString()}</dd></div>
      </dl>
    </Card>
  );
}
