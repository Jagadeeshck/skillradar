"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { ApplicationsView } from "./applications-view";
export default function ApplicationsPage() {
  return (
    <RoleGuard role="job_seeker">
      <ApplicationsView />
    </RoleGuard>
  );
}
