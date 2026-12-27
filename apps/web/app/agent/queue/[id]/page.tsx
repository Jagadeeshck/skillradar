"use client";

import { useParams } from "next/navigation";
import { RoleGuard } from "@/components/auth/role-guard";
import { ReviewView } from "./review-view";

export default function AgentReviewPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  return (
    <RoleGuard role="job_seeker">
      {Number.isInteger(id) && id > 0 ? <ReviewView id={id} /> : <p className="text-sm font-medium text-red-600">Item not found.</p>}
    </RoleGuard>
  );
}
