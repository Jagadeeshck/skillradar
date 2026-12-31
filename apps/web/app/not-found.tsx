import { ButtonLink } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";

export default function NotFound() {
  return <EmptyState title="Page not found" description="We could not find what you were looking for." action={<ButtonLink href="/">Back to the market</ButtonLink>} />;
}
