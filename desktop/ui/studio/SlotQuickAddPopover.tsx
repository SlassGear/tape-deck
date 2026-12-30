import React, { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Check, Plus, Search } from 'lucide-react';
import { cn } from '../components/ui';
import { BLOCK_KIND_COLORS } from '../modularUtils';
import type { Locale, ModularComposition, MusicianCatalog } from '../types';
import { INSTRUMENT_ROLES, canPlace, type LaneId, type NewBlockTemplate } from './compositionOps';
import type { Translate } from './musicianModel';
import { matchesQuery } from './presetCatalog';

type QuickAddKind = 'recommended' | 'instrument' | 'color' | 'mixing' | 'ensemble';

interface CandidateItem {
  id: string;
  tpl: NewBlockTemplate;
  category: Exclude<QuickAddKind, 'recommended'>;
  suited: boolean;
}

export interface SlotQuickAddPopoverProps {
  catalog?: MusicianCatalog;
  composition: ModularComposition;
  lane: LaneId;
  locale: Locale;
  t: Translate;
  onAddBlock: (tpl: NewBlockTemplate, lane: LaneId) => void;
  /** Compact icon-only trigger for narrow stage cards; labeled pill for whole-song rack. */
  compact?: boolean;
  /** Custom visual trigger style (empty CTA card or inline dashed ghost chip). */
  triggerVariant?: 'default' | 'compact' | 'empty-card' | 'ghost-chip';
  triggerTitle?: string;
  triggerSubtitle?: string;
  className?: string;
  testId: string;
}

/**
 * In-slot '+' Quick-Add popover:
 * - Fixed viewport-clamped placement (flips upward near bottom edge).
 * - Auto-focuses search; Enter adds first available match; Escape closes and restores focus.
 * - Enables full-keyboard, zero-drag block assembly even when the left ModuleLibrary is collapsed.
 */
export function SlotQuickAddPopover({
  catalog,
  composition,
  lane,
  locale,
  t,
  onAddBlock,
  compact = false,
  triggerVariant,
  triggerTitle,
  triggerSubtitle,
  className,
  testId,
}: SlotQuickAddPopoverProps): React.ReactElement | null {
  const variant = triggerVariant ?? (compact ? 'compact' : 'default');
  const fullWidth = variant === 'empty-card' || Boolean(className && /\bw-full\b/.test(className));
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [tab, setTab] = useState<QuickAddKind>('recommended');
  const [pos, setPos] = useState<{ left: number; top: number }>({ left: -9999, top: -9999 });
  const rootRef = useRef<HTMLSpanElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);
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
      variant === 'empty-card'
        ? tr.left + tr.width / 2 - pr.width / 2
        : variant === 'ghost-chip'
          ? tr.left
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
  }, [open, query, tab, variant]);

  useEffect(() => {
    if (!open) return;
    const raf = window.requestAnimationFrame(() => searchRef.current?.focus());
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
    function onScroll(e: Event) {
      if (panelRef.current?.contains(e.target as Node)) return;
      setOpen(false);
    }
    function onResize() {
      setOpen(false);
    }
    document.addEventListener('mousedown', onPointerDown, true);
    document.addEventListener('keydown', onKeyDown, true);
    window.addEventListener('tape-deck:info-popover-open', onOtherOpen);
    window.addEventListener('scroll', onScroll, true);
    window.addEventListener('resize', onResize);
    return () => {
      window.cancelAnimationFrame(raf);
      document.removeEventListener('mousedown', onPointerDown, true);
      document.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener('tape-deck:info-popover-open', onOtherOpen);
      window.removeEventListener('scroll', onScroll, true);
      window.removeEventListener('resize', onResize);
    };
  }, [open, panelId]);

  const activeEnsembles = useMemo(
    () => new Set(composition.globalBlocks.filter(b => b.kind === 'ensemble' && b.enabled).map(b => b.value)),
    [composition.globalBlocks],
  );

  const candidates = useMemo<CandidateItem[]>(() => {
    if (!catalog) return [];
    const list: CandidateItem[] = [];
    const suits = (o: { ensembles?: string[] }) => Boolean(o.ensembles?.some(e => activeEnsembles.has(e)));

    if (lane === 'global') {
      for (const e of catalog.ensembles || []) {
        list.push({
          id: `ens-${e.id}`,
          tpl: { kind: 'ensemble', value: e.id, labelZh: e.name['zh-CN'], labelEn: e.name.en, accent: e.accent },
          category: 'ensemble',
          suited: true,
        });
      }
    }
    for (const role of INSTRUMENT_ROLES) {
      for (const [i, o] of (catalog.palettes.instruments[role] || []).entries()) {
        list.push({
          id: `inst-${role}-${i}`,
          tpl: { kind: 'instrument', role, value: o.en, labelZh: o['zh-CN'], labelEn: o.en },
          category: 'instrument',
          suited: suits(o),
        });
      }
    }
    for (const m of catalog.palettes.mode_flavors || []) {
      list.push({
        id: `mode-${m.id}`,
        tpl: { kind: 'mode', value: m.id, labelZh: m['zh-CN'], labelEn: m.en },
        category: 'color',
        suited: false,
      });
    }
    for (const [kind, items] of [
      ['emotion', catalog.palettes.emotions],
      ['arc', catalog.palettes.dynamic_arcs],
      ['atmosphere', catalog.palettes.atmospheres],
      ['motif', catalog.palettes.motifs],
    ] as const) {
      for (const [i, o] of (items || []).entries()) {
        list.push({
          id: `${kind}-${i}`,
          tpl: { kind, value: o.en, labelZh: o['zh-CN'], labelEn: o.en },
          category: 'color',
          suited: suits(o),
        });
      }
    }
    for (const [i, o] of (catalog.palettes.mixing_post || []).entries()) {
      list.push({
        id: `mix-${i}`,
        tpl: { kind: 'mixing', value: o.en, labelZh: o['zh-CN'], labelEn: o.en },
        category: 'mixing',
        suited: suits(o),
      });
    }
    return list;
  }, [catalog, lane, activeEnsembles]);

  const q = query.trim();
  const visible = useMemo(() => {
    let items = candidates;
    if (q) {
      items = items.filter(item => matchesQuery(q, item.tpl.labelZh, item.tpl.labelEn, item.tpl.value));
    } else if (tab === 'recommended') {
      const suited = items.filter(item => item.suited);
      items = suited.length > 0 ? suited : items.slice(0, 24);
    } else {
      items = items.filter(item => item.category === tab);
    }
    return items.slice(0, 40);
  }, [candidates, q, tab]);

  if (!catalog) return null;

  const tabs: Array<{ id: QuickAddKind; label: string }> = [
    { id: 'recommended', label: t('slot.quickAddRecommended') },
    { id: 'instrument', label: t('slot.quickAddInstruments') },
    { id: 'color', label: t('slot.quickAddColor') },
    { id: 'mixing', label: t('slot.quickAddMixing') },
    ...(lane === 'global' ? [{ id: 'ensemble' as const, label: t('slot.quickAddEnsembles') }] : []),
  ];

  function toggle(e: React.MouseEvent) {
    e.stopPropagation();
    const next = !open;
    setOpen(next);
    if (next) {
      setQuery('');
      setTab('recommended');
      window.dispatchEvent(new CustomEvent('tape-deck:info-popover-open', { detail: panelId }));
    }
  }

  function handleSearchKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter') {
      e.preventDefault();
      const firstAddable = visible.find(item => canPlace(composition, item.tpl, lane));
      if (firstAddable) {
        onAddBlock(firstAddable.tpl, lane);
      }
    }
  }

  const accessibleLabel = triggerTitle || t('slot.quickAdd');

  return (
    <span ref={rootRef} className={cn('relative', fullWidth ? 'block w-full' : 'inline-flex items-center')}>
      {variant === 'empty-card' ? (
        <button
          ref={triggerRef}
          type="button"
          data-testid={testId}
          aria-label={accessibleLabel}
          aria-expanded={open}
          aria-controls={open ? panelId : undefined}
          title={accessibleLabel}
          onClick={toggle}
          className={cn(
            'ghost-block-slot flex w-full flex-col items-center justify-center gap-1 rounded-xl px-4 py-5 text-center cursor-pointer',
            className,
            open && 'border-solid border-selected-border bg-selected/60 text-selected-foreground',
          )}
        >
          <span className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-border bg-card text-foreground shadow-xs">
            <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
          </span>
          <span className="text-xs font-medium text-foreground">{accessibleLabel}</span>
          {triggerSubtitle && (
            <span className="max-w-md text-[11px] leading-snug text-muted-foreground">{triggerSubtitle}</span>
          )}
        </button>
      ) : variant === 'ghost-chip' ? (
        <button
          ref={triggerRef}
          type="button"
          data-testid={testId}
          aria-label={accessibleLabel}
          aria-expanded={open}
          aria-controls={open ? panelId : undefined}
          title={accessibleLabel}
          onClick={toggle}
          className={cn(
            'ghost-block-slot inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium cursor-pointer',
            className,
            open && 'border-solid border-selected-border bg-selected text-selected-foreground opacity-100',
          )}
        >
          <Plus className="h-3 w-3 shrink-0" aria-hidden="true" />
          <span>{accessibleLabel}</span>
        </button>
      ) : (
        <button
          ref={triggerRef}
          type="button"
          data-testid={testId}
          aria-label={t('slot.quickAdd')}
          aria-expanded={open}
          aria-controls={open ? panelId : undefined}
          title={t('slot.quickAdd')}
          onClick={toggle}
          className={cn(
            'inline-flex items-center justify-center gap-1 rounded-md border border-border bg-background text-muted-foreground transition-colors hover:border-foreground/30 hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
            variant === 'compact' ? 'h-5 w-5 p-0' : 'h-6 px-2 text-[11px] font-medium',
            className,
            open && 'pointer-events-auto opacity-100 border-selected-border bg-selected text-selected-foreground',
          )}
        >
          <Plus className="h-3 w-3 shrink-0" aria-hidden="true" />
          {variant !== 'compact' && <span>{t('slot.quickAdd')}</span>}
        </button>
      )}

      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-label={t('slot.quickAdd')}
          data-testid={`${testId}-popover`}
          style={{ left: pos.left, top: pos.top }}
          onClick={e => e.stopPropagation()}
          className="fixed z-50 flex w-72 max-w-[calc(100vw-1rem)] flex-col overflow-hidden rounded-lg border border-border bg-popover text-popover-foreground shadow-xl"
        >
          <div className="space-y-1.5 border-b border-border p-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2 top-2 h-3.5 w-3.5 text-muted-foreground" />
              <input
                ref={searchRef}
                type="search"
                data-testid="slot-quick-add-search"
                aria-label={t('slot.quickAddSearch')}
                value={query}
                onChange={e => setQuery(e.target.value)}
                onKeyDown={handleSearchKeyDown}
                placeholder={t('slot.quickAddSearch')}
                className="h-7 w-full rounded-md border border-input bg-background pl-7 pr-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            <div className={cn('flex flex-wrap gap-1', q && 'opacity-50')}>
              {tabs.map(item => (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={!q && tab === item.id}
                  onClick={() => {
                    setQuery('');
                    setTab(item.id);
                  }}
                  className="rounded border border-border px-1.5 py-0.5 text-[10px] text-muted-foreground hover:text-foreground aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-medium aria-pressed:text-selected-foreground cursor-pointer"
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="max-h-56 overflow-y-auto p-1">
            {visible.length === 0 ? (
              <p className="py-5 text-center text-[11px] text-muted-foreground">{t('slot.quickAddEmpty')}</p>
            ) : (
              visible.map(item => {
                const label = locale === 'zh-CN' ? item.tpl.labelZh : item.tpl.labelEn;
                const added = !canPlace(composition, item.tpl, lane);
                return (
                  <button
                    key={item.id}
                    type="button"
                    data-testid={`quick-add-item-${item.id}`}
                    aria-pressed={added}
                    onClick={() => {
                      onAddBlock(item.tpl, lane);
                      if (added) setOpen(false);
                    }}
                    className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <span
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{ backgroundColor: item.tpl.accent || BLOCK_KIND_COLORS[item.tpl.kind] }}
                    />
                    <span className="min-w-0 flex-1 truncate text-popover-foreground">{label}</span>
                    {added ? (
                      <Check className="h-3 w-3 shrink-0 text-foreground" />
                    ) : (
                      <Plus className="h-3 w-3 shrink-0 text-muted-foreground" />
                    )}
                  </button>
                );
              })
            )}
          </div>

          <div className="border-t border-border/70 bg-muted/25 px-2.5 py-1 text-[10px] text-muted-foreground">
            {t('slot.quickAddHint')}
          </div>
        </div>
      )}
    </span>
  );
}
