"use client";

import { RoleGuard } from "@/components/auth/role-guard";
import { SearchView } from "./search-view";

export default function RecruiterSearchPage() {
  return (
    <RoleGuard role="recruiter">
      <SearchView />
    </RoleGuard>
  );
}
