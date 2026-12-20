import React from 'react';
import { ArrowDownToLine } from 'lucide-react';
import { cn } from '../ui/cn';

export interface DropZoneProps {
  active: boolean;
  hint?: string;
  className?: string;
  testId?: string;
  onDragOver: (e: React.DragEvent) => void;
  onDragLeave: (e: React.DragEvent) => void;
  onDrop: (e: React.DragEvent) => void;
  children: React.ReactNode;
}

export function DropZone({
  active,
  hint,
  className,
  testId,
  onDragOver,
  onDragLeave,
  onDrop,
  children,
}: DropZoneProps): React.ReactElement {
  return (
    <div
      data-testid={testId}
      data-drop-active={active ? 'true' : undefined}
      onDragOver={onDragOver}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
      className={cn(
        'relative rounded-xl transition-all duration-150',
        active &&
          'daw-drop-active border-dashed ring-2 ring-ring/45 ring-offset-2 ring-offset-background',
        className,
      )}
    >
      {active && hint && (
        <div
          className="pointer-events-none absolute inset-x-0 top-2.5 z-20 flex justify-center px-3"
          aria-live="polite"
        >
          <span className="inline-flex items-center gap-1.5 rounded-full bg-primary px-3 py-1 text-xs font-medium text-primary-foreground shadow-md">
            <ArrowDownToLine className="h-3.5 w-3.5" />
            <span>{hint}</span>
          </span>
        </div>
      )}
      {children}
    </div>
  );
}
