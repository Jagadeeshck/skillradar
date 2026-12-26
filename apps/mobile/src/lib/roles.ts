import type { SignupRole, UserRole } from "@skillradar/shared";

export type TabName = "jobs" | "resume" | "applications" | "alerts" | "search" | "profile";

/** Job seekers get resume, applications and alerts; recruiters get search; admins see jobs and profile only. */
export function visibleTabs(role: UserRole | null | undefined): TabName[] {
  if (role === "recruiter") return ["jobs", "search", "profile"];
  if (role === "admin") return ["jobs", "profile"];
  return ["jobs", "resume", "applications", "alerts", "profile"];
}

export function isTabVisible(role: UserRole | null | undefined, tab: TabName): boolean {
  return visibleTabs(role).includes(tab);
}

export const ROLE_LABELS: Record<UserRole, string> = {
  job_seeker: "Job seeker",
  recruiter: "Recruiter",
  admin: "Administrator",
};

/** Roles offered on the signup screens. Recruiter only when self-signup is enabled. */
export function signupRoles(allowRecruiter: boolean): SignupRole[] {
  return allowRecruiter ? ["job_seeker", "recruiter"] : ["job_seeker"];
}
