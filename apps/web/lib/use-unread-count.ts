"use client";
import { useEffect, useState } from "react";
import { getUnreadCount } from "@/lib/api";
const POLL_MS = 60_000;
export const UNREAD_CHANGED_EVENT = "skillradar:unread-changed";
// Polls the unread notification count; only active when `enabled` (signed-in job seekers).
export function useUnreadCount(enabled: boolean): number {
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    const load = () => {
      getUnreadCount().then(
        (value) => {
          if (!cancelled) setCount(value);
        },
        () => undefined,
      );
    };
    load();
    const timer = setInterval(load, POLL_MS);
    window.addEventListener(UNREAD_CHANGED_EVENT, load);
    return () => {
      cancelled = true;
      clearInterval(timer);
      window.removeEventListener(UNREAD_CHANGED_EVENT, load);
    };
  }, [enabled]);
  return enabled ? count : 0;
}
