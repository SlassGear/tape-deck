import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { Check, ChevronDown } from 'lucide-react';
import { InfoPopover, cn } from '../components/ui';
import type { ModularComposition } from '../types';
import { creationModeOf } from './compositionOps';
import type { Translate } from './musicianModel';
import type { SetComposition } from './useCompositionHistory';

type TakeMenuKey = 'count' | 'strategy';

const PILL_BTN =
  'inline-flex h-7 items-center gap-1 rounded-md border border-border/80 bg-background/85 px-2 text-xs font-medium text-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';

function TakeDropdown({
  open,
  onOpenChange,
  ariaLabel,
  panelTestId,
  panelClassName,
  trigger,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  ariaLabel: string;
  panelTestId: string;
  panelClassName?: string;
  trigger: (panelId: string) => React.ReactNode;
  children: React.ReactNode;
}): React.ReactElement {
  const [pos, setPos] = useState<{ left: number; top: number }>({ left: -9999, top: -9999 });
  const rootRef = useRef<HTMLSpanElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const panelId = useId();
  const onOpenChangeRef = useRef(onOpenChange);
  onOpenChangeRef.current = onOpenChange;

  useLayoutEffect(() => {
    if (!open) return;
    const anchor = rootRef.current;
    const panel = panelRef.current;
    if (!anchor || !panel) return;
    const ar = anchor.getBoundingClientRect();
    const pr = panel.getBoundingClientRect();
    const pad = 8;
    const gap = 6;

    const left = Math.max(pad, Math.min(ar.left, window.innerWidth - pr.width - pad));
    const below = ar.bottom + gap;
    const above = ar.top - pr.height - gap;
    const top =
      below + pr.height <= window.innerHeight - pad
        ? below
        : above >= pad
          ? above
          : Math.max(pad, window.innerHeight - pr.height - pad);

    setPos({ left, top });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    window.dispatchEvent(new CustomEvent('tape-deck:info-popover-open', { detail: panelId }));

    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (
        rootRef.current &&
        !rootRef.current.contains(target) &&
        (!panelRef.current || !panelRef.current.contains(target))
      ) {
        onOpenChangeRef.current(false);
      }
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        onOpenChangeRef.current(false);
        rootRef.current?.querySelector<HTMLElement>('button')?.focus();
      }
    }
    function onOtherOpen(e: Event) {
      const detail = (e as CustomEvent<string>).detail;
      if (detail !== panelId) onOpenChangeRef.current(false);
    }
    function onScroll(e: Event) {
      const target = e.target as Node | null;
      if (target && panelRef.current?.contains(target)) return;
      onOpenChangeRef.current(false);
    }
    function onResize() {
      onOpenChangeRef.current(false);
    }

    document.addEventListener('mousedown', onPointerDown, true);
    document.addEventListener('keydown', onKeyDown, true);
    window.addEventListener('tape-deck:info-popover-open', onOtherOpen);
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onScroll, true);
    return () => {
      document.removeEventListener('mousedown', onPointerDown, true);
      document.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener('tape-deck:info-popover-open', onOtherOpen);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll, true);
    };
  }, [open, panelId]);

  return (
    <span ref={rootRef} className="relative inline-flex items-center">
      {trigger(panelId)}
      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-label={ariaLabel}
          data-testid={panelTestId}
          style={{ left: pos.left, top: pos.top }}
          onClick={e => e.stopPropagation()}
          className={cn(
            'fixed z-50 rounded-xl border border-border bg-popover p-1.5 text-xs text-popover-foreground shadow-xl',
            panelClassName,
          )}
        >
          {children}
        </div>
      )}
    </span>
  );
}

/** How many songs one click makes, and how they differ: always next to the generate button with plain-language help. */
export function TakeControls({
  composition,
  setComposition,
  t,
}: {
  composition: ModularComposition;
  setComposition: SetComposition;
  t: Translate;
}): React.ReactElement {
  const { takeCount, takeStrategy } = composition;
  const [openMenu, setOpenMenu] = useState<TakeMenuKey | null>(null);
  const showStrategy = takeCount > 1 && creationModeOf(composition) !== 'sfx';

  useEffect(() => {
    if (!showStrategy && openMenu === 'strategy') {
      setOpenMenu(null);
    }
  }, [showStrategy, openMenu]);

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <TakeDropdown
        open={openMenu === 'count'}
        onOpenChange={next => setOpenMenu(next ? 'count' : null)}
        ariaLabel={t('setting.takeCount')}
        panelTestId="composer-takes-popover"
        panelClassName="w-44 max-w-[calc(100vw-1rem)] space-y-0.5"
        trigger={panelId => (
          <button
            type="button"
            data-testid="composer-takes-btn"
            aria-haspopup="dialog"
            aria-expanded={openMenu === 'count'}
            aria-controls={openMenu === 'count' ? panelId : undefined}
            aria-label={t('setting.takeCount')}
            title={t('setting.takeCount')}
            onClick={() => setOpenMenu(prev => (prev === 'count' ? null : 'count'))}
            className={cn(
              PILL_BTN,
              openMenu === 'count' && 'border-selected-border bg-selected text-selected-foreground',
            )}
          >
            <span className="font-mono">×{takeCount}</span>
            <ChevronDown className="h-3 w-3 opacity-60" />
          </button>
        )}
      >
        {([1, 2, 4] as const).map(n => {
          const active = takeCount === n;
          return (
            <button
              key={n}
              type="button"
              data-testid={`studio-takes-${n}`}
              aria-pressed={active}
              onClick={() => {
                setComposition(prev => ({ ...prev, takeCount: n }));
                setOpenMenu(null);
              }}
              className={cn(
                'flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-xs transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                active
                  ? 'bg-selected font-semibold text-selected-foreground'
                  : 'text-popover-foreground hover:bg-accent hover:text-accent-foreground',
              )}
            >
              <span className="flex min-w-0 items-center gap-2">
                <span className="font-mono font-semibold">×{n}</span>
                <span className="truncate">{t('takes.countOption', { count: n })}</span>
              </span>
              {active && <Check className="h-3.5 w-3.5 shrink-0" />}
            </button>
          );
        })}
      </TakeDropdown>

      {showStrategy && (
        <TakeDropdown
          open={openMenu === 'strategy'}
          onOpenChange={next => setOpenMenu(next ? 'strategy' : null)}
          ariaLabel={t('setting.takeStrategy')}
          panelTestId="composer-strategy-popover"
          panelClassName="w-64 max-w-[calc(100vw-1rem)] space-y-1"
          trigger={panelId => (
            <button
              type="button"
              data-testid="composer-strategy-btn"
              aria-haspopup="dialog"
              aria-expanded={openMenu === 'strategy'}
              aria-controls={openMenu === 'strategy' ? panelId : undefined}
              aria-label={t('setting.takeStrategy')}
              title={t(takeStrategy === 'twin-seeds' ? 'takes.strategyHint.twin' : 'takes.strategyHint.safe')}
              onClick={() => setOpenMenu(prev => (prev === 'strategy' ? null : 'strategy'))}
              className={cn(
                PILL_BTN,
                openMenu === 'strategy' && 'border-selected-border bg-selected text-selected-foreground',
              )}
            >
              <span>
                {t(takeStrategy === 'twin-seeds' ? 'setting.takeStrategy.twin' : 'setting.takeStrategy.safe')}
              </span>
              <ChevronDown className="h-3 w-3 opacity-60" />
            </button>
          )}
        >
          {(['safe-vs-creative', 'twin-seeds'] as const).map(value => {
            const active = takeStrategy === value;
            const labelKey = value === 'twin-seeds' ? 'setting.takeStrategy.twin' : 'setting.takeStrategy.safe';
            const hintKey = value === 'twin-seeds' ? 'takes.strategyHint.twin' : 'takes.strategyHint.safe';
            return (
              <button
                key={value}
                type="button"
                data-testid={`takes-strategy-${value}`}
                aria-pressed={active}
                onClick={() => {
                  setComposition(prev => ({ ...prev, takeStrategy: value }));
                  setOpenMenu(null);
                }}
                className={cn(
                  'flex w-full items-start justify-between gap-2 rounded-lg px-2 py-1.5 text-left transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  active
                    ? 'bg-selected text-selected-foreground'
                    : 'text-popover-foreground hover:bg-accent hover:text-accent-foreground',
                )}
              >
                <span className="min-w-0 flex-1">
                  <span className={cn('block text-xs', active ? 'font-semibold' : 'font-medium')}>
                    {t(labelKey)}
                  </span>
                  <span
                    className={cn(
                      'mt-0.5 block text-[11px] leading-snug',
                      active ? 'text-selected-foreground/80' : 'text-muted-foreground',
                    )}
                  >
                    {t(hintKey)}
                  </span>
                </span>
                {active && <Check className="mt-0.5 h-3.5 w-3.5 shrink-0" />}
              </button>
            );
          })}
        </TakeDropdown>
      )}

      <InfoPopover
        label={t('help.takeControlsTitle')}
        align="center"
        testId="info-take-controls"
      >
        <p className="font-medium text-popover-foreground">{t('help.takeControlsTitle')}</p>
        <p className="mt-1 text-popover-foreground">{t('help.takeControlsBody')}</p>
      </InfoPopover>
    </div>
  );
}
