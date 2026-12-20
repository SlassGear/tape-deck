import React, { useMemo, useState } from 'react';
import {
  GripVertical,
  Layers,
  Pause,
  Play,
  Search,
  Sparkles,
  Star,
  Trash2,
  Wand2,
} from 'lucide-react';
import { Badge, cn } from './components/ui';
import { DND_MIME_BLOCK, DND_MIME_PRESET, writeDndPayload } from './dndUtils';
import { pickLocalized } from './i18n';
import { DawIcon } from './icons';
import { BLOCK_KIND_COLORS } from './modularUtils';
import type {
  CustomModularPreset,
  Locale,
  ModularComposition,
  MusicBlock,
  MusicianCatalog,
  MusicianPaletteOption,
  MusicianPreset,
  MusicianVariationMacro,
  PlayableItem,
  StarterCombo,
  StructureBlueprint,
} from './types';

type DockTab = 'presets' | 'instruments' | 'theory' | 'moodfx' | 'engine';

export type NewBlockTemplate = Omit<MusicBlock, 'uid' | 'enabled'>;

interface ModuleDockProps {
  catalog: MusicianCatalog;
  composition: ModularComposition;
  activeStageTag: string;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  onPlayItem: (item: PlayableItem, queue?: PlayableItem[]) => void;
  onLoadPreset: (preset: MusicianPreset) => void;
  onMashupPreset: (preset: MusicianPreset) => void;
  onLoadCustomPreset: (preset: CustomModularPreset) => void;
  onDeleteCustomPreset: (id: string) => void;
  onInsertBlock: (tpl: NewBlockTemplate, target: 'global' | 'stage') => void;
  onApplyMacro: (macro: MusicianVariationMacro) => void;
  onApplyBlueprint: (blueprint: StructureBlueprint) => void;
  onApplyCombo: (combo: StarterCombo) => void;
  onUpdateComposition: (updater: (prev: ModularComposition) => ModularComposition) => void;
}

export function ModuleDock({
  catalog,
  composition,
  activeStageTag,
  locale,
  t,
  currentPlayable,
  playing,
  onPlayItem,
  onLoadPreset,
  onMashupPreset,
  onLoadCustomPreset,
  onDeleteCustomPreset,
  onInsertBlock,
  onApplyMacro,
  onApplyBlueprint,
  onApplyCombo,
  onUpdateComposition,
}: ModuleDockProps) {
  const [dockTab, setDockTab] = useState<DockTab>('presets');
  const [search, setSearch] = useState('');
  const [activeCategory, setActiveCategory] = useState('all');
  const [activeFamily, setActiveFamily] = useState('all');

  const activeEnsembles = useMemo(
    () =>
      new Set(
        composition.globalBlocks
          .filter(b => b.kind === 'ensemble' && b.enabled)
          .map(b => b.value)
      ),
    [composition.globalBlocks]
  );

  const sampleQueue = useMemo<PlayableItem[]>(() => {
    return catalog.presets
      .filter(p => Boolean(p.sample_audio_path))
      .map(p => ({
        id: `musician:${p.id}`,
        title: pickLocalized(p.name, locale),
        subtitle:
          p.creation_mode === 'sfx'
            ? `SFX · ${p.duration}s`
            : `${p.bpm} BPM · ${p.keyscale} · ${p.duration}s`,
        audioPath: p.sample_audio_path!,
        accent: p.accent,
      }));
  }, [catalog.presets, locale]);

  const q = search.trim().toLowerCase();

  const filteredPresets = useMemo(() => {
    return catalog.presets.filter(p => {
      if (activeCategory !== 'all' && p.category !== activeCategory) return false;
      if (!q) return true;
      const hay = `${p.id} ${p.name['zh-CN']} ${p.name.en} ${p.summary['zh-CN']} ${p.summary.en} ${p.keyscale} ${p.bpm}`.toLowerCase();
      return hay.includes(q);
    });
  }, [catalog.presets, activeCategory, q]);

  const customPresets = catalog.custom_presets || [];
  const filteredCustomPresets = useMemo(() => {
    if (!q) return customPresets;
    return customPresets.filter(p => `${p.name} ${p.summary}`.toLowerCase().includes(q));
  }, [customPresets, q]);

  function isNative(opt: MusicianPaletteOption): boolean {
    if (activeEnsembles.size === 0 || !opt.ensembles) return false;
    return opt.ensembles.some(e => activeEnsembles.has(e));
  }

  function startBlockDrag(e: React.DragEvent, tpl: NewBlockTemplate) {
    writeDndPayload(e, DND_MIME_BLOCK, { source: 'dock', block: tpl }, 'copy');
  }

  function renderPaletteChip(
    tpl: NewBlockTemplate,
    native = false,
    testId?: string
  ) {
    const color = tpl.accent || BLOCK_KIND_COLORS[tpl.kind];
    return (
      <div
        key={`${tpl.kind}:${tpl.role || ''}:${tpl.value}`}
        data-testid={testId}
        draggable
        onDragStart={e => startBlockDrag(e, tpl)}
        title={locale === 'zh-CN' ? '拖拽到轨道或点击添加' : 'Drag to rack or click to add'}
        className={cn(
          'group flex items-center justify-between gap-1.5 rounded-lg border px-2 py-1.5 text-[11px] transition-colors cursor-grab active:cursor-grabbing',
          native
            ? 'border-emerald-500/40 bg-emerald-500/[0.08] text-foreground hover:border-emerald-500/60'
            : 'border-border bg-card text-foreground hover:border-foreground/25 hover:bg-accent/50'
        )}
      >
        <div className="flex items-center gap-1.5 min-w-0">
          <GripVertical className="h-3.5 w-3.5 shrink-0 text-muted-foreground/50 transition-colors group-hover:text-muted-foreground" />
          <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: color }} />
          <span className="truncate font-medium">
            {locale === 'zh-CN' ? tpl.labelZh : tpl.labelEn}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-1 opacity-85 transition-opacity group-hover:opacity-100">
          <button
            type="button"
            data-testid={testId ? `${testId}-add-global` : undefined}
            onClick={() => onInsertBlock(tpl, 'global')}
            className="rounded-md border border-border bg-secondary px-1.5 py-0.5 text-[9.5px] font-semibold text-secondary-foreground transition-colors hover:border-primary hover:bg-primary hover:text-primary-foreground cursor-pointer"
            title={t('modular.addToGlobal')}
          >
            {t('modular.addToGlobal')}
          </button>
          <button
            type="button"
            data-testid={testId ? `${testId}-add-stage` : undefined}
            onClick={() => onInsertBlock(tpl, 'stage')}
            className="rounded-md border border-border bg-background px-1.5 py-0.5 text-[9.5px] font-semibold text-foreground transition-colors hover:border-foreground/30 hover:bg-accent cursor-pointer"
            title={`${t('modular.addToStage')} (${activeStageTag})`}
          >
            {t('modular.addToStage')}
          </button>
        </div>
      </div>
    );
  }

  const tabs: Array<{ id: DockTab; label: string }> = [
    { id: 'presets', label: t('modular.tabPresets') },
    { id: 'instruments', label: t('modular.tabInstruments') },
    { id: 'theory', label: t('modular.tabTheory') },
    { id: 'moodfx', label: t('modular.tabMoodFx') },
    { id: 'engine', label: t('modular.tabEngine') },
  ];

  const roleDefs: Array<{ key: 'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture'; label: string }> = [
    { key: 'lead', label: t('musician.roleLead') },
    { key: 'harmony', label: t('musician.roleHarmony') },
    { key: 'bass', label: t('musician.roleBass') },
    { key: 'rhythm', label: t('musician.roleRhythm') },
    { key: 'texture', label: t('musician.roleTexture') },
  ];

  const inputClass =
    'w-full rounded-md border border-input bg-background px-2.5 py-1.5 text-xs text-foreground placeholder:text-muted-foreground outline-none transition-colors focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/20';

  return (
    <aside
      data-testid="module-dock"
      className="flex w-[328px] shrink-0 flex-col border-r border-border bg-card text-card-foreground"
    >
      {/* Dock Tabs + Search */}
      <div className="shrink-0 space-y-2 border-b border-border p-2.5">
        <div
          role="tablist"
          className="grid grid-cols-5 gap-0.5 rounded-lg border border-border bg-muted p-0.5"
        >
          {tabs.map(tb => {
            const active = dockTab === tb.id;
            return (
              <button
                key={tb.id}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`dock-tab-${tb.id}`}
                onClick={() => setDockTab(tb.id)}
                className={cn(
                  'rounded-md py-1 text-[10.5px] font-medium transition-all cursor-pointer',
                  active
                    ? 'bg-background text-foreground shadow-xs'
                    : 'text-muted-foreground hover:text-foreground'
                )}
              >
                {tb.label}
              </button>
            );
          })}
        </div>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-muted-foreground" />
          <input
            type="text"
            data-testid="dock-search"
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder={t('modular.searchDock')}
            className="w-full rounded-md border border-input bg-background py-1.5 pl-8 pr-2.5 text-[11.5px] text-foreground placeholder:text-muted-foreground outline-none transition-colors focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/20"
          />
        </div>
      </div>

      {/* Scrollable Palette Content */}
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
        {/* TAB 1: My Custom Presets + 36 Built-in Presets */}
        {dockTab === 'presets' && (
          <>
            {/* Custom Presets Section */}
            {filteredCustomPresets.length > 0 && (
              <div className="space-y-1.5">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-foreground">
                  <Star className="h-3.5 w-3.5 fill-amber-500 text-amber-500" />
                  <span>
                    {t('modular.myPresets')} ({filteredCustomPresets.length})
                  </span>
                </div>
                {filteredCustomPresets.map(cp => (
                  <div
                    key={cp.id}
                    data-testid={`custom-preset-${cp.id}`}
                    className="rounded-xl border border-border bg-muted/40 p-2.5 transition-colors hover:border-foreground/25"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <span
                          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-white shadow-xs"
                          style={{ backgroundColor: cp.accent || '#f59e0b' }}
                        >
                          <DawIcon name={cp.icon || 'sparkles'} className="h-3.5 w-3.5" />
                        </span>
                        <div className="min-w-0">
                          <div className="truncate text-xs font-semibold text-foreground">{cp.name}</div>
                          {cp.summary && (
                            <div className="truncate text-[10px] text-muted-foreground">
                              {cp.summary}
                            </div>
                          )}
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          onClick={() => onLoadCustomPreset(cp)}
                          className="rounded-md bg-primary px-2 py-1 text-[10.5px] font-medium text-primary-foreground transition-colors hover:bg-primary/90 cursor-pointer"
                        >
                          {t('modular.loadPreset')}
                        </button>
                        <button
                          type="button"
                          onClick={() => onDeleteCustomPreset(cp.id)}
                          className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Collapsible 1-Click Starter Combos */}
            {catalog.starter_combos && catalog.starter_combos.length > 0 && !q && (
              <details className="rounded-xl border border-border bg-muted/40 p-2.5">
                <summary className="flex cursor-pointer select-none items-center gap-1.5 text-[11px] font-semibold text-foreground">
                  <Sparkles className="h-3.5 w-3.5 text-muted-foreground" />
                  <span>
                    {t('modular.starterCombos')} ({catalog.starter_combos.length})
                  </span>
                </summary>
                <div className="mt-2 space-y-1.5">
                  {catalog.starter_combos.map(combo => (
                    <button
                      key={combo.id}
                      type="button"
                      data-testid={`btn-combo-${combo.id}`}
                      onClick={() => onApplyCombo(combo)}
                      className="flex w-full items-center gap-2 rounded-lg border border-border bg-card px-2 py-1.5 text-left transition-colors hover:border-foreground/25 hover:bg-accent/50 cursor-pointer"
                    >
                      <span
                        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-white"
                        style={{ backgroundColor: combo.accent }}
                      >
                        <DawIcon name={combo.icon} className="h-3.5 w-3.5" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[10.5px] font-semibold text-foreground">
                          {pickLocalized(combo.name, locale)}
                        </div>
                        <div className="truncate text-[9.5px] text-muted-foreground">
                          {pickLocalized(combo.summary, locale)}
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              </details>
            )}

            {/* Category filter chips */}
            <div className="flex flex-wrap gap-1">
              <button
                type="button"
                data-testid="musician-cat-all"
                onClick={() => setActiveCategory('all')}
                className={cn(
                  'rounded-md border px-2 py-0.5 text-[10.5px] font-medium transition-colors cursor-pointer',
                  activeCategory === 'all'
                    ? 'border-primary bg-primary text-primary-foreground'
                    : 'border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                )}
              >
                {locale === 'zh-CN'
                  ? `全部 ${catalog.presets.length} 种`
                  : `All ${catalog.presets.length} Presets`}
              </button>
              {catalog.categories.map(cat => {
                const active = activeCategory === cat.key;
                return (
                  <button
                    key={cat.key}
                    type="button"
                    data-testid={`musician-cat-${cat.key}`}
                    onClick={() => setActiveCategory(cat.key)}
                    className={cn(
                      'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10.5px] font-medium transition-colors cursor-pointer',
                      active
                        ? 'border-primary bg-primary text-primary-foreground'
                        : 'border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                    )}
                  >
                    <span
                      className="inline-flex items-center"
                      style={active ? undefined : { color: cat.accent }}
                    >
                      <DawIcon name={cat.icon} className="h-3 w-3" />
                    </span>
                    <span>{pickLocalized(cat.name, locale)}</span>
                  </button>
                );
              })}
            </div>

            {/* 36 Built-in Presets List */}
            <div className="space-y-2" data-testid="musician-preset-grid">
              {filteredPresets.map(p => {
                const isSelected = composition.basePresetId === p.id;
                const isPlayingThis = currentPlayable?.id === `musician:${p.id}` && playing;
                return (
                  <div
                    key={p.id}
                    data-testid={`musician-preset-${p.id}`}
                    draggable
                    onDragStart={e =>
                      writeDndPayload(e, DND_MIME_PRESET, { source: 'preset', presetId: p.id }, 'copy')
                    }
                    title={locale === 'zh-CN' ? '拖拽加载预设，或点击下方按钮' : 'Drag to load preset, or use buttons below'}
                    className={cn(
                      'group rounded-xl border p-2.5 transition-all cursor-grab active:cursor-grabbing',
                      isSelected
                        ? 'border-primary bg-accent/50 ring-1 ring-primary/15'
                        : 'border-border bg-card hover:border-foreground/25 hover:bg-accent/30'
                    )}
                  >
                    <div className="flex items-start gap-2">
                      <GripVertical className="mt-1.5 h-3.5 w-3.5 shrink-0 text-muted-foreground/45 transition-colors group-hover:text-muted-foreground" />
                      <span
                        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white shadow-xs"
                        style={{ backgroundColor: p.accent }}
                      >
                        <DawIcon name={p.icon} className="h-4 w-4" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-1">
                          <div className="truncate text-[11.5px] font-semibold text-foreground">
                            {pickLocalized(p.name, locale)}
                          </div>
                          {p.qa_score != null && (
                            <Badge variant="success" className="shrink-0 px-1.5 py-0 font-mono text-[9.5px]">
                              {p.qa_score}
                            </Badge>
                          )}
                        </div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1 font-mono text-[9.5px] text-muted-foreground">
                          {p.creation_mode === 'sfx' ? (
                            <>
                              <Badge variant="warning" className="px-1.5 py-0 text-[9.5px] font-mono">
                                SFX · {p.duration}s
                              </Badge>
                              <span>· {p.sfx_profile || 'foley'}</span>
                            </>
                          ) : (
                            <>
                              <span>{p.bpm} BPM</span>
                              <span>·</span>
                              <span>{p.keyscale}</span>
                              <span>·</span>
                              <span className="font-medium text-foreground/80">{p.duration}s</span>
                              <span>
                                · {p.sections?.length || 4}
                                {locale === 'zh-CN' ? '段' : 'st'}
                              </span>
                              {!p.instrumental && (
                                <span className="font-semibold text-rose-600 dark:text-rose-400">
                                  · VOCAL({p.language})
                                </span>
                              )}
                            </>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="mt-2 flex items-center gap-1.5 pl-5">
                      {p.sample_audio_path && (
                        <button
                          type="button"
                          onClick={() =>
                            onPlayItem(
                              {
                                id: `musician:${p.id}`,
                                title: pickLocalized(p.name, locale),
                                subtitle:
                                  p.creation_mode === 'sfx'
                                    ? `SFX · ${p.duration}s`
                                    : `${p.bpm} BPM · ${p.keyscale} · ${p.duration}s`,
                                audioPath: p.sample_audio_path!,
                                accent: p.accent,
                              },
                              sampleQueue
                            )
                          }
                          className="inline-flex items-center gap-1 rounded-md border border-input bg-background px-2 py-1 text-[10.5px] font-medium text-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer"
                        >
                          {isPlayingThis ? <Pause className="h-2.5 w-2.5" /> : <Play className="h-2.5 w-2.5" />}
                          <span>{t('musician.audition')}</span>
                        </button>
                      )}
                      <button
                        type="button"
                        data-testid={`btn-load-preset-${p.id}`}
                        onClick={() => onLoadPreset(p)}
                        className="ml-auto rounded-md bg-primary px-2.5 py-1 text-[10.5px] font-semibold text-primary-foreground transition-colors hover:bg-primary/90 cursor-pointer"
                      >
                        {t('modular.loadPreset')}
                      </button>
                      <button
                        type="button"
                        data-testid={`btn-mashup-preset-${p.id}`}
                        onClick={() => onMashupPreset(p)}
                        className="rounded-md border border-input bg-secondary px-2 py-1 text-[10.5px] font-medium text-secondary-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer"
                      >
                        {t('modular.mashupPreset')}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        )}

        {/* TAB 2: 7 Sound Families × 9 Linked Ensembles + 82+ Instruments & SFX Sources */}
        {dockTab === 'instruments' && (
          <div className="space-y-3">
            {catalog.families && catalog.families.length > 0 && (
              <div className="flex flex-wrap gap-1" data-testid="dock-family-filter">
                <button
                  type="button"
                  data-testid="dock-family-all"
                  onClick={() => setActiveFamily('all')}
                  className={cn(
                    'rounded-md border px-2 py-0.5 text-[10px] font-medium transition-colors cursor-pointer',
                    activeFamily === 'all'
                      ? 'border-primary bg-primary text-primary-foreground'
                      : 'border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                  )}
                >
                  {t('modular.familyAll')}
                </button>
                {catalog.families.map(fam => {
                  const active = activeFamily === fam.id;
                  return (
                    <button
                      key={fam.id}
                      type="button"
                      data-testid={`dock-family-${fam.id}`}
                      onClick={() => setActiveFamily(fam.id)}
                      className={cn(
                        'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-medium transition-colors cursor-pointer',
                        active
                          ? 'border-primary bg-primary text-primary-foreground'
                          : 'border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                      )}
                    >
                      <span
                        className="inline-flex items-center"
                        style={active ? undefined : { color: fam.accent }}
                      >
                        <DawIcon name={fam.icon} className="h-2.5 w-2.5" />
                      </span>
                      <span>{pickLocalized(fam.name, locale)}</span>
                    </button>
                  );
                })}
              </div>
            )}

            {catalog.ensembles && activeFamily === 'all' && (
              <div className="space-y-1.5">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-foreground">
                  <Layers className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  <span>
                    {locale === 'zh-CN'
                      ? `${catalog.ensembles.length} 套乐团与音效机架（可跨界混搭）`
                      : `${catalog.ensembles.length} Ensemble & SFX Racks (Mashable)`}
                  </span>
                </div>
                {catalog.ensembles
                  .filter(e => !q || `${e.name['zh-CN']} ${e.name.en} ${e.id}`.toLowerCase().includes(q))
                  .map(ens =>
                    renderPaletteChip(
                      {
                        kind: 'ensemble',
                        value: ens.id,
                        labelZh: ens.name['zh-CN'],
                        labelEn: ens.name.en,
                        accent: ens.accent,
                      },
                      activeEnsembles.has(ens.id),
                      `dock-ens-${ens.id}`
                    )
                  )}
              </div>
            )}

            {roleDefs.map(({ key, label }) => {
              const items = (catalog.palettes.instruments[key] || [])
                .filter(o => activeFamily === 'all' || o.family === activeFamily)
                .filter(o => !q || `${o.en} ${o['zh-CN']}`.toLowerCase().includes(q))
                .sort((a, b) => (isNative(a) ? 0 : 1) - (isNative(b) ? 0 : 1));
              if (items.length === 0) return null;
              return (
                <div key={key} className="space-y-1">
                  <div className="flex items-center justify-between text-[10.5px] font-semibold uppercase tracking-wider text-muted-foreground">
                    <span>{label}</span>
                    <span className="font-mono text-[9.5px]">{items.length}</span>
                  </div>
                  {items.map((opt, idx) =>
                    renderPaletteChip(
                      {
                        kind: 'instrument',
                        role: key,
                        value: opt.en,
                        labelZh: opt['zh-CN'],
                        labelEn: opt.en,
                        accent: opt.family === 'sfx-foley' ? '#f97316' : BLOCK_KIND_COLORS.instrument,
                      },
                      isNative(opt),
                      `dock-inst-${key}-${idx}`
                    )
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* TAB 3: 8 Form Blueprints + Variation Macros + Modal Harmony + Motifs */}
        {dockTab === 'theory' && (
          <div className="space-y-3">
            {catalog.blueprints && catalog.blueprints.length > 0 && (
              <div className="space-y-1.5" data-testid="dock-blueprints-section">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-foreground">
                  <Layers className="h-3.5 w-3.5 text-muted-foreground" />
                  <span>{t('modular.blueprintsTitle')}</span>
                </div>
                <div className="space-y-1.5">
                  {catalog.blueprints
                    .filter(
                      bp =>
                        !q ||
                        `${bp.name['zh-CN']} ${bp.name.en} ${bp.summary['zh-CN']}`
                          .toLowerCase()
                          .includes(q)
                    )
                    .map(bp => (
                      <div
                        key={bp.id}
                        className="rounded-lg border border-border bg-card p-2 transition-colors hover:border-foreground/25"
                      >
                        <div className="flex items-center gap-2">
                          <span
                            className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-white"
                            style={{ backgroundColor: bp.accent }}
                          >
                            <DawIcon name={bp.icon} className="h-3.5 w-3.5" />
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="truncate text-[11px] font-semibold text-foreground">
                              {pickLocalized(bp.name, locale)}
                            </div>
                            <div className="truncate text-[9.5px] text-muted-foreground">
                              {bp.stages.length}
                              {locale === 'zh-CN' ? '段' : ' stages'} · {bp.recommended_duration}s ·{' '}
                              {pickLocalized(bp.summary, locale)}
                            </div>
                          </div>
                          <button
                            type="button"
                            data-testid={`btn-blueprint-${bp.id}`}
                            onClick={() => onApplyBlueprint(bp)}
                            className="shrink-0 rounded-md bg-primary px-2 py-1 text-[10px] font-semibold text-primary-foreground transition-colors hover:bg-primary/90 cursor-pointer"
                          >
                            {t('modular.applyBlueprintBtn')}
                          </button>
                        </div>
                      </div>
                    ))}
                </div>
              </div>
            )}

            {catalog.macros && catalog.macros.length > 0 && (
              <div className="space-y-1.5">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-foreground">
                  <Wand2 className="h-3.5 w-3.5 text-muted-foreground" />
                  <span>{t('musician.macrosLabel')}</span>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  {catalog.macros.map(m => (
                    <button
                      key={m.id}
                      type="button"
                      data-testid={`musician-macro-${m.id}`}
                      onClick={() => onApplyMacro(m)}
                      title={pickLocalized(m.desc, locale)}
                      className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-2 py-1.5 text-left text-[11px] font-medium text-foreground transition-colors hover:border-foreground/25 hover:bg-accent cursor-pointer"
                    >
                      <span style={{ color: m.accent }}>
                        <DawIcon name={m.icon} className="h-3.5 w-3.5" />
                      </span>
                      <span className="truncate">{pickLocalized(m.name, locale)}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {catalog.palettes.mode_flavors && (
              <div className="space-y-1">
                <div className="text-[10.5px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {t('musician.modeFlavorLabel')}
                </div>
                {catalog.palettes.mode_flavors
                  .filter(m => !q || `${m.id} ${m.en} ${m['zh-CN']}`.toLowerCase().includes(q))
                  .map(m =>
                    renderPaletteChip(
                      {
                        kind: 'mode',
                        value: m.id,
                        labelZh: m['zh-CN'],
                        labelEn: m.en,
                        accent: BLOCK_KIND_COLORS.mode,
                      },
                      false,
                      `dock-mode-${m.id}`
                    )
                  )}
              </div>
            )}

            {catalog.palettes.motifs && (
              <div className="space-y-1">
                <div className="text-[10.5px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {t('musician.motifLabel')}
                </div>
                {catalog.palettes.motifs
                  .filter(m => !q || `${m.en} ${m['zh-CN']}`.toLowerCase().includes(q))
                  .sort((a, b) => (isNative(a) ? 0 : 1) - (isNative(b) ? 0 : 1))
                  .map((m, idx) =>
                    renderPaletteChip(
                      {
                        kind: 'motif',
                        value: m.en,
                        labelZh: m['zh-CN'],
                        labelEn: m.en,
                        accent: BLOCK_KIND_COLORS.motif,
                      },
                      isNative(m),
                      `dock-motif-${idx}`
                    )
                  )}
              </div>
            )}
          </div>
        )}

        {/* TAB 4: Emotions, Arcs, Atmospheres & 16 Mixing FX */}
        {dockTab === 'moodfx' && (
          <div className="space-y-3">
            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t('musician.mixingTitle')}
              </div>
              {catalog.palettes.mixing_post
                .filter(o => !q || `${o.en} ${o['zh-CN']}`.toLowerCase().includes(q))
                .sort((a, b) => (isNative(a) ? 0 : 1) - (isNative(b) ? 0 : 1))
                .map((opt, idx) =>
                  renderPaletteChip(
                    {
                      kind: 'mixing',
                      value: opt.en,
                      labelZh: opt['zh-CN'],
                      labelEn: opt.en,
                      accent: BLOCK_KIND_COLORS.mixing,
                    },
                    isNative(opt),
                    `dock-mix-${idx}`
                  )
                )}
            </div>

            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t('musician.emotionLabel')}
              </div>
              {catalog.palettes.emotions
                .filter(o => !q || `${o.en} ${o['zh-CN']}`.toLowerCase().includes(q))
                .map((opt, idx) =>
                  renderPaletteChip(
                    {
                      kind: 'emotion',
                      value: opt.en,
                      labelZh: opt['zh-CN'],
                      labelEn: opt.en,
                      accent: BLOCK_KIND_COLORS.emotion,
                    },
                    false,
                    `dock-emo-${idx}`
                  )
                )}
            </div>

            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t('musician.arcLabel')}
              </div>
              {catalog.palettes.dynamic_arcs
                .filter(o => !q || `${o.en} ${o['zh-CN']}`.toLowerCase().includes(q))
                .map((opt, idx) =>
                  renderPaletteChip(
                    {
                      kind: 'arc',
                      value: opt.en,
                      labelZh: opt['zh-CN'],
                      labelEn: opt.en,
                      accent: BLOCK_KIND_COLORS.arc,
                    },
                    false,
                    `dock-arc-${idx}`
                  )
                )}
            </div>

            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t('musician.atmoLabel')}
              </div>
              {catalog.palettes.atmospheres
                .filter(o => !q || `${o.en} ${o['zh-CN']}`.toLowerCase().includes(q))
                .map((opt, idx) =>
                  renderPaletteChip(
                    {
                      kind: 'atmosphere',
                      value: opt.en,
                      labelZh: opt['zh-CN'],
                      labelEn: opt.en,
                      accent: BLOCK_KIND_COLORS.atmosphere,
                    },
                    false,
                    `dock-atmo-${idx}`
                  )
                )}
            </div>
          </div>
        )}

        {/* TAB 5: Advanced Engine Controls (Creativity / Penalty / CFG / Quality / ABC Cover) */}
        {dockTab === 'engine' && (
          <div className="space-y-3 text-xs">
            <div className="space-y-2 rounded-xl border border-border bg-muted/40 p-3">
              <div className="flex items-center justify-between font-semibold text-foreground">
                <span>{t('musician.creativityLabel')}</span>
                <Badge variant="outline" className="font-mono text-[10.5px]">
                  {composition.musicTemperature.toFixed(2)}
                </Badge>
              </div>
              <input
                type="range"
                min={0.5}
                max={1.45}
                step={0.05}
                value={composition.musicTemperature}
                onChange={e =>
                  onUpdateComposition(prev => ({
                    ...prev,
                    musicTemperature: parseFloat(e.target.value),
                  }))
                }
                className="w-full accent-primary"
              />
              <div className="flex gap-1">
                {[
                  { v: 0.78, label: t('musician.creativityConservative') },
                  { v: 1.0, label: t('musician.creativityBalanced') },
                  { v: 1.18, label: t('musician.creativityExperimental') },
                ].map(p => {
                  const active = Math.abs(composition.musicTemperature - p.v) < 0.03;
                  return (
                    <button
                      key={p.v}
                      type="button"
                      onClick={() =>
                        onUpdateComposition(prev => ({ ...prev, musicTemperature: p.v }))
                      }
                      className={cn(
                        'flex-1 rounded-md border py-1 text-[10px] font-medium transition-colors cursor-pointer',
                        active
                          ? 'border-primary bg-primary text-primary-foreground'
                          : 'border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                      )}
                    >
                      {p.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2 rounded-xl border border-border bg-muted/40 p-3">
              <div className="flex items-center justify-between font-semibold text-foreground">
                <span>{t('musician.penaltyLabel')}</span>
                <Badge variant="outline" className="font-mono text-[10.5px]">
                  {composition.loopPenalty.toFixed(2)}
                </Badge>
              </div>
              <input
                type="range"
                min={1.0}
                max={1.55}
                step={0.05}
                value={composition.loopPenalty}
                onChange={e =>
                  onUpdateComposition(prev => ({
                    ...prev,
                    loopPenalty: parseFloat(e.target.value),
                  }))
                }
                className="w-full accent-primary"
              />
              <div className="flex gap-1">
                {[
                  { v: 1.05, label: t('musician.penaltyLoop') },
                  { v: 1.2, label: t('musician.penaltyBalanced') },
                  { v: 1.38, label: t('musician.penaltyVariety') },
                ].map(p => {
                  const active = Math.abs(composition.loopPenalty - p.v) < 0.03;
                  return (
                    <button
                      key={p.v}
                      type="button"
                      onClick={() =>
                        onUpdateComposition(prev => ({ ...prev, loopPenalty: p.v }))
                      }
                      className={cn(
                        'flex-1 rounded-md border py-1 text-[10px] font-medium transition-colors cursor-pointer',
                        active
                          ? 'border-primary bg-primary text-primary-foreground'
                          : 'border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                      )}
                    >
                      {p.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2.5 rounded-xl border border-border bg-muted/40 p-3">
              <div>
                <div className="flex items-center justify-between font-semibold text-foreground">
                  <span>{t('musician.cfgLabel')}</span>
                  <Badge variant="outline" className="font-mono text-[10.5px]">
                    {composition.cfgScale.toFixed(1)}
                  </Badge>
                </div>
                <input
                  type="range"
                  min={1.0}
                  max={6.0}
                  step={0.5}
                  value={composition.cfgScale}
                  onChange={e =>
                    onUpdateComposition(prev => ({
                      ...prev,
                      cfgScale: parseFloat(e.target.value),
                    }))
                  }
                  className="mt-1.5 w-full accent-primary"
                />
                <p className="mt-1 text-[10px] leading-relaxed text-muted-foreground">
                  {locale === 'zh-CN'
                    ? 'V1-Flash 蒸馏模型固定使用 1.0；>1.0 仅适用于非 Flash 底座'
                    : 'V1-Flash distilled DiT requires 1.0; values >1.0 are for non-Flash models'}
                </p>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                  {t('musician.qualityLabel')}
                </label>
                {(() => {
                  const currentQuality = `${composition.sampler}:${composition.steps}`;
                  const qualityPresets = [
                    {
                      value: 'ab3:15',
                      label:
                        locale === 'zh-CN'
                          ? 'AB3 · 15 步（2× 极速）'
                          : 'AB3 · 15 steps (2× Fast)',
                    },
                    { value: 'midpoint:16', label: t('musician.qualityBalanced') },
                    { value: 'euler16:16', label: t('musician.qualityFast') },
                    {
                      value: 'euler50:50',
                      label:
                        locale === 'zh-CN'
                          ? '精细 (euler50 · 50步)'
                          : 'High Detail (euler50 · 50st)',
                    },
                  ];
                  const hasPreset = qualityPresets.some(q => q.value === currentQuality);
                  return (
                    <select
                      value={currentQuality}
                      onChange={e => {
                        const [sm, st] = e.target.value.split(':');
                        onUpdateComposition(prev => ({
                          ...prev,
                          sampler: sm,
                          steps: Number(st),
                        }));
                      }}
                      className={inputClass}
                    >
                      {qualityPresets.map(q => (
                        <option key={q.value} value={q.value}>
                          {q.label}
                        </option>
                      ))}
                      {!hasPreset && (
                        <option value={currentQuality}>
                          {`${composition.sampler} · ${composition.steps}${
                            locale === 'zh-CN' ? ' 步 (自定义)' : ' steps (Custom)'
                          }`}
                        </option>
                      )}
                    </select>
                  );
                })()}
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                    {t('studio.format')}
                  </label>
                  <select
                    value={composition.format}
                    onChange={e =>
                      onUpdateComposition(prev => ({
                        ...prev,
                        format: e.target.value as 'mp3' | 'flac' | 'wav',
                      }))
                    }
                    className={inputClass}
                  >
                    <option value="mp3">MP3</option>
                    <option value="flac">FLAC</option>
                    <option value="wav">WAV</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
                    {t('studio.seed')}
                  </label>
                  <input
                    type="number"
                    value={composition.seed}
                    onChange={e => onUpdateComposition(prev => ({ ...prev, seed: e.target.value }))}
                    placeholder={t('studio.seedAuto')}
                    className={cn(inputClass, 'font-mono')}
                  />
                </div>
              </div>

              <label className="flex cursor-pointer items-center gap-2 text-[11.5px] text-foreground">
                <input
                  type="checkbox"
                  checked={composition.lockPlanCaption}
                  onChange={e =>
                    onUpdateComposition(prev => ({ ...prev, lockPlanCaption: e.target.checked }))
                  }
                  className="rounded border-input accent-primary"
                />
                <span>{t('musician.lockPlan')}</span>
              </label>
            </div>

            {/* SFX DSP Post-Processing Card */}
            <div
              className="space-y-2 rounded-xl border border-border bg-muted/40 p-3"
              data-testid="sfx-post-panel"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-foreground">
                  {t('studio.sfxPostTitle')}
                </span>
                <Badge variant="warning" className="text-[9.5px] font-mono">
                  DSP
                </Badge>
              </div>
              <label className="flex cursor-pointer items-center gap-2 text-[11px] text-foreground">
                <input
                  type="checkbox"
                  checked={composition.sfxPost?.trimSilence ?? true}
                  onChange={e =>
                    onUpdateComposition(prev => ({
                      ...prev,
                      sfxPost: {
                        trimSilence: e.target.checked,
                        fadeEdges: prev.sfxPost?.fadeEdges ?? true,
                        normalize: prev.sfxPost?.normalize ?? true,
                      },
                    }))
                  }
                  className="rounded border-input accent-primary"
                />
                <span>{t('studio.sfxTrimSilence')}</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2 text-[11px] text-foreground">
                <input
                  type="checkbox"
                  checked={composition.sfxPost?.fadeEdges ?? true}
                  onChange={e =>
                    onUpdateComposition(prev => ({
                      ...prev,
                      sfxPost: {
                        trimSilence: prev.sfxPost?.trimSilence ?? true,
                        fadeEdges: e.target.checked,
                        normalize: prev.sfxPost?.normalize ?? true,
                      },
                    }))
                  }
                  className="rounded border-input accent-primary"
                />
                <span>{t('studio.sfxFadeEdges')}</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2 text-[11px] text-foreground">
                <input
                  type="checkbox"
                  checked={composition.sfxPost?.normalize ?? true}
                  onChange={e =>
                    onUpdateComposition(prev => ({
                      ...prev,
                      sfxPost: {
                        trimSilence: prev.sfxPost?.trimSilence ?? true,
                        fadeEdges: prev.sfxPost?.fadeEdges ?? true,
                        normalize: e.target.checked,
                      },
                    }))
                  }
                  className="rounded border-input accent-primary"
                />
                <span>{t('studio.sfxNormalize')}</span>
              </label>
            </div>

            {/* ABC Cover & Transpose */}
            <details className="rounded-xl border border-border bg-muted/40 p-3">
              <summary className="cursor-pointer font-semibold text-foreground">
                {t('musician.abcCoverTitle')}
              </summary>
              <div className="mt-2.5 space-y-2.5">
                <textarea
                  rows={3}
                  value={composition.score}
                  onChange={e => onUpdateComposition(prev => ({ ...prev, score: e.target.value }))}
                  placeholder={t('musician.abcCoverPlaceholder')}
                  className={cn(inputClass, 'font-mono text-[10.5px]')}
                />
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="mb-1 block text-[10px] font-medium text-muted-foreground">
                      {t('musician.transposeLabel')}:{' '}
                      <span className="font-mono text-foreground">{composition.scoreSemitones}</span>
                    </label>
                    <input
                      type="range"
                      min={-12}
                      max={12}
                      value={composition.scoreSemitones}
                      onChange={e =>
                        onUpdateComposition(prev => ({
                          ...prev,
                          scoreSemitones: Number(e.target.value),
                        }))
                      }
                      className="w-full accent-primary"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[10px] font-medium text-muted-foreground">
                      {t('musician.octaveLabel')}:{' '}
                      <span className="font-mono text-foreground">{composition.scoreOctaves}</span>
                    </label>
                    <input
                      type="range"
                      min={-2}
                      max={2}
                      value={composition.scoreOctaves}
                      onChange={e =>
                        onUpdateComposition(prev => ({
                          ...prev,
                          scoreOctaves: Number(e.target.value),
                        }))
                      }
                      className="w-full accent-primary"
                    />
                  </div>
                </div>
              </div>
            </details>
          </div>
        )}
      </div>
    </aside>
  );
}
