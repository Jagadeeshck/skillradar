"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { listNotifications, markAllNotificationsRead, markNotificationRead, type NotificationRead } from "@/lib/api";
import { UNREAD_CHANGED_EVENT } from "@/lib/use-unread-count";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
// Only same-site paths become links.
function safeLink(link: string | null | undefined): string | null {
  return link && link.startsWith("/") && !link.startsWith("//") ? link : null;
}
export function NotificationsView() {
  const [items, setItems] = useState<NotificationRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    listNotifications().then(
      (rows) => {
        setItems(rows);
        setLoading(false);
      },
      () => {
        setError("Could not load notifications.");
        setLoading(false);
      },
    );
  }, []);
  async function read(item: NotificationRead) {
    try {
      const updated = await markNotificationRead(item.id);
      setItems((current) => current.map((row) => (row.id === item.id ? updated : row)));
      window.dispatchEvent(new Event(UNREAD_CHANGED_EVENT));
    } catch {
      setError("Could not mark as read.");
    }
  }
  async function readAll() {
    try {
      await markAllNotificationsRead();
      const now = new Date().toISOString();
      setItems((current) => current.map((row) => ({ ...row, read_at: row.read_at ?? now })));
      window.dispatchEvent(new Event(UNREAD_CHANGED_EVENT));
    } catch {
      setError("Could not mark all as read.");
    }
  }
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-bold tracking-tight">Notifications</h1>
        <button type="button" onClick={() => void readAll()} className="rounded-lg border px-4 py-2 text-sm font-semibold">Mark all as read</button>
      </div>
      {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
      {loading ? <div role="status" aria-label="Loading notifications" className="space-y-3"><Skeleton className="h-20" /><Skeleton className="h-20" /></div> : null}
      {!loading && items.length === 0 ? <EmptyState title="No notifications yet" description="Create an alert to get notified about new jobs." /> : null}
      <ul className="space-y-3">
        {items.map((item) => (
          <li key={item.id} className={`rounded-xl border p-4 shadow-sm ${item.read_at ? "bg-card" : "bg-primary/10"}`}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="font-semibold">{item.title}</p>
                {item.body ? <p className="text-sm text-muted-foreground">{item.body}</p> : null}
                <p className="mt-1 text-xs text-muted-foreground">{new Date(item.created_at).toLocaleString()}</p>
                {safeLink(item.link) ? <Link className="mr-3 text-sm font-semibold text-primary hover:underline" href={safeLink(item.link) as string}>Open</Link> : null}
                {item.job_id ? <Link className="text-sm font-semibold text-primary hover:underline" href={`/jobs/${item.job_id}`}>View job</Link> : null}
              </div>
              {!item.read_at ? <button type="button" onClick={() => void read(item)} className="rounded-lg border px-3 py-1 text-sm">Mark read</button> : null}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
