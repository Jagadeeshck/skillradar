"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { InterviewView } from "./interview-view";
export default function InterviewPage() {
  return (
    <RoleGuard role="job_seeker">
      <InterviewView />
    </RoleGuard>
  );
}
