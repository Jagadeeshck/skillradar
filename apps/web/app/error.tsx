"use client";

import { useEffect } from "react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <div role="alert">
      <EmptyState title="Something went wrong" description="The page could not be loaded. Try again, and if it keeps happening come back in a few minutes." action={<Button onClick={() => retry()}>Try again</Button>} />
    </div>
  );
}
