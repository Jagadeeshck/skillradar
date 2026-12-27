import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import "./globals.css";
import { AuthProvider } from "@/components/auth/auth-provider";
import { Sidebar } from "@/components/layout/sidebar";
import { PageViewTracker } from "@/components/telemetry/page-view-tracker";
import { RUMProvider } from "@/components/telemetry/rum-provider";

export const metadata: Metadata = {
  title: "SkillRadar",
  description: "AI-powered career intelligence for high-fit technology roles",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>
        <div className="flex min-h-screen">
          <Sidebar />
          <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex items-center border-b bg-white px-6 py-3 lg:hidden">
            <Link href="/" className="block">
              {/* eslint-disable-next-line @next/next/no-img-element -- static SVG, no optimisation needed */}
              <img src="/brand/skillradar-mark.svg" alt="SkillRadar" width={32} height={32} />
            </Link>
          </header>
          <main className="flex-1 p-6 lg:p-10">
            <Suspense fallback={null}>
              <RUMProvider />
              <PageViewTracker />
            </Suspense>
            {children}
          </main>
          </div>
        </div>
        </AuthProvider>
      </body>
    </html>
  );
}
