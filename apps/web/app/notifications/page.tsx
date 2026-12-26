"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { NotificationsView } from "./notifications-view";
export default function NotificationsPage() {
  return (
    <RoleGuard role="job_seeker">
      <NotificationsView />
    </RoleGuard>
  );
}
