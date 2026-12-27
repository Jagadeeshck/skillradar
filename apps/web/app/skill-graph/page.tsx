"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { SkillGraphView } from "./skill-graph-view";
export default function SkillGraphPage() {
  return (
    <RoleGuard role="job_seeker">
      <SkillGraphView />
    </RoleGuard>
  );
}
