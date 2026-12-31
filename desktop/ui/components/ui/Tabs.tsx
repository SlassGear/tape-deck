import React from 'react';
import { cn } from './cn';

export interface SegmentedTabItem<T extends string> {
  value: T;
  label: React.ReactNode;
  title?: string;
  testId?: string;
  badge?: React.ReactNode;
}

export interface SegmentedTabsProps<T extends string> {
  items: SegmentedTabItem<T>[];
  value: T;
  onValueChange: (v: T) => void;
  className?: string;
  testId?: string;
}

export function SegmentedTabs<T extends string>({
  items,
  value,
  onValueChange,
  className,
  testId,
}: SegmentedTabsProps<T>): React.ReactElement {
  return (
    <div
      role="tablist"
      data-testid={testId}
      className={cn(
        'inline-flex items-center gap-0.5 rounded-lg border border-border/70 bg-muted p-1 text-muted-foreground',
        className,
      )}
    >
      {items.map((item) => {
        const active = item.value === value;
        return (
          <button
            key={item.value}
            type="button"
            role="tab"
            aria-selected={active}
            title={item.title}
            data-testid={item.testId}
            onClick={() => onValueChange(item.value)}
            className={cn(
              'inline-flex items-center justify-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-all cursor-pointer whitespace-nowrap',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-background',
              active
                ? 'bg-background text-foreground shadow-xs'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <span>{item.label}</span>
            {item.badge !== undefined && item.badge !== null && (
              <span className="inline-flex items-center">{item.badge}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
