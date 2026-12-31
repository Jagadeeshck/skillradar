import { ArrowDownRight, ArrowRight, ArrowUpRight } from "lucide-react";
import { formatPointChange } from "@skillradar/shared";
import { Pill } from "@/components/ui/pill";

/** Change in percentage points. Direction is shown by icon and sign, not colour alone. */
export function TrendChip({ changePp, label }: { changePp: number | null | undefined; label?: string }) {
  if (changePp == null || !Number.isFinite(changePp)) return null;
  const rounded = Math.round(changePp * 10) / 10;
  const direction = rounded > 0 ? "up" : rounded < 0 ? "down" : "flat";
  const Icon = direction === "up" ? ArrowUpRight : direction === "down" ? ArrowDownRight : ArrowRight;
  const text = formatPointChange(changePp);
  return (
    <Pill tone={direction === "up" ? "success" : direction === "down" ? "danger" : "neutral"} data-direction={direction} aria-label={`${label ?? "Change"} ${text}`}>
      <Icon className="h-3 w-3" aria-hidden="true" />
      {text}
    </Pill>
  );
}
