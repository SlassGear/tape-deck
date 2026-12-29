import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Check } from 'lucide-react';
import { cn } from './cn';

export interface MenuItem {
  id: string;
  label: string;
  icon?: React.ReactNode;
  hint?: string;
  danger?: boolean;
  /** One of several choices: true for the one in use. */
  checked?: boolean;
  testId?: string;
  onSelect: () => void;
}

export interface MenuProps {
  items: MenuItem[];
  label: string;
  testId?: string;
  className?: string;
  children: React.ReactNode;
}

/** Button with a popup list. The list is `fixed`, so a scrolling panel cannot cut it off. */
export function Menu({ items, label, testId, className, children }: MenuProps): React.ReactElement {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);

  const anchorRef = useRef<DOMRect | null>(null); // Where the button was when the list opened.

  useLayoutEffect(() => {
    if (!open || !buttonRef.current || !listRef.current) return;
    const anchor = buttonRef.current.getBoundingClientRect();
    anchorRef.current = anchor;
    const list = listRef.current.getBoundingClientRect();
    const below = anchor.bottom + 4;
    setPos({
      left: Math.max(8, Math.min(anchor.right - list.width, window.innerWidth - list.width - 8)),
      top: below + list.height > window.innerHeight - 8 ? Math.max(8, anchor.top - list.height - 4) : below,
    });
    listRef.current.querySelector<HTMLButtonElement>('button')?.focus();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const close = (e: Event) => {
      const target = e.target instanceof Node ? e.target : null; // `resize` comes from window
      if (listRef.current?.contains(target) || buttonRef.current?.contains(target)) return;
      setOpen(false);
    };
    // The event of a scroll that ended before the click arrives after it, and other panels may scroll too.
    const onScroll = (e: Event) => {
      const now = buttonRef.current?.getBoundingClientRect();
      if (now && now.left === anchorRef.current?.left && now.top === anchorRef.current.top) return;
      close(e);
    };
    window.addEventListener('mousedown', close);
    window.addEventListener('scroll', onScroll, true);
    window.addEventListener('resize', close);
    return () => {
      window.removeEventListener('mousedown', close);
      window.removeEventListener('scroll', onScroll, true);
      window.removeEventListener('resize', close);
    };
  }, [open]);

  function onListKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Escape') {
      e.stopPropagation();
      setOpen(false);
      buttonRef.current?.focus();
      return;
    }
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    e.preventDefault();
    const buttons = [...(listRef.current?.querySelectorAll<HTMLButtonElement>('button') || [])];
    const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
    buttons[(at + (e.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length]?.focus();
  }

  return (
    <>
      <button
        ref={buttonRef}
        type="button"
        data-testid={testId}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={label}
        title={label}
        onClick={() => {
          setPos(null);
          setOpen(v => !v);
        }}
        className={cn(
          'inline-flex h-7 w-7 items-center justify-center rounded-md text-muted-foreground transition-colors cursor-pointer',
          'hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
          className,
        )}
      >
        {children}
      </button>
      {open && (
        <div
          ref={listRef}
          role="menu"
          aria-label={label}
          onKeyDown={onListKeyDown}
          style={{ left: pos?.left ?? 0, top: pos?.top ?? 0, visibility: pos ? 'visible' : 'hidden' }}
          className="fixed z-50 min-w-48 max-w-72 rounded-lg border border-border bg-popover p-1 text-popover-foreground shadow-lg"
        >
          {items.map(item => (
            <button
              key={item.id}
              type="button"
              role={item.checked === undefined ? 'menuitem' : 'menuitemradio'}
              aria-checked={item.checked}
              data-testid={item.testId}
              onClick={() => {
                setOpen(false);
                item.onSelect();
              }}
              className={cn(
                'flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left text-xs cursor-pointer',
                'hover:bg-accent focus-visible:bg-accent focus-visible:outline-none',
                item.danger && 'text-destructive',
              )}
            >
              <span className="mt-0.5 inline-flex h-3.5 w-3.5 shrink-0 items-center">{item.icon}</span>
              <span className="min-w-0">
                <span className="block font-medium">{item.label}</span>
                {item.hint && <span className="block text-[11px] text-muted-foreground">{item.hint}</span>}
              </span>
              {item.checked && <Check className="ml-auto mt-0.5 h-3.5 w-3.5 shrink-0" />}
            </button>
          ))}
        </div>
      )}
    </>
  );
}
