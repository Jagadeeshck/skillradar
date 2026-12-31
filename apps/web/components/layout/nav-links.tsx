"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, Bot, Bell, BellRing, BookOpen, Briefcase, Building2, ClipboardList, Compass, DatabaseZap, FileText, Globe, LogIn, LogOut, MessagesSquare, Network, Radar, Search, UserRound, type LucideIcon } from "lucide-react";
import { useAuth } from "@/components/auth/auth-provider";
import { useUnreadCount } from "@/lib/use-unread-count";
import { navFor, type NavIcon } from "@/lib/nav";
import { cn } from "@/lib/utils";

const icons: Record<NavIcon, LucideIcon> = {
  dashboard: BarChart3,
  career: Compass,
  jobs: Briefcase,
  companies: Building2,
  resume: FileText,
  profile: UserRound,
  ingestion: DatabaseZap,
  candidates: Search,
  applications: ClipboardList,
  alerts: BellRing,
  notifications: Bell,
  market: Globe,
  skills: Radar,
  studyplan: BookOpen,
  interview: MessagesSquare,
  graph: Network,
  agent: Bot,
};

export function isActivePath(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

const itemClass = "flex min-h-11 items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-muted-foreground transition-colors lg:min-h-10";

/** Navigation list shared by the desktop sidebar and the mobile drawer. `onNavigate` lets the drawer close itself. */
export function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const { session, role, loading, signOut } = useAuth();
  const pathname = usePathname();
  const items = navFor(role);
  const unread = useUnreadCount(role === "job_seeker" && !!session);
  return (
    <nav aria-label="Main" className="space-y-1">
      {items.map((item) => {
        const Icon = icons[item.icon];
        if (item.disabled) {
          return (
            <span key={item.label} aria-disabled="true" className={cn(itemClass, "cursor-not-allowed opacity-50")}>
              <Icon className="h-4 w-4" aria-hidden="true" />
              {item.label}
            </span>
          );
        }
        const active = isActivePath(pathname, item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(itemClass, "hover:bg-muted hover:text-foreground", active && "bg-primary/10 text-primary")}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
            {item.label}
            {item.icon === "notifications" && unread > 0 ? (
              <span className="ml-auto rounded-full bg-primary px-2 py-0.5 text-xs font-semibold text-primary-foreground" aria-label={`${unread} unread`}>
                {unread}
              </span>
            ) : null}
          </Link>
        );
      })}
      {!loading && !session ? (
        <Link href="/login" onClick={onNavigate} className={cn(itemClass, "hover:bg-muted hover:text-foreground")}>
          <LogIn className="h-4 w-4" aria-hidden="true" />
          Sign in
        </Link>
      ) : null}
      {session ? (
        <button
          type="button"
          onClick={() => {
            onNavigate?.();
            void signOut();
          }}
          className={cn(itemClass, "w-full hover:bg-muted hover:text-foreground")}
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
          Sign out
        </button>
      ) : null}
    </nav>
  );
}

export function homeHref(role: string | null): string {
  return role === "recruiter" || role === "admin" ? "/jobs" : "/dashboard";
}
