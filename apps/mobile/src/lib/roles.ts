import type { UserRole } from "@skillradar/shared";

export type TabName = "jobs" | "resume" | "profile";

/** Recruiters see jobs and profile; the resume tab is for job seekers only. */
export function visibleTabs(role: UserRole | null | undefined): TabName[] {
  return role === "recruiter" ? ["jobs", "profile"] : ["jobs", "resume", "profile"];
}

export function isTabVisible(role: UserRole | null | undefined, tab: TabName): boolean {
  return visibleTabs(role).includes(tab);
}

export const ROLE_LABELS: Record<UserRole, string> = {
  job_seeker: "Job seeker",
  recruiter: "Recruiter",
};
