import { cva, type VariantProps } from "class-variance-authority";
import Link from "next/link";
import { cn } from "@/lib/utils";

export const buttonVariants = cva(
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition duration-150 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primary: "bg-primary text-primary-foreground shadow-sm hover:brightness-110",
        secondary: "border bg-card text-card-foreground hover:bg-muted",
        ghost: "text-foreground hover:bg-muted",
      },
    },
    defaultVariants: { variant: "primary" },
  },
);

type Variant = VariantProps<typeof buttonVariants>;

export function Button({ className, variant, type = "button", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & Variant) {
  return <button type={type} className={cn(buttonVariants({ variant }), className)} {...props} />;
}

export function ButtonLink({ className, variant, href, ...props }: Omit<React.ComponentProps<typeof Link>, "href"> & Variant & { href: string }) {
  return <Link href={href} className={cn(buttonVariants({ variant }), className)} {...props} />;
}
