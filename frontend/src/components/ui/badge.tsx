import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium transition-colors",
  {
    variants: {
      variant: {
        default: "border-white/10 bg-white/[0.05] text-zinc-300",
        emerald: "border-emerald-500/25 bg-emerald-500/10 text-emerald-300",
        amber: "border-amber-500/25 bg-amber-500/10 text-amber-300",
        sky: "border-sky-500/25 bg-sky-500/10 text-sky-300",
        danger: "border-red-500/25 bg-red-500/10 text-red-300",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
