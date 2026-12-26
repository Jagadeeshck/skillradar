"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { SkillsView } from "./skills-view";
export default function SkillsPage() {
  return (
    <RoleGuard role="job_seeker">
      <SkillsView />
    </RoleGuard>
  );
}
