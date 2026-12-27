import React, { useEffect, useRef, useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { cn } from './cn';

const storageKey = (id: string) => `tape-deck:disclosure:${id}`;

function readRemembered(id?: string): boolean | undefined {
  if (!id) return undefined;
  try {
    const raw = window.localStorage.getItem(storageKey(id));
    if (raw === '1') return true;
    if (raw === '0') return false;
  } catch {
    // Ignore restricted storage
  }
  return undefined;
}

function writeRemembered(id: string | undefined, open: boolean): void {
  if (!id) return;
  try {
    window.localStorage.setItem(storageKey(id), open ? '1' : '0');
  } catch {
    // Ignore restricted storage
  }
}

export interface QuietDisclosureProps {
  /** Optional persistence key (remembered in localStorage). */
  persistId?: string;
  title: React.ReactNode;
  /** Compact live status/summary shown right beside title even when collapsed. */
  note?: React.ReactNode;
  /** Optional trailing actions rendered inside header without toggling disclosure. */
  actions?: React.ReactNode;
  defaultOpen?: boolean;
  /** When true (or incremented), forces open regardless of remembered state (e.g. errors/issues). */
  force?: boolean | number;
  /** Controlled open state (optional). */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /** Compact low-chrome style for secondary sections inside cards/dialogs. */
  compact?: boolean;
  className?: string;
  bodyClassName?: string;
  testId?: string;
  children: React.ReactNode;
}

/**
 * Magi Dock SettingsDisclosure-inspired progressive disclosure:
 * - Always shows title + live non-default `note` at rest.
 * - Remembers open/closed per viewer when `persistId` is provided.
 * - `force` auto-expands when user attention is needed (e.g. QA issues or active warnings).
 */
export function QuietDisclosure({
  persistId,
  title,
  note,
  actions,
  defaultOpen = false,
  force = false,
  open: controlledOpen,
  onOpenChange,
  compact = false,
  className,
  bodyClassName,
  testId,
  children,
}: QuietDisclosureProps): React.ReactElement {
  const [internalOpen, setInternalOpen] = useState<boolean>(
    () => Boolean(force) || (readRemembered(persistId) ?? defaultOpen),
  );
  const isControlled = controlledOpen !== undefined;
  const open = isControlled ? controlledOpen : internalOpen;
  const onOpenChangeRef = useRef(onOpenChange);
  onOpenChangeRef.current = onOpenChange;
  const prevForceRef = useRef(force);

  useEffect(() => {
    const prev = prevForceRef.current;
    prevForceRef.current = force;
    if (!force || force === prev) return;
    if (!isControlled) setInternalOpen(true);
    onOpenChangeRef.current?.(true);
  }, [force, isControlled]);

  function toggle() {
    const next = !open;
    if (!isControlled) setInternalOpen(next);
    writeRemembered(persistId, next);
    onOpenChange?.(next);
  }

  return (
    <div
      className={cn(
        compact
          ? 'rounded-lg border border-border/70 bg-muted/20'
          : 'rounded-lg border border-border bg-card',
        className,
      )}
    >
      <div
        className={cn(
          'flex items-center justify-between gap-2',
          compact ? 'px-2.5 py-1.5' : 'px-3 py-2',
        )}
      >
        <button
          type="button"
          data-testid={testId}
          aria-expanded={open}
          onClick={toggle}
          className="flex min-w-0 flex-1 items-center gap-1.5 text-left transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-xs cursor-pointer"
        >
          <ChevronRight
            className={cn(
              'h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform duration-150',
              open && 'rotate-90',
            )}
            aria-hidden="true"
          />
          <span
            className={cn(
              'shrink-0 max-w-[75%] truncate font-medium text-foreground',
              compact ? 'text-[11px]' : 'text-xs',
            )}
          >
            {title}
          </span>
          {note && (
            <span className="min-w-0 flex-1 truncate text-[11px] font-normal text-muted-foreground">
              {note}
            </span>
          )}
        </button>
        {actions && (
          <div className="flex shrink-0 items-center gap-1.5" onClick={e => e.stopPropagation()}>
            {actions}
          </div>
        )}
      </div>
      {open && (
        <div
          className={cn(
            'border-t border-border/70',
            compact ? 'px-2.5 py-2' : 'px-3 py-2.5',
            bodyClassName,
          )}
        >
          {children}
        </div>
      )}
    </div>
  );
}
