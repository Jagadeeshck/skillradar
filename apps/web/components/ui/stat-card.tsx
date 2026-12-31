import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type StatCardProps = {
  title: string;
  value: string;
  detail?: string;
  icon?: React.ReactNode;
  /** Optional trend chip or sparkline shown beside the value. */
  trend?: React.ReactNode;
  className?: string;
};

/** Headline number with a label, supporting line and optional trend. */
export function StatCard({ title, value, detail, icon, trend, className }: StatCardProps) {
  return (
    <Card variant="interactive" className={cn("animate-fade-up", className)}>
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-muted-foreground">{title}</h3>
        {icon ? <span className="grid h-8 w-8 place-items-center rounded-lg bg-primary/10 text-primary" aria-hidden="true">{icon}</span> : null}
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <span className="tabular text-3xl font-bold tracking-tight">{value}</span>
        {trend}
      </div>
      {detail ? <p className="mt-2 text-sm text-muted-foreground">{detail}</p> : null}
    </Card>
  );
}
