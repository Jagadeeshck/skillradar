"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect } from "react";

import { captureRouteTransaction } from "@/lib/rum";
import { trackEvent } from "@/lib/telemetry";

export function PageViewTracker() {
  const pathname = usePathname();
  const searchParams = useSearchParams();

  useEffect(() => {
    const query = searchParams.toString();
    const page = query ? `${pathname}?${query}` : pathname;
    captureRouteTransaction(pathname);
    void trackEvent("page.view", { has_query: Boolean(query) }, page);
  }, [pathname, searchParams]);

  return null;
}
