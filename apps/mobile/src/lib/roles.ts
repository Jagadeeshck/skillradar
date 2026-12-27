import type { SignupRole, UserRole } from "@skillradar/shared";

export type TabName = "market" | "skills" | "jobs" | "resume" | "applications" | "agent" | "alerts" | "search" | "profile";

/** Everyone sees market and jobs. Job seekers also get skills, resume, applications, the agent and alerts; recruiters get search. */
export function visibleTabs(role: UserRole | null | undefined): TabName[] {
  if (role === "recruiter") return ["market", "jobs", "search", "profile"];
  if (role === "admin") return ["market", "jobs", "profile"];
  return ["market", "jobs", "skills", "resume", "applications", "agent", "alerts", "profile"];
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
