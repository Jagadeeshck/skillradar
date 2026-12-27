"use client";

import { RoleGuard } from "@/components/auth/role-guard";
import { SettingsView } from "./settings-view";

export default function AgentSettingsPage() {
  return (
    <RoleGuard role="job_seeker">
      <SettingsView />
    </RoleGuard>
  );
}
