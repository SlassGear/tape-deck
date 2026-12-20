import React, { useMemo, useState } from 'react';
import {
  GripVertical,
  Layers,
  Pause,
  Play,
  Plus,
  Search,
  Sliders,
  Sparkles,
  Star,
  Trash2,
  Wand2,
} from 'lucide-react';
import { pickLocalized } from './i18n';
import { DawIcon } from './icons';
import { BLOCK_KIND_COLORS } from './modularUtils';
import type {
  BlockKind,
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
        subtitle: p.creation_mode === 'sfx' ? `SFX · ${p.duration}s` : `${p.bpm} BPM · ${p.keyscale} · ${p.duration}s`,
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
    const payload = JSON.stringify({ source: 'dock', block: tpl });
    e.dataTransfer.setData('application/x-ace-block', payload);
    e.dataTransfer.setData('text/plain', payload);
    e.dataTransfer.effectAllowed = 'copy';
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
        className={`group flex items-center justify-between gap-1.5 rounded-lg border px-2 py-1.5 text-[11px] transition cursor-grab active:cursor-grabbing ${
          native
            ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-900 dark:text-emerald-200'
            : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900/80 dark:text-slate-200 dark:hover:border-slate-700'
        }`}
      >
        <div className="flex items-center gap-1.5 min-w-0">
          <GripVertical className="h-3 w-3 shrink-0 text-slate-400" />
          <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: color }} />
          <span className="truncate font-medium">
            {locale === 'zh-CN' ? tpl.labelZh : tpl.labelEn}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-1 opacity-85 group-hover:opacity-100">
          <button
            type="button"
            data-testid={testId ? `${testId}-add-global` : undefined}
            onClick={() => onInsertBlock(tpl, 'global')}
            className="rounded bg-slate-100 px-1.5 py-0.5 text-[9.5px] font-bold text-slate-700 hover:bg-sky-500 hover:text-white dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-sky-600"
            title={t('modular.addToGlobal')}
          >
            {t('modular.addToGlobal')}
          </button>
          <button
            type="button"
            data-testid={testId ? `${testId}-add-stage` : undefined}
            onClick={() => onInsertBlock(tpl, 'stage')}
            className="rounded bg-slate-100 px-1.5 py-0.5 text-[9.5px] font-bold text-violet-700 hover:bg-violet-600 hover:text-white dark:bg-slate-800 dark:text-violet-300 dark:hover:bg-violet-600"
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

  return (
    <aside
      data-testid="module-dock"
      className="flex w-[328px] shrink-0 flex-col border-r border-slate-200 bg-white/95 dark:border-slate-800 dark:bg-slate-950/90"
    >
      {/* Dock Tabs */}
      <div className="shrink-0 border-b border-slate-200 p-2.5 dark:border-slate-800 space-y-2">
        <div className="grid grid-cols-5 gap-1 rounded-xl border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-900">
          {tabs.map(tb => (
            <button
              key={tb.id}
              type="button"
              data-testid={`dock-tab-${tb.id}`}
              onClick={() => setDockTab(tb.id)}
              className={`rounded-lg py-1 text-[10.5px] font-bold transition ${
                dockTab === tb.id
                  ? 'bg-white text-slate-900 shadow-xs dark:bg-sky-600 dark:text-white'
                  : 'text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              {tb.label}
            </button>
          ))}
        </div>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            data-testid="dock-search"
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder={t('modular.searchDock')}
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-2.5 text-[11.5px] outline-none focus:border-sky-500 dark:border-slate-800 dark:bg-slate-900"
          />
        </div>
      </div>

      {/* Scrollable Palette Content */}
      <div className="min-h-0 flex-1 overflow-y-auto p-3 space-y-3">
        {/* TAB 1: My Custom Presets + 36 Built-in Presets */}
        {dockTab === 'presets' && (
          <>
            {/* Custom Presets Section */}
            {filteredCustomPresets.length > 0 && (
              <div className="space-y-1.5">
                <div className="flex items-center gap-1.5 text-[11px] font-extrabold text-amber-600 dark:text-amber-400">
                  <Star className="h-3.5 w-3.5 fill-current" />
                  <span>
                    {t('modular.myPresets')} ({filteredCustomPresets.length})
                  </span>
                </div>
                {filteredCustomPresets.map(cp => (
                  <div
                    key={cp.id}
                    data-testid={`custom-preset-${cp.id}`}
                    className="rounded-xl border border-amber-500/35 bg-amber-500/5 p-2.5 dark:bg-amber-500/10"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-white"
                          style={{ backgroundColor: cp.accent || '#f59e0b' }}
                        >
                          <DawIcon name={cp.icon || 'sparkles'} className="h-3.5 w-3.5" />
                        </span>
                        <div className="min-w-0">
                          <div className="truncate text-xs font-bold">{cp.name}</div>
                          {cp.summary && (
                            <div className="truncate text-[10px] text-slate-500 dark:text-slate-400">
                              {cp.summary}
                            </div>
                          )}
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          onClick={() => onLoadCustomPreset(cp)}
                          className="rounded-md bg-amber-600 px-2 py-0.5 text-[10.5px] font-bold text-white hover:bg-amber-500"
                        >
                          {t('modular.loadPreset')}
                        </button>
                        <button
                          type="button"
                          onClick={() => onDeleteCustomPreset(cp.id)}
                          className="rounded p-1 text-slate-400 hover:bg-rose-500/15 hover:text-rose-500"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Collapsible 1-Click Starter Combos */}
            {catalog.starter_combos && catalog.starter_combos.length > 0 && !q && (
              <details className="rounded-xl border border-sky-400/30 bg-sky-500/[0.05] p-2 dark:border-sky-500/25">
                <summary className="cursor-pointer select-none text-[11px] font-extrabold text-sky-700 dark:text-sky-300">
                  ✦ {t('modular.starterCombos')} ({catalog.starter_combos.length})
                </summary>
                <div className="mt-2 space-y-1.5">
                  {catalog.starter_combos.map(combo => (
                    <button
                      key={combo.id}
                      type="button"
                      data-testid={`btn-combo-${combo.id}`}
                      onClick={() => onApplyCombo(combo)}
                      className="flex w-full items-center gap-2 rounded-lg border border-slate-200/80 bg-white px-2 py-1.5 text-left transition hover:border-sky-400 dark:border-slate-800 dark:bg-slate-900/90"
                    >
                      <span
                        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-white"
                        style={{ backgroundColor: combo.accent }}
                      >
                        <DawIcon name={combo.icon} className="h-3.5 w-3.5" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[10.5px] font-extrabold">
                          {pickLocalized(combo.name, locale)}
                        </div>
                        <div className="truncate text-[9.5px] text-slate-500 dark:text-slate-400">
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
                className={`rounded-full px-2 py-0.5 text-[10.5px] font-bold ${
                  activeCategory === 'all'
                    ? 'bg-sky-600 text-white'
                    : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                }`}
              >
                {locale === 'zh-CN' ? `全部 ${catalog.presets.length} 种` : `All ${catalog.presets.length} Presets`}
              </button>
              {catalog.categories.map(cat => (
                <button
                  key={cat.key}
                  type="button"
                  data-testid={`musician-cat-${cat.key}`}
                  onClick={() => setActiveCategory(cat.key)}
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10.5px] font-bold ${
                    activeCategory === cat.key
                      ? 'text-white'
                      : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                  }`}
                  style={activeCategory === cat.key ? { backgroundColor: cat.accent } : undefined}
                >
                  <DawIcon name={cat.icon} className="h-3 w-3" />
                  <span>{pickLocalized(cat.name, locale)}</span>
                </button>
              ))}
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
                    onDragStart={e => {
                      const payload = JSON.stringify({ source: 'preset', presetId: p.id });
                      e.dataTransfer.setData('application/x-ace-preset', payload);
                      e.dataTransfer.setData('text/plain', payload);
                      e.dataTransfer.effectAllowed = 'copy';
                    }}
                    className={`rounded-xl border p-2.5 transition cursor-grab active:cursor-grabbing ${
                      isSelected
                        ? 'border-sky-500 bg-sky-500/10'
                        : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900/70 dark:hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-start gap-2">
                      <span
                        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white"
                        style={{ backgroundColor: p.accent }}
                      >
                        <DawIcon name={p.icon} className="h-4 w-4" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-1">
                          <div className="truncate text-[11.5px] font-extrabold">{pickLocalized(p.name, locale)}</div>
                          {p.qa_score != null && (
                            <span className="shrink-0 rounded bg-emerald-500/15 px-1 py-0.5 font-mono text-[9.5px] font-bold text-emerald-700 dark:text-emerald-300">
                              {p.qa_score}
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 flex flex-wrap gap-1 font-mono text-[9.5px] text-slate-500 dark:text-slate-400">
                          {p.creation_mode === 'sfx' ? (
                            <>
                              <span className="rounded bg-orange-500/15 px-1 font-bold text-orange-600 dark:text-orange-300">
                                SFX · {p.duration}s
                              </span>
                              <span>· {p.sfx_profile || 'foley'}</span>
                            </>
                          ) : (
                            <>
                              <span>{p.bpm} BPM</span>
                              <span>·</span>
                              <span>{p.keyscale}</span>
                              <span>·</span>
                              <span className="text-sky-600 dark:text-sky-400">{p.duration}s</span>
                              <span>· {p.sections?.length || 4}{locale === 'zh-CN' ? '段' : 'st'}</span>
                              {!p.instrumental && (
                                <span className="text-rose-500 font-bold">· VOCAL({p.language})</span>
                              )}
                            </>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="mt-2 flex items-center gap-1.5">
                      {p.sample_audio_path && (
                        <button
                          type="button"
                          onClick={() =>
                            onPlayItem(
                              {
                                id: `musician:${p.id}`,
                                title: pickLocalized(p.name, locale),
                                subtitle: p.creation_mode === 'sfx' ? `SFX · ${p.duration}s` : `${p.bpm} BPM · ${p.keyscale} · ${p.duration}s`,
                                audioPath: p.sample_audio_path!,
                                accent: p.accent,
                              },
                              sampleQueue
                            )
                          }
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-0.5 text-[10.5px] font-semibold hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                        >
                          {isPlayingThis ? <Pause className="h-2.5 w-2.5" /> : <Play className="h-2.5 w-2.5" />}
                          <span>{t('musician.audition')}</span>
                        </button>
                      )}
                      <button
                        type="button"
                        data-testid={`btn-load-preset-${p.id}`}
                        onClick={() => onLoadPreset(p)}
                        className="ml-auto rounded-md bg-slate-900 px-2 py-0.5 text-[10.5px] font-bold text-white hover:bg-slate-800 dark:bg-sky-600 dark:hover:bg-sky-500"
                      >
                        {t('modular.loadPreset')}
                      </button>
                      <button
                        type="button"
                        data-testid={`btn-mashup-preset-${p.id}`}
                        onClick={() => onMashupPreset(p)}
                        className="rounded-md border border-violet-400/40 bg-violet-500/10 px-2 py-0.5 text-[10.5px] font-bold text-violet-700 hover:bg-violet-500/20 dark:text-violet-300"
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
                  className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                    activeFamily === 'all'
                      ? 'bg-sky-600 text-white'
                      : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                  }`}
                >
                  {t('modular.familyAll')}
                </button>
                {catalog.families.map(fam => (
                  <button
                    key={fam.id}
                    type="button"
                    data-testid={`dock-family-${fam.id}`}
                    onClick={() => setActiveFamily(fam.id)}
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                      activeFamily === fam.id
                        ? 'text-white'
                        : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                    }`}
                    style={activeFamily === fam.id ? { backgroundColor: fam.accent } : undefined}
                  >
                    <DawIcon name={fam.icon} className="h-2.5 w-2.5" />
                    <span>{pickLocalized(fam.name, locale)}</span>
                  </button>
                ))}
              </div>
            )}

            {catalog.ensembles && activeFamily === 'all' && (
              <div className="space-y-1.5">
                <div className="flex items-center gap-1.5 text-[11px] font-extrabold text-emerald-600 dark:text-emerald-400">
                  <Layers className="h-3.5 w-3.5" />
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
                  <div className="flex items-center justify-between text-[10.5px] font-extrabold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    <span>{label}</span>
                    <span className="font-mono text-[9.5px] opacity-70">{items.length}</span>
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
                <div className="flex items-center gap-1.5 text-[11px] font-extrabold text-sky-600 dark:text-sky-400">
                  <Layers className="h-3.5 w-3.5" />
                  <span>{t('modular.blueprintsTitle')}</span>
                </div>
                <div className="space-y-1.5">
                  {catalog.blueprints
                    .filter(bp => !q || `${bp.name['zh-CN']} ${bp.name.en} ${bp.summary['zh-CN']}`.toLowerCase().includes(q))
                    .map(bp => (
                      <div
                        key={bp.id}
                        className="rounded-lg border border-slate-200 bg-white p-2 dark:border-slate-800 dark:bg-slate-900/80"
                      >
                        <div className="flex items-center gap-2">
                          <span
                            className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-white"
                            style={{ backgroundColor: bp.accent }}
                          >
                            <DawIcon name={bp.icon} className="h-3.5 w-3.5" />
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="truncate text-[11px] font-extrabold">
                              {pickLocalized(bp.name, locale)}
                            </div>
                            <div className="truncate text-[9.5px] text-slate-500 dark:text-slate-400">
                              {bp.stages.length}{locale === 'zh-CN' ? '段' : ' stages'} · {bp.recommended_duration}s ·{' '}
                              {pickLocalized(bp.summary, locale)}
                            </div>
                          </div>
                          <button
                            type="button"
                            data-testid={`btn-blueprint-${bp.id}`}
                            onClick={() => onApplyBlueprint(bp)}
                            className="shrink-0 rounded-md bg-sky-600 px-2 py-1 text-[10px] font-bold text-white hover:bg-sky-500"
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
                <div className="flex items-center gap-1.5 text-[11px] font-extrabold text-amber-600 dark:text-amber-400">
                  <Wand2 className="h-3.5 w-3.5" />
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
                      className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-left text-[11px] font-bold hover:border-amber-400 dark:border-slate-800 dark:bg-slate-900"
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
                <div className="text-[10.5px] font-extrabold uppercase text-slate-500">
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
                <div className="text-[10.5px] font-extrabold uppercase text-slate-500">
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
              <div className="text-[10.5px] font-extrabold uppercase text-violet-500">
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
              <div className="text-[10.5px] font-extrabold uppercase text-slate-500">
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
              <div className="text-[10.5px] font-extrabold uppercase text-slate-500">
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
              <div className="text-[10.5px] font-extrabold uppercase text-slate-500">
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
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900/70 space-y-2">
              <div className="flex items-center justify-between font-bold">
                <span>{t('musician.creativityLabel')}</span>
                <span className="font-mono text-sky-500">{composition.musicTemperature.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0.5}
                max={1.45}
                step={0.05}
                value={composition.musicTemperature}
                onChange={e =>
                  onUpdateComposition(prev => ({ ...prev, musicTemperature: parseFloat(e.target.value) }))
                }
                className="w-full accent-sky-500"
              />
              <div className="flex gap-1">
                {[
                  { v: 0.78, label: t('musician.creativityConservative') },
                  { v: 1.0, label: t('musician.creativityBalanced') },
                  { v: 1.18, label: t('musician.creativityExperimental') },
                ].map(p => (
                  <button
                    key={p.v}
                    type="button"
                    onClick={() => onUpdateComposition(prev => ({ ...prev, musicTemperature: p.v }))}
                    className={`flex-1 rounded py-0.5 text-[10px] font-bold ${
                      Math.abs(composition.musicTemperature - p.v) < 0.03
                        ? 'bg-sky-600 text-white'
                        : 'bg-white text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                    }`}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900/70 space-y-2">
              <div className="flex items-center justify-between font-bold">
                <span>{t('musician.penaltyLabel')}</span>
                <span className="font-mono text-violet-500">{composition.loopPenalty.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={1.0}
                max={1.55}
                step={0.05}
                value={composition.loopPenalty}
                onChange={e =>
                  onUpdateComposition(prev => ({ ...prev, loopPenalty: parseFloat(e.target.value) }))
                }
                className="w-full accent-violet-500"
              />
              <div className="flex gap-1">
                {[
                  { v: 1.05, label: t('musician.penaltyLoop') },
                  { v: 1.2, label: t('musician.penaltyBalanced') },
                  { v: 1.38, label: t('musician.penaltyVariety') },
                ].map(p => (
                  <button
                    key={p.v}
                    type="button"
                    onClick={() => onUpdateComposition(prev => ({ ...prev, loopPenalty: p.v }))}
                    className={`flex-1 rounded py-0.5 text-[10px] font-bold ${
                      Math.abs(composition.loopPenalty - p.v) < 0.03
                        ? 'bg-violet-600 text-white'
                        : 'bg-white text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                    }`}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900/70 space-y-2.5">
              <div>
                <div className="flex items-center justify-between font-bold">
                  <span>{t('musician.cfgLabel')}</span>
                  <span className="font-mono text-amber-500">{composition.cfgScale.toFixed(1)}</span>
                </div>
                <input
                  type="range"
                  min={1.0}
                  max={6.0}
                  step={0.5}
                  value={composition.cfgScale}
                  onChange={e =>
                    onUpdateComposition(prev => ({ ...prev, cfgScale: parseFloat(e.target.value) }))
                  }
                  className="mt-1 w-full accent-amber-500"
                />
                <p className="mt-0.5 text-[10px] text-slate-400">
                  {locale === 'zh-CN'
                    ? 'V1-Flash 蒸馏模型固定使用 1.0；>1.0 仅适用于非 Flash 底座'
                    : 'V1-Flash distilled DiT requires 1.0; values >1.0 are for non-Flash models'}
                </p>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-500">{t('musician.qualityLabel')}</label>
                <select
                  value={`${composition.sampler}:${composition.steps}`}
                  onChange={e => {
                    const [sm, st] = e.target.value.split(':');
                    onUpdateComposition(prev => ({ ...prev, sampler: sm, steps: Number(st) }));
                  }}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="euler16:16">{t('musician.qualityFast')}</option>
                  <option value="midpoint:16">{t('musician.qualityBalanced')}</option>
                  <option value="euler50:32">{t('musician.qualityHigh')}</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] font-bold text-slate-500">{t('studio.format')}</label>
                  <select
                    value={composition.format}
                    onChange={e =>
                      onUpdateComposition(prev => ({ ...prev, format: e.target.value as 'mp3' | 'flac' | 'wav' }))
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
                  >
                    <option value="mp3">MP3</option>
                    <option value="flac">FLAC</option>
                    <option value="wav">WAV</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-500">{t('studio.seed')}</label>
                  <input
                    type="number"
                    value={composition.seed}
                    onChange={e => onUpdateComposition(prev => ({ ...prev, seed: e.target.value }))}
                    placeholder={t('studio.seedAuto')}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
              </div>

              <label className="flex items-center gap-2 text-[11.5px]">
                <input
                  type="checkbox"
                  checked={composition.lockPlanCaption}
                  onChange={e =>
                    onUpdateComposition(prev => ({ ...prev, lockPlanCaption: e.target.checked }))
                  }
                  className="rounded accent-sky-600"
                />
                <span>{t('musician.lockPlan')}</span>
              </label>
            </div>

            {/* SFX DSP Post-Processing Card */}
            <div className="rounded-xl border border-orange-400/35 bg-orange-500/[0.06] p-3 space-y-2" data-testid="sfx-post-panel">
              <div className="text-[11px] font-extrabold text-orange-600 dark:text-orange-300">
                ⚡ {t('studio.sfxPostTitle')}
              </div>
              <label className="flex items-center gap-2 text-[11px]">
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
                  className="rounded accent-orange-500"
                />
                <span>{t('studio.sfxTrimSilence')}</span>
              </label>
              <label className="flex items-center gap-2 text-[11px]">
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
                  className="rounded accent-orange-500"
                />
                <span>{t('studio.sfxFadeEdges')}</span>
              </label>
              <label className="flex items-center gap-2 text-[11px]">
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
                  className="rounded accent-orange-500"
                />
                <span>{t('studio.sfxNormalize')}</span>
              </label>
            </div>

            {/* ABC Cover & Transpose */}
            <details className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900/70">
              <summary className="cursor-pointer font-bold">{t('musician.abcCoverTitle')}</summary>
              <div className="mt-2 space-y-2">
                <textarea
                  rows={3}
                  value={composition.score}
                  onChange={e => onUpdateComposition(prev => ({ ...prev, score: e.target.value }))}
                  placeholder={t('musician.abcCoverPlaceholder')}
                  className="w-full rounded-lg border border-slate-200 bg-white p-2 font-mono text-[10.5px] dark:border-slate-700 dark:bg-slate-950"
                />
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[10px] font-semibold text-slate-500">
                      {t('musician.transposeLabel')}: {composition.scoreSemitones}
                    </label>
                    <input
                      type="range"
                      min={-12}
                      max={12}
                      value={composition.scoreSemitones}
                      onChange={e =>
                        onUpdateComposition(prev => ({ ...prev, scoreSemitones: Number(e.target.value) }))
                      }
                      className="w-full accent-sky-500"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-semibold text-slate-500">
                      {t('musician.octaveLabel')}: {composition.scoreOctaves}
                    </label>
                    <input
                      type="range"
                      min={-2}
                      max={2}
                      value={composition.scoreOctaves}
                      onChange={e =>
                        onUpdateComposition(prev => ({ ...prev, scoreOctaves: Number(e.target.value) }))
                      }
                      className="w-full accent-sky-500"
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
