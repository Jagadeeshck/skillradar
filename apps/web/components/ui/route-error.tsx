"use client";
import { useEffect } from "react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
/** Error boundary body for a route. Next 16 passes `retry`, not `reset`. */
export function RouteError({ error, retry, title }: { error: unknown; retry: () => void; title: string }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <div role="alert">
      <EmptyState title={title} description="Try again, and if it keeps happening come back in a few minutes." action={<Button onClick={() => retry()}>Try again</Button>} />
    </div>
  );
}
