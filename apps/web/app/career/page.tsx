"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { CareerView } from "./career-view";
export default function CareerPage() {
  return (
    <RoleGuard role="job_seeker">
      <div className="space-y-6">
        <h1 className="text-3xl font-bold tracking-tight">Your career graph</h1>
        <p className="text-sm text-muted-foreground">Start from the work in your resume, then follow a role to the places and companies hiring for it. Fit is measured out of 100%.</p>
        <CareerView />
      </div>
    </RoleGuard>
  );
}
