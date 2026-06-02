import { Card, CardTitle } from "@/components/ui/card";

export function MetricCard({ title, value, detail }: { title: string; value: string; detail: string }) {
  return (
    <Card>
      <CardTitle>{title}</CardTitle>
      <div className="mt-3 text-3xl font-semibold tracking-tight">{value}</div>
      <p className="mt-2 text-sm text-muted-foreground">{detail}</p>
    </Card>
  );
}
