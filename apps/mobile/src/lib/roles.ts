import type { SignupRole, UserRole } from "@skillradar/shared";

export type TabName = "jobs" | "resume" | "applications" | "alerts" | "profile";

/** Recruiters and admins see jobs and profile; resume, applications and alerts are for job seekers only. */
export function visibleTabs(role: UserRole | null | undefined): TabName[] {
  return role === "recruiter" || role === "admin" ? ["jobs", "profile"] : ["jobs", "resume", "applications", "alerts", "profile"];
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
