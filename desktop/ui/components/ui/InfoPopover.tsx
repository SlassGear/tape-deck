import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { HelpCircle } from 'lucide-react';
import { cn } from './cn';

export interface InfoPopoverProps {
  /** Short accessible label for the trigger button. */
  label: string;
  /** Concise explanation text or rich content revealed on click/keyboard activation. */
  children: React.ReactNode;
  /** Optional preferred horizontal alignment relative to trigger. */
  align?: 'left' | 'right' | 'center';
  /** Optional extra class on the trigger button. */
  className?: string;
  /** Optional data-testid for the trigger button. */
  testId?: string;
}

/**
 * Magi Dock-inspired calm contextual help popover:
 * - Replaces permanent explanatory paragraphs on cards and forms.
 * - Uses fixed viewport-clamped placement (flipping upward near bottom edge) so scrolling panels never clip it.
 * - Opens on click/Enter/Space; Escape closes only this popover and restores focus.
 * - Outside pointerdown, scroll/resize, or opening another InfoPopover cleanly dismisses it.
 */
export function InfoPopover({
  label,
  children,
  align = 'right',
  className,
  testId,
}: InfoPopoverProps): React.ReactElement {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number }>({ left: -9999, top: -9999 });
  const rootRef = useRef<HTMLSpanElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const panelId = useId();

  useLayoutEffect(() => {
    if (!open) return;
    const trigger = triggerRef.current;
    const panel = panelRef.current;
    if (!trigger || !panel) return;
    const tr = trigger.getBoundingClientRect();
    const pr = panel.getBoundingClientRect();
    const pad = 8;
    const gap = 6;

    let left =
      align === 'left'
        ? tr.left
        : align === 'center'
          ? tr.left + tr.width / 2 - pr.width / 2
          : tr.right - pr.width;
    left = Math.max(pad, Math.min(left, window.innerWidth - pr.width - pad));

    const below = tr.bottom + gap;
    const above = tr.top - pr.height - gap;
    const top =
      below + pr.height <= window.innerHeight - pad
        ? below
        : above >= pad
          ? above
          : Math.max(pad, window.innerHeight - pr.height - pad);

    setPos({ left, top });
  }, [open, align]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (
        rootRef.current &&
        !rootRef.current.contains(target) &&
        (!panelRef.current || !panelRef.current.contains(target))
      ) {
        setOpen(false);
      }
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        setOpen(false);
        triggerRef.current?.focus();
      }
    }
    function onOtherOpen(e: Event) {
      const detail = (e as CustomEvent<string>).detail;
      if (detail !== panelId) setOpen(false);
    }
    function onScrollOrResize() {
      setOpen(false);
    }
    document.addEventListener('mousedown', onPointerDown, true);
    document.addEventListener('keydown', onKeyDown, true);
    window.addEventListener('tape-deck:info-popover-open', onOtherOpen);
    window.addEventListener('resize', onScrollOrResize);
    window.addEventListener('scroll', onScrollOrResize, true);
    return () => {
      document.removeEventListener('mousedown', onPointerDown, true);
      document.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener('tape-deck:info-popover-open', onOtherOpen);
      window.removeEventListener('resize', onScrollOrResize);
      window.removeEventListener('scroll', onScrollOrResize, true);
    };
  }, [open, panelId]);

  function toggle(e: React.MouseEvent) {
    e.stopPropagation();
    const next = !open;
    setOpen(next);
    if (next) {
      window.dispatchEvent(new CustomEvent('tape-deck:info-popover-open', { detail: panelId }));
    }
  }

  return (
    <span ref={rootRef} className="relative inline-flex items-center align-middle">
      <button
        ref={triggerRef}
        type="button"
        data-info-popover-trigger="true"
        data-testid={testId}
        aria-label={label}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        title={label}
        onClick={toggle}
        className={cn(
          'inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer',
          open && 'bg-accent text-foreground',
          className,
        )}
      >
        <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-label={label}
          data-testid={testId ? `${testId}-content` : 'info-popover-content'}
          style={{ left: pos.left, top: pos.top }}
          onClick={e => e.stopPropagation()}
          className="fixed z-50 w-64 max-w-[min(18rem,calc(100vw-1rem))] rounded-lg border border-border bg-popover p-2.5 text-[11px] leading-relaxed text-popover-foreground shadow-lg"
        >
          {children}
        </div>
      )}
    </span>
  );
}
