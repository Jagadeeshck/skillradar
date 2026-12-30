export type Role = "job_seeker" | "recruiter" | "admin";
export type NavIcon = "dashboard" | "career" | "jobs" | "companies" | "resume" | "profile" | "ingestion" | "candidates" | "applications" | "alerts" | "notifications" | "market" | "skills" | "studyplan" | "interview" | "graph" | "agent";
export type NavItem = { href: string; label: string; icon: NavIcon; disabled?: boolean };

// Paths that need a signed-in user (enforced in proxy.ts). /jobs and /companies stay public.
export const PROTECTED_PATHS = ["/career", "/resume", "/applications", "/alerts", "/notifications", "/profile", "/ingestion", "/skills", "/study-plans", "/interview", "/agent", "/skill-graph", "/recruiter", "/complete-registration"];

export function isProtectedPath(pathname: string): boolean {
  return PROTECTED_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

// role === null means anonymous; role === undefined is not used. Ingestion is shown to admins only.
export function navFor(role: Role | null): NavItem[] {
  const market: NavItem = { href: "/", label: "Market", icon: "market" };
  const jobs: NavItem = { href: "/jobs", label: "Jobs", icon: "jobs" };
  const companies: NavItem = { href: "/companies", label: "Companies", icon: "companies" };
  const profile: NavItem = { href: "/profile", label: "Profile", icon: "profile" };
  const ingestion: NavItem = { href: "/ingestion", label: "Ingestion", icon: "ingestion" };
  let items: NavItem[];
  if (role === "job_seeker") {
    items = [{ href: "/career", label: "Career", icon: "career" }, market, { href: "/dashboard", label: "Dashboard", icon: "dashboard" }, jobs, companies, { href: "/resume", label: "Resume", icon: "resume" },
      { href: "/skills", label: "Skills", icon: "skills" },
      { href: "/study-plans", label: "Study plan", icon: "studyplan" },
      { href: "/skill-graph", label: "Skill graph", icon: "graph" },
      { href: "/interview", label: "Interview", icon: "interview" },
      { href: "/agent", label: "Agent", icon: "agent" },
      { href: "/applications", label: "Applications", icon: "applications" },
      { href: "/alerts", label: "Alerts", icon: "alerts" },
      { href: "/notifications", label: "Notifications", icon: "notifications" },
      profile,
    ];
  } else if (role === "recruiter") {
    items = [market, jobs, companies, profile, { href: "/recruiter/search", label: "Candidate search", icon: "candidates" }];
  } else if (role === "admin") {
    items = [market, ingestion, jobs, companies, profile];
  } else {
    items = [market, { href: "/dashboard", label: "Dashboard", icon: "dashboard" }, jobs, companies];
  }
  return items;
}
