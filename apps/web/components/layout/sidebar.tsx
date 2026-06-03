import Link from "next/link";
import { BarChart3, Briefcase, Building2, DatabaseZap, FileText, UserRound } from "lucide-react";

const nav = [
  { href: "/dashboard", label: "Dashboard", icon: BarChart3 },
  { href: "/jobs", label: "Jobs", icon: Briefcase },
  { href: "/ingestion", label: "Ingestion", icon: DatabaseZap },
  { href: "/companies", label: "Companies", icon: Building2 },
  { href: "/resume", label: "Resume", icon: FileText },
  { href: "/profile", label: "Profile", icon: UserRound },
];

export function Sidebar() {
  return (
    <aside className="hidden min-h-screen w-64 border-r bg-white px-5 py-6 lg:block">
      <Link href="/dashboard" className="text-xl font-bold tracking-tight text-primary">SkillRadar</Link>
      <nav className="mt-8 space-y-2">
        {nav.map((item) => (
          <Link key={item.href} href={item.href} className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-muted">
            <item.icon className="h-4 w-4" />
            {item.label}
          </Link>
        ))}
      </nav>
    </aside>
  );
}
