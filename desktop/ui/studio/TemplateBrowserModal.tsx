import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowRight, Pause, Play, Plus, Search, Sparkles, Trash2, X } from 'lucide-react';
import { Button, cn } from '../components/ui';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import type {
  CustomModularPreset,
  LibraryEntry,
  Locale,
  MusicianCatalog,
  MusicianPreset,
  PlayableItem,
  StarterCombo,
} from '../types';
import type { Translate } from './musicianModel';
import { curatedOf, matchesQuery, presetCategories, presetMatches, presetMeta, presetPlayback } from './presetCatalog';
import { CURATED_VIBES } from './quickContent';

export type TemplateBrowserMode = 'musician' | 'quick';
type BrowserSource = 'curated' | 'all' | 'mine' | 'combos' | 'examples';

export interface TemplateBrowserModalProps {
  open: boolean;
  mode: TemplateBrowserMode;
  catalog?: MusicianCatalog;
  examples?: LibraryEntry[];
  locale: Locale;
  t: Translate;
  selectedId?: string | null;
  playingId: string | null;
  onClose: () => void;
  /** Optional fallback focus restorer when the original trigger button unmounts while the modal was open. */
  onRestoreFocus?: () => void;
  onSelectPreset: (preset: MusicianPreset) => void;
  /** Quick mode toggle-clear when clicking already-selected preset. */
  onClearStyle?: () => void;
  /** Musician mode: mix preset instruments/color into current composition. */
  onMixPreset?: (preset: MusicianPreset) => void;
  onSelectCustom: (preset: CustomModularPreset) => void;
  onDeleteCustom?: (id: string) => void;
  onSelectCombo?: (combo: StarterCombo) => void;
  onSelectExample?: (entry: LibraryEntry) => void;
  onPlay: (item: PlayableItem, queue: PlayableItem[]) => void;
  onPlayExample?: (entry: LibraryEntry) => void;
  onOpenLibrary?: () => void;
}

/**
 * Unified spacious template / patch browser modal shared by Musician Mode and Quick Create.
 * - Opens on demand, auto-focuses search, supports Escape & backdrop close with focus restoration.
 * - Musician mode provides explicit Replace ("Use as base") and "+ Mix" actions per card.
 * - Quick mode applies on click and auto-closes immediately.
 */
export function TemplateBrowserModal(props: TemplateBrowserModalProps): React.ReactElement | null {
  if (!props.open) return null;
  return <TemplateBrowserDialog {...props} />;
}

function TemplateBrowserDialog({
  mode,
  catalog,
  examples = [],
  locale,
  t,
  selectedId,
  playingId,
  onClose,
  onRestoreFocus,
  onSelectPreset,
  onClearStyle,
  onMixPreset,
  onSelectCustom,
  onDeleteCustom,
  onSelectCombo,
  onSelectExample,
  onPlay,
  onPlayExample,
  onOpenLibrary,
}: TemplateBrowserModalProps): React.ReactElement {
  const [source, setSource] = useState<BrowserSource>(mode === 'musician' ? 'all' : 'curated');
  const [category, setCategory] = useState('all');
  const [query, setQuery] = useState('');
  const [deleting, setDeleting] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const onRestoreFocusRef = useRef(onRestoreFocus);
  onRestoreFocusRef.current = onRestoreFocus;
  const deletingRef = useRef<string | null>(null);
  deletingRef.current = deleting;

  useEffect(() => {
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    const raf = window.requestAnimationFrame(() => searchRef.current?.focus());
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        if (deletingRef.current) {
          const id = deletingRef.current;
          setDeleting(null);
          window.requestAnimationFrame(() =>
            document.querySelector<HTMLElement>(`[data-testid="btn-delete-preset-${id}"]`)?.focus(),
          );
          return;
        }
        onCloseRef.current();
        return;
      }
      if (e.key === 'Tab' && dialogRef.current) {
        const focusables = [
          ...dialogRef.current.querySelectorAll<HTMLElement>(
            'button:not(:disabled), input:not(:disabled), select:not(:disabled), [tabindex]:not([tabindex="-1"])',
          ),
        ].filter(el => el.offsetParent !== null);
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }
    window.addEventListener('keydown', onKeyDown, true);
    return () => {
      window.cancelAnimationFrame(raf);
      window.removeEventListener('keydown', onKeyDown, true);
      const prev = previousFocusRef.current;
      if (prev?.isConnected) {
        prev.focus();
      } else {
        window.requestAnimationFrame(() => onRestoreFocusRef.current?.());
      }
    };
  }, []);

  const allPresets = catalog?.presets || [];
  const customs = catalog?.custom_presets || [];
  const combos = catalog?.starter_combos || [];
  const curated = useMemo(
    () => CURATED_VIBES.flatMap(v => allPresets.find(p => p.id === v.presetId) || []),
    [allPresets],
  );
  const categories = useMemo(() => {
    if (!catalog) return [];
    const counts = new Map<string, number>();
    for (const p of allPresets) counts.set(p.category, (counts.get(p.category) || 0) + 1);
    return presetCategories(catalog, locale)
      .map(c => ({ ...c, count: counts.get(c.id) || 0 }))
      .filter(c => c.count > 0);
  }, [catalog, allPresets, locale]);

  const q = query.trim().toLowerCase();
  const searching = Boolean(q);
  const activeSource: BrowserSource =
    source === 'mine' && customs.length === 0 ? (mode === 'musician' ? 'all' : 'curated') : source;

  const filteredPresets = searching
    ? allPresets.filter(p => presetMatches(p, query))
    : activeSource === 'curated'
      ? curated
      : activeSource === 'all'
        ? category === 'all'
          ? allPresets
          : allPresets.filter(p => p.category === category)
        : [];

  const filteredCustoms = searching
    ? customs.filter(p => matchesQuery(query, p.name, p.summary))
    : activeSource === 'mine' || (activeSource === 'all' && category === 'all')
      ? customs
      : [];

  const filteredCombos =
    mode === 'musician' && (searching || activeSource === 'combos')
      ? combos.filter(c => matchesQuery(query, c.name['zh-CN'], c.name.en, c.summary['zh-CN'], c.summary.en))
      : [];

  const filteredExamples =
    mode === 'quick' && (searching || activeSource === 'examples')
      ? examples.filter(e => matchesQuery(query, e.title['zh-CN'], e.title.en, e.genre['zh-CN'], e.genre.en))
      : [];

  const isEmpty =
    filteredPresets.length === 0 &&
    filteredCustoms.length === 0 &&
    filteredCombos.length === 0 &&
    filteredExamples.length === 0;

  const allTotalCount = allPresets.length + customs.length;
  const sourceItems: Array<{ id: BrowserSource; label: string; count?: number; testId: string }> = [
    { id: 'curated', label: t('templates.sourceCurated'), count: curated.length, testId: 'template-source-curated' },
    { id: 'all', label: t('modules.all'), count: allTotalCount, testId: 'template-source-all' },
    ...(customs.length > 0
      ? [{ id: 'mine' as const, label: t('modules.mine'), count: customs.length, testId: 'template-source-mine' }]
      : []),
    ...(mode === 'musician' && combos.length > 0
      ? [{ id: 'combos' as const, label: t('templates.sourceCombos'), count: combos.length, testId: 'template-source-combos' }]
      : []),
    ...(mode === 'quick' && examples.length > 0
      ? [{ id: 'examples' as const, label: t('quick.source.example'), count: examples.length, testId: 'template-source-examples' }]
      : []),
  ];

  const showCategorySidebar = !searching && (activeSource === 'all' || activeSource === 'curated');

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      data-testid="template-browser-backdrop"
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={t('templates.modalTitle')}
        data-testid="template-browser-modal"
        onClick={e => e.stopPropagation()}
        className="flex h-[min(82vh,680px)] w-full max-w-4xl flex-col overflow-hidden rounded-xl border border-border bg-card text-foreground shadow-2xl"
      >
        {/* Header + Search */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-3.5">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-foreground">{t('templates.modalTitle')}</h2>
            <p className="text-[11px] text-muted-foreground">
              {mode === 'musician' ? t('templates.modalSubtitle') : t('templates.modalSubtitleQuick')}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-muted-foreground" />
              <input
                ref={searchRef}
                type="search"
                data-testid="template-modal-search"
                aria-label={t('templates.searchPlaceholder')}
                value={query}
                onChange={e => setQuery(e.target.value)}
                placeholder={t('templates.searchPlaceholder')}
                className="h-8 w-64 max-w-[55vw] rounded-md border border-input bg-background pl-8 pr-2.5 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            <button
              type="button"
              data-testid="btn-close-template-modal"
              aria-label={t('notice.close')}
              onClick={onClose}
              className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Source tabs row */}
        <div className="flex shrink-0 items-center gap-1.5 border-b border-border bg-muted/25 px-5 py-2">
          {sourceItems.map(item => {
            const active = !searching && activeSource === item.id;
            return (
              <button
                key={item.id}
                type="button"
                data-testid={item.testId}
                aria-pressed={active}
                onClick={() => {
                  setQuery('');
                  setSource(item.id);
                  if (item.id !== 'all') setCategory('all');
                }}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  active
                    ? 'border-selected-border bg-selected font-medium text-selected-foreground'
                    : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
                )}
              >
                <span>{item.label}</span>
                {item.count !== undefined && (
                  <span className="font-mono text-[10px]">{item.count}</span>
                )}
              </button>
            );
          })}
          {mode === 'quick' && onOpenLibrary && (
            <Button
              variant="ghost"
              size="xs"
              className="ml-auto"
              onClick={() => {
                onClose();
                onOpenLibrary();
              }}
            >
              <span>{t('simple.browseAllLibrary')}</span>
              <ArrowRight className="h-3 w-3" />
            </Button>
          )}
        </div>

        {/* Body: Left category rail + Right 2-col grid */}
        <div className="flex min-h-0 flex-1">
          {showCategorySidebar && categories.length > 0 && (
            <nav
              aria-label={t('templates.categoriesLabel')}
              className="hidden w-48 shrink-0 flex-col gap-0.5 overflow-y-auto border-r border-border bg-muted/15 p-2 sm:flex"
            >
              <button
                type="button"
                data-testid="template-cat-all"
                aria-pressed={activeSource === 'all' && category === 'all'}
                onClick={() => {
                  setSource('all');
                  setCategory('all');
                }}
                className={cn(
                  'flex items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  activeSource === 'all' && category === 'all'
                    ? 'bg-selected font-medium text-selected-foreground'
                    : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                )}
              >
                <span className="truncate">{t('musician.categoryAll')}</span>
                <span className="font-mono text-[10px]">{allTotalCount}</span>
              </button>
              {categories.map(c => {
                const active = activeSource === 'all' && category === c.id;
                return (
                  <button
                    key={c.id}
                    type="button"
                    data-testid={`template-cat-${c.id}`}
                    aria-pressed={active}
                    onClick={() => {
                      setSource('all');
                      setCategory(c.id);
                    }}
                    className={cn(
                      'flex items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      active
                        ? 'bg-selected font-medium text-selected-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                    )}
                  >
                    <span className="truncate">{c.label}</span>
                    <span className="font-mono text-[10px]">{c.count}</span>
                  </button>
                );
              })}
            </nav>
          )}

          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4" data-testid="template-modal-grid">
            {isEmpty && (
              <p className="py-12 text-center text-xs text-muted-foreground">
                {t(!searching && activeSource === 'mine' ? 'quick.mineEmpty' : 'modules.none')}
              </p>
            )}

            {/* Custom presets */}
            {filteredCustoms.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-[11px] font-semibold text-muted-foreground">{t('modules.mine')}</h3>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {filteredCustoms.map(p => (
                    <div
                      key={p.id}
                      data-testid={`custom-preset-${p.id}`}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 py-2"
                    >
                      {deleting === p.id ? (
                        <div role="alertdialog" className="flex flex-1 items-center justify-between gap-2 text-xs text-destructive">
                          <span className="truncate">{t('modules.deleteAsk', { name: p.name })}</span>
                          <span className="flex shrink-0 gap-1">
                            <Button
                              variant="destructive"
                              size="xs"
                              data-testid="btn-confirm-delete-preset"
                              onClick={() => {
                                setDeleting(null);
                                onDeleteCustom?.(p.id);
                              }}
                            >
                              {t('studio.delete')}
                            </Button>
                            <Button variant="outline" size="xs" autoFocus onClick={() => setDeleting(null)}>
                              {t('takes.keep')}
                            </Button>
                          </span>
                        </div>
                      ) : (
                        <>
                          <button
                            type="button"
                            data-testid={`simple-custom-${p.id}`}
                            onClick={() => {
                              onSelectCustom(p);
                              onClose();
                            }}
                            className="flex min-w-0 flex-1 items-center gap-2.5 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded"
                          >
                            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
                              <DawIcon name={p.icon || 'sparkles'} className="h-3.5 w-3.5" />
                            </span>
                            <span className="min-w-0">
                              <span className="block truncate text-xs font-medium text-foreground">{p.name}</span>
                              {p.summary && (
                                <span className="block truncate text-[11px] text-muted-foreground">{p.summary}</span>
                              )}
                            </span>
                          </button>
                          {onDeleteCustom && (
                            <button
                              type="button"
                              data-testid={`btn-delete-preset-${p.id}`}
                              aria-label={`${t('studio.delete')} ${p.name}`}
                              onClick={() => setDeleting(p.id)}
                              className="rounded p-1.5 text-muted-foreground hover:text-destructive cursor-pointer"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Built-in presets */}
            {filteredPresets.length > 0 && (
              <section className="space-y-2">
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {filteredPresets.map(p => {
                    const meta = curatedOf(p.id);
                    const friendly = mode === 'quick' && !searching && activeSource === 'curated' && meta;
                    const name = friendly
                      ? locale === 'zh-CN'
                        ? meta.labelZh
                        : meta.labelEn
                      : pickLocalized(p.name, locale);
                    const isPlaying = playingId === `musician:${p.id}`;
                    const chosen = selectedId === p.id;
                    return (
                      <div
                        key={p.id}
                        data-testid={`musician-preset-${p.id}`}
                        className={cn(
                          'group flex flex-col justify-between gap-2 rounded-lg border p-3 transition-colors',
                          chosen
                            ? 'border-selected-border bg-selected/60 text-foreground'
                            : 'border-border bg-background hover:border-foreground/30',
                        )}
                      >
                        <div className="flex items-start gap-2.5">
                          <span
                            className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-white"
                            style={{ backgroundColor: p.accent }}
                          >
                            <DawIcon name={meta?.icon || p.icon} className="h-3.5 w-3.5" />
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between gap-1.5">
                              <h4 className="truncate text-xs font-semibold text-foreground">{name}</h4>
                              {p.sample_audio_path && catalog && (
                                <button
                                  type="button"
                                  data-testid={`btn-play-style-${p.id}`}
                                  aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${name}`}
                                  onClick={() => onPlay(...presetPlayback(p, catalog, locale, t))}
                                  className={cn(
                                    'shrink-0 rounded-md border border-border px-1.5 py-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                                    isPlaying && 'border-action/40 bg-card text-action-text',
                                  )}
                                >
                                  {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                                </button>
                              )}
                            </div>
                            <p
                              className={cn(
                                'mt-0.5 truncate font-mono text-[11px]',
                                chosen ? 'text-selected-foreground/90' : 'text-muted-foreground',
                              )}
                            >
                              {presetMeta(p, locale, t)}
                            </p>
                            <p
                              className={cn(
                                'mt-1 line-clamp-1 text-[11px]',
                                chosen ? 'text-selected-foreground/90' : 'text-muted-foreground',
                              )}
                            >
                              {pickLocalized(p.summary, locale)}
                            </p>
                          </div>
                        </div>

                        <div className="flex items-center justify-end gap-1.5 border-t border-border/60 pt-2">
                          {mode === 'musician' ? (
                            <>
                              {onMixPreset && (
                                <Button
                                  variant="outline"
                                  size="xs"
                                  data-testid={`btn-mashup-preset-${p.id}`}
                                  title={t('modules.mix')}
                                  onClick={() => {
                                    onMixPreset(p);
                                    onClose();
                                  }}
                                >
                                  <Plus className="h-3 w-3" />
                                  <span>{t('templates.mixBtn')}</span>
                                </Button>
                              )}
                              <Button
                                variant={chosen ? 'default' : 'secondary'}
                                size="xs"
                                data-testid={`btn-load-preset-${p.id}`}
                                aria-pressed={chosen}
                                onClick={() => {
                                  onSelectPreset(p);
                                  onClose();
                                }}
                              >
                                <span>{t('templates.replaceBtn')}</span>
                              </Button>
                            </>
                          ) : (
                            <Button
                              variant={chosen ? 'default' : 'secondary'}
                              size="xs"
                              data-testid={`simple-vibe-${p.id}`}
                              aria-pressed={chosen}
                              onClick={() => {
                                if (chosen && onClearStyle) onClearStyle();
                                else onSelectPreset(p);
                                onClose();
                              }}
                            >
                              <span>{chosen ? t('simple.clearStyle') : t('templates.replaceBtn')}</span>
                            </Button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Starter Combos (Musician) */}
            {filteredCombos.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-[11px] font-semibold text-muted-foreground">{t('modules.combos')}</h3>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {filteredCombos.map(c => (
                    <button
                      key={c.id}
                      type="button"
                      data-testid={`btn-combo-${c.id}`}
                      onClick={() => {
                        onSelectCombo?.(c);
                        onClose();
                      }}
                      className="flex items-start gap-2.5 rounded-lg border border-border bg-background p-3 text-left transition-colors hover:border-foreground/30 hover:bg-accent/50 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
                        <DawIcon name={c.icon || 'sparkles'} className="h-3.5 w-3.5" />
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate text-xs font-semibold text-foreground">
                          {pickLocalized(c.name, locale)}
                        </span>
                        <span className="mt-0.5 block line-clamp-2 text-[11px] text-muted-foreground">
                          {pickLocalized(c.summary, locale)}
                        </span>
                      </span>
                    </button>
                  ))}
                </div>
              </section>
            )}

            {/* Showcase Examples (Quick) */}
            {filteredExamples.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-[11px] font-semibold text-muted-foreground">{t('quick.source.example')}</h3>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {filteredExamples.map(entry => {
                    const isPlaying = playingId === `lib:${entry.id}`;
                    const title = pickLocalized(entry.title, locale);
                    return (
                      <div
                        key={entry.id}
                        data-testid={`inspiration-card-${entry.id}`}
                        className="flex min-w-0 items-center gap-2.5 rounded-lg border border-border bg-background px-3 py-2"
                      >
                        {onPlayExample && (
                          <Button
                            variant={isPlaying ? 'action' : 'secondary'}
                            size="icon"
                            className="shrink-0"
                            aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${title}`}
                            onClick={() => onPlayExample(entry)}
                          >
                            {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                          </Button>
                        )}
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-xs font-medium text-foreground">{title}</span>
                          <span className="block truncate text-[11px] text-muted-foreground">
                            {pickLocalized(entry.genre, locale)}
                          </span>
                        </span>
                        <Button
                          variant="outline"
                          size="xs"
                          onClick={() => {
                            onSelectExample?.(entry);
                            onClose();
                          }}
                        >
                          <Sparkles className="h-3 w-3" />
                          <span>{t('quick.useExample')}</span>
                        </Button>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
