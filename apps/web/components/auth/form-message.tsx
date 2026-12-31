import { CheckCircle2, CircleAlert } from "lucide-react";
import { cn } from "@/lib/utils";

/** Error or success message for a form. Icon, text and colour all carry the state, so colour is never the only cue. */
export function FormMessage({ kind, children }: { kind: "error" | "success"; children: React.ReactNode }) {
  const Icon = kind === "error" ? CircleAlert : CheckCircle2;
  return (
    <p
      role={kind === "error" ? "alert" : "status"}
      className={cn("flex items-start gap-2 rounded-lg border px-3 py-2 text-sm font-medium", kind === "error" ? "border-danger/40 bg-danger/10 text-danger" : "border-success/40 bg-success/10 text-success")}
    >
      <Icon aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{children}</span>
    </p>
  );
}
