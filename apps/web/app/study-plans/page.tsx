"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { StudyPlansView } from "./study-plans-view";
export default function StudyPlansPage() {
  return (
    <RoleGuard role="job_seeker">
      <StudyPlansView />
    </RoleGuard>
  );
}
