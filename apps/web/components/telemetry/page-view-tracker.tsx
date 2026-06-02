"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect } from "react";

import { trackEvent } from "@/lib/telemetry";

export function PageViewTracker() {
  const pathname = usePathname();
  const searchParams = useSearchParams();

  useEffect(() => {
    const query = searchParams.toString();
    void trackEvent("page.view", { has_query: Boolean(query) }, query ? `${pathname}?${query}` : pathname);
  }, [pathname, searchParams]);

  return null;
}
