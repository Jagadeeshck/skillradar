"use client";

import Link from "next/link";
import { BarChart3, Bot, Bell, BellRing, BookOpen, Briefcase, Building2, ClipboardList, Compass, DatabaseZap, FileText, Globe, LogIn, LogOut, MessagesSquare, Network, Radar, Search, UserRound, type LucideIcon } from "lucide-react";
import { useAuth } from "@/components/auth/auth-provider";
import { useUnreadCount } from "@/lib/use-unread-count";
import { navFor, type NavIcon } from "@/lib/nav";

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

export function Sidebar() {
  const { session, role, loading, signOut } = useAuth();
  const items = navFor(role);
  const unread = useUnreadCount(role === "job_seeker" && !!session);
  const itemClass = "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-700";
  return (
    <aside className="hidden min-h-screen w-64 border-r bg-white px-5 py-6 lg:block">
      <Link href={role === "recruiter" || role === "admin" ? "/jobs" : "/dashboard"} className="block">
        {/* eslint-disable-next-line @next/next/no-img-element -- static SVG, no optimisation needed */}
        <img src="/brand/skillradar-logo-light.svg" alt="SkillRadar" width={175} height={40} />
      </Link>
      <nav className="mt-8 space-y-2">
        {items.map((item) => {
          const Icon = icons[item.icon];
          if (item.disabled) {
            return (
              <span key={item.label} aria-disabled="true" className={`${itemClass} cursor-not-allowed opacity-50`}>
                <Icon className="h-4 w-4" />
                {item.label}
              </span>
            );
          }
          return (
            <Link key={item.href} href={item.href} className={`${itemClass} hover:bg-muted`}>
              <Icon className="h-4 w-4" />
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
          <Link href="/login" className={`${itemClass} hover:bg-muted`}>
            <LogIn className="h-4 w-4" />
            Sign in
          </Link>
        ) : null}
        {session ? (
          <button type="button" onClick={() => void signOut()} className={`${itemClass} w-full hover:bg-muted`}>
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        ) : null}
      </nav>
    </aside>
  );
}
