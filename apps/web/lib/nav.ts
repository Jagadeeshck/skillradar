export type Role = "job_seeker" | "recruiter" | "admin";
export type NavIcon = "dashboard" | "jobs" | "companies" | "resume" | "profile" | "ingestion" | "candidates" | "applications" | "alerts" | "notifications";
export type NavItem = { href: string; label: string; icon: NavIcon; disabled?: boolean };

// Paths that need a signed-in user (enforced in proxy.ts). /jobs and /companies stay public.
export const PROTECTED_PATHS = ["/resume", "/applications", "/alerts", "/notifications", "/profile", "/ingestion", "/recruiter", "/complete-registration"];

export function isProtectedPath(pathname: string): boolean {
  return PROTECTED_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

// role === null means anonymous; role === undefined is not used. Ingestion is shown to admins only.
export function navFor(role: Role | null): NavItem[] {
  const jobs: NavItem = { href: "/jobs", label: "Jobs", icon: "jobs" };
  const companies: NavItem = { href: "/companies", label: "Companies", icon: "companies" };
  const profile: NavItem = { href: "/profile", label: "Profile", icon: "profile" };
  const ingestion: NavItem = { href: "/ingestion", label: "Ingestion", icon: "ingestion" };
  let items: NavItem[];
  if (role === "job_seeker") {
    items = [{ href: "/dashboard", label: "Dashboard", icon: "dashboard" }, jobs, companies, { href: "/resume", label: "Resume", icon: "resume" },
      { href: "/applications", label: "Applications", icon: "applications" },
      { href: "/alerts", label: "Alerts", icon: "alerts" },
      { href: "/notifications", label: "Notifications", icon: "notifications" },
      profile,
    ];
  } else if (role === "recruiter") {
    items = [jobs, companies, profile, { href: "#", label: "Candidate search (coming soon)", icon: "candidates", disabled: true }];
  } else if (role === "admin") {
    items = [ingestion, jobs, companies, profile];
  } else {
    items = [{ href: "/dashboard", label: "Dashboard", icon: "dashboard" }, jobs, companies];
  }
  return items;
}
