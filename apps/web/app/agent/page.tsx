"use client";

import { RoleGuard } from "@/components/auth/role-guard";
import { AgentView } from "./agent-view";

export default function AgentPage() {
  return (
    <RoleGuard role="job_seeker">
      <AgentView />
    </RoleGuard>
  );
}
