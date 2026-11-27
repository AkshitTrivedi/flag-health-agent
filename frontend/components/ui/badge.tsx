import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide",
  {
    variants: {
      variant: {
        blocker: "border-rose-500/40 bg-rose-500/15 text-rose-300",
        warning: "border-amber-500/40 bg-amber-500/15 text-amber-300",
        ok: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
        neutral: "border-zinc-700 bg-zinc-800/80 text-zinc-300",
        info: "border-indigo-500/40 bg-indigo-500/15 text-indigo-300",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
