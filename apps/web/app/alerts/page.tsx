"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { AlertsView } from "./alerts-view";
export default function AlertsPage() {
  return (
    <RoleGuard role="job_seeker">
      <AlertsView />
    </RoleGuard>
  );
}
