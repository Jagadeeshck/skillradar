import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const cardVariants = cva("rounded-xl border p-6 text-card-foreground", {
  variants: {
    variant: {
      default: "bg-card shadow-sm",
      glass: "glass shadow-card",
      glow: "bg-card glow",
      interactive: "bg-card shadow-sm transition duration-200 hover:-translate-y-0.5 hover:shadow-glow focus-within:shadow-glow",
    },
  },
  defaultVariants: { variant: "default" },
});

export type CardProps = React.HTMLAttributes<HTMLDivElement> & VariantProps<typeof cardVariants>;

export function Card({ className, variant, ...props }: CardProps) {
  return <div className={cn(cardVariants({ variant }), className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-sm font-semibold tracking-wide text-muted-foreground", className)} {...props} />;
}
