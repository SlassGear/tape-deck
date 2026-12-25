import React from 'react';
import { cn } from './cn';

export type BadgeVariant = 'default' | 'secondary' | 'outline' | 'action' | 'success' | 'warning' | 'destructive';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  default: 'border-transparent bg-primary text-primary-foreground',
  secondary: 'border-transparent bg-secondary text-secondary-foreground',
  outline: 'border-border bg-transparent text-foreground',
  action: 'border-action/35 bg-action/10 text-action-text',
  success: 'border-border bg-raised text-foreground',
  warning: 'border-warning/35 bg-warning/10 text-warning-foreground',
  destructive: 'border-destructive/30 bg-destructive/10 text-destructive',
};

export const Badge = React.forwardRef<HTMLSpanElement, BadgeProps>(
  ({ className, variant = 'default', ...props }, ref) => (
    <span
      ref={ref}
      className={cn(
        'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium leading-tight whitespace-nowrap transition-colors',
        VARIANT_CLASSES[variant],
        className,
      )}
      {...props}
    />
  ),
);

Badge.displayName = 'Badge';
