import { StatCard } from "@/components/ui/stat-card";

/** Kept as the stable entry point for pages; delegates to StatCard. */
export function MetricCard({ title, value, detail, icon, trend }: { title: string; value: string; detail: string; icon?: React.ReactNode; trend?: React.ReactNode }) {
  return <StatCard title={title} value={value} detail={detail} icon={icon} trend={trend} />;
}
