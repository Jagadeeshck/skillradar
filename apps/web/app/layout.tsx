import type { Metadata } from "next";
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
          <main className="flex-1 p-6 lg:p-10">
            <Suspense fallback={null}>
              <RUMProvider />
              <PageViewTracker />
            </Suspense>
            {children}
          </main>
        </div>
        </AuthProvider>
      </body>
    </html>
  );
}
