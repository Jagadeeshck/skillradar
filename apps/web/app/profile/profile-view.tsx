"use client";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton as Shimmer } from "@/components/ui/skeleton";
import { useAuth } from "@/components/auth/auth-provider";
import { getProfileOverview, type ProfileOverview } from "@/lib/api";
import { CareerRoles } from "./career-roles";
import { OverviewSections } from "./overview-sections";
const ROLE_LABELS: Record<string, string> = { recruiter: "Recruiter", admin: "Administrator", job_seeker: "Job seeker" };
function AccountCard({ name, email, role, created }: { name: string | null | undefined; email: string | null | undefined; role: string; created: string }) {
  return (
    <Card>
      <CardTitle>Account</CardTitle>
      <dl className="mt-4 space-y-3 text-sm">
        <div><dt className="font-medium">Display name</dt><dd className="text-muted-foreground">{name ?? "Not set"}</dd></div>
        <div><dt className="font-medium">Email</dt><dd className="text-muted-foreground">{email ?? "Not set"}</dd></div>
        <div><dt className="font-medium">Role</dt><dd className="text-muted-foreground">{ROLE_LABELS[role] ?? "Job seeker"}</dd></div>
        <div><dt className="font-medium">Member since</dt><dd className="text-muted-foreground">{new Date(created).toLocaleDateString()}</dd></div>
      </dl>
    </Card>
  );
}
function Skeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading your profile">
      {[0, 1, 2].map((i) => <Shimmer key={i} className="h-32 rounded-xl" />)}
    </div>
  );
}
function SeekerProfile() {
  const [data, setData] = useState<ProfileOverview | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let alive = true;
    getProfileOverview(attempt > 0).then((result) => alive && setData(result)).catch(() => alive && setError(true));
    return () => {
      alive = false;
    };
  }, [attempt]);
  if (error) {
    return (
      <Card role="alert">
        <CardTitle>Profile</CardTitle>
        <p className="mt-3 text-sm text-muted-foreground">Your profile could not be loaded. Check your connection and try again.</p>
        <Button className="mt-3" onClick={() => {
          setError(false);
          setAttempt((n) => n + 1);
        }}>Try again</Button>
      </Card>
    );
  }
  if (!data) return <Skeleton />;
  return (
    <div className="space-y-4">
      <OverviewSections data={data} />
      <CareerRoles />
    </div>
  );
}
export function ProfileView() {
  const { loading, profile } = useAuth();
  if (loading) return <Skeleton />;
  if (!profile) return <EmptyState title="No profile loaded" description="The API may be unreachable or registration is incomplete." />;
  if (profile.role !== "job_seeker") return <AccountCard name={profile.display_name} email={profile.email} role={profile.role} created={profile.created_at} />;
  return <SeekerProfile />;
}
