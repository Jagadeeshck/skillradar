"use client";
import { RouteError } from "@/components/ui/route-error";
export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  return <RouteError error={error} retry={retry} title="Your career graph could not be loaded" />;
}
