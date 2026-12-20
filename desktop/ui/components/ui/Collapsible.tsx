import React from 'react';
import { ChevronDown } from 'lucide-react';
import { cn } from './cn';

export interface CollapsibleSectionProps {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  badge?: React.ReactNode;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  testId?: string;
  headerRight?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}

export function CollapsibleSection({
  title,
  subtitle,
  badge,
  open,
  onOpenChange,
  testId,
  headerRight,
  className,
  children,
}: CollapsibleSectionProps): React.ReactElement {
  return (
    <div
      className={cn(
        'rounded-xl border border-border bg-card text-card-foreground shadow-xs overflow-hidden',
        className,
      )}
    >
      <div className="flex items-center justify-between gap-2 px-4 py-3">
        <button
          type="button"
          data-testid={testId}
          aria-expanded={open}
          onClick={() => onOpenChange(!open)}
          className="flex min-w-0 flex-1 items-center gap-2.5 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-md"
        >
          <ChevronDown
            className={cn(
              'h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-150',
              open ? 'rotate-0' : '-rotate-90',
            )}
          />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold tracking-tight text-foreground truncate">
                {title}
              </span>
              {badge !== undefined && badge !== null && (
                <span className="inline-flex shrink-0 items-center">{badge}</span>
              )}
            </div>
            {subtitle !== undefined && subtitle !== null && (
              <p className="mt-0.5 text-xs text-muted-foreground truncate">{subtitle}</p>
            )}
          </div>
        </button>
        {headerRight !== undefined && headerRight !== null && (
          <div
            className="flex shrink-0 items-center gap-1.5"
            onClick={(e) => e.stopPropagation()}
          >
            {headerRight}
          </div>
        )}
      </div>
      {open && <div className="border-t border-border p-4">{children}</div>}
    </div>
  );
}
