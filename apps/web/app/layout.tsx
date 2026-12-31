import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import { AuthProvider } from "@/components/auth/auth-provider";
import { MobileTopbar } from "@/components/layout/mobile-topbar";
import { Sidebar } from "@/components/layout/sidebar";
import { THEME_INIT_SCRIPT } from "@/components/theme/theme-script";
import { PageViewTracker } from "@/components/telemetry/page-view-tracker";
import { RUMProvider } from "@/components/telemetry/rum-provider";

export const metadata: Metadata = {
  title: "SkillRadar",
  description: "AI-powered career intelligence for high-fit technology roles",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the inline script adds the "dark" class before React hydrates.
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-primary-foreground">
          Skip to main content
        </a>
        <AuthProvider>
          <div className="flex min-h-screen">
            <Sidebar />
            <div className="flex min-w-0 flex-1 flex-col">
              <MobileTopbar />
              <main id="main" tabIndex={-1} className="flex-1 p-4 sm:p-6 lg:p-10">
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
