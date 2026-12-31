"use client";
import { RoleGuard } from "@/components/auth/role-guard";
import { PageHeader } from "@/components/ui/page-header";
import { CareerView } from "./career-view";
export default function CareerPage() {
  return (
    <RoleGuard role="job_seeker">
      <div className="space-y-6">
        <PageHeader eyebrow="Where you fit" title="Your career graph" description="Start from the work in your resume, then follow a role to the places and companies hiring for it. Fit is measured out of 100%." />
        <CareerView />
      </div>
    </RoleGuard>
  );
}
