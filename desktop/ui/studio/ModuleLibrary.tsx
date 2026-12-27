import React, { useMemo, useState } from 'react';
import { Check, Pause, Play, Plus, Search, Trash2 } from 'lucide-react';
import { Button, cn } from '../components/ui';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import { BLOCK_KIND_COLORS } from '../modularUtils';
import type {
  BlockKind,
  CustomModularPreset,
  Locale,
  LocalizedText,
  ModularComposition,
  MusicianCatalog,
  MusicianPreset,
  MusicianVariationMacro,
  PlayableItem,
  StarterCombo,
  StructureBlueprint,
} from '../types';
import { INSTRUMENT_ROLES, canPlace, creationModeOf, type LaneId, type NewBlockTemplate } from './compositionOps';
import { SECTION_TYPES, laneName, sectionLabel, type StudioDrag, type Translate } from './musicianModel';
import { matchesQuery, presetCategories, presetMatches, presetMeta, presetPlayback } from './presetCatalog';

export type LibraryTab = 'presets' | 'sound' | 'color' | 'form';
const TABS: LibraryTab[] = ['presets', 'sound', 'color', 'form'];

export interface ModuleLibraryProps {
  catalog: MusicianCatalog;
  composition: ModularComposition;
  locale: Locale;
  t: Translate;
  tab: LibraryTab;
  onTab: (tab: LibraryTab) => void;
  /** Where a click adds a module. */
  lane: LaneId;
  onLane: (lane: LaneId) => void;
  drag: StudioDrag;
  playingId: string | null;
  onPlay: (item: PlayableItem, queue: PlayableItem[]) => void;
  onAddBlock: (tpl: NewBlockTemplate) => void;
  onAddSection: (tag: string) => void;
  onLoadPreset: (preset: MusicianPreset) => void;
  onMixPreset: (preset: MusicianPreset) => void;
  onLoadCustom: (preset: CustomModularPreset) => void;
  onDeleteCustom: (id: string) => void;
  onCombo: (combo: StarterCombo) => void;
  onMacro: (macro: MusicianVariationMacro) => void;
  onBlueprint: (blueprint: StructureBlueprint) => void;
}

const ROW =
  'flex w-full min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';
const ROLE_KEYS = {
  lead: 'musician.roleLead',
  harmony: 'musician.roleHarmony',
  bass: 'musician.roleBass',
  rhythm: 'musician.roleRhythm',
  texture: 'musician.roleTexture',
} as const;

function Group({ title, children }: { title: string; children: React.ReactNode }): React.ReactElement | null {
  if (!React.Children.toArray(children).length) return null;
  return (
    <section className="space-y-0.5">
      <h3 className="px-2 text-[11px] font-semibold text-muted-foreground">{title}</h3>
      {children}
    </section>
  );
}

function Filters({
  items,
  value,
  onChange,
  prefix,
  label,
}: {
  items: Array<{ id: string; label: string }>;
  value: string;
  onChange: (id: string) => void;
  prefix: string;
  label: string;
}): React.ReactElement {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1 px-1">
      {items.map(item => (
        <button
          key={item.id}
          type="button"
          data-testid={`${prefix}-${item.id}`}
          aria-pressed={value === item.id}
          onClick={() => onChange(item.id)}
          className="rounded-md border border-border px-1.5 py-0.5 text-[11px] text-muted-foreground hover:text-foreground aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-medium aria-pressed:text-selected-foreground cursor-pointer"
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

export function ModuleLibrary({
  catalog,
  composition,
  locale,
  t,
  tab,
  onTab,
  lane,
  onLane,
  drag,
  playingId,
  onPlay,
  onAddBlock,
  onAddSection,
  onLoadPreset,
  onMixPreset,
  onLoadCustom,
  onDeleteCustom,
  onCombo,
  onMacro,
  onBlueprint,
}: ModuleLibraryProps): React.ReactElement {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('all');
  const [family, setFamily] = useState('all');
  const [deleting, setDeleting] = useState<string | null>(null);

  const q = query.trim().toLowerCase();
  /** A search looks everywhere: the user should not have to know which tab has it. */
  const shows = (name: LibraryTab) => Boolean(q) || tab === name;
  const matches = (...texts: Array<string | undefined>) => matchesQuery(q, ...texts);
  const both = (text: LocalizedText) => `${text['zh-CN']} ${text.en}`;

  const kits = useMemo(
    () => new Set(composition.globalBlocks.filter(b => b.kind === 'ensemble' && b.enabled).map(b => b.value)),
    [composition.globalBlocks],
  );
  const suits = (o: { ensembles?: string[] }) => Boolean(o.ensembles?.some(e => kits.has(e)));
  const suitedFirst = <T extends { ensembles?: string[] }>(items: T[]) =>
    [...items].sort((a, b) => Number(suits(b)) - Number(suits(a)));

  function moduleRow(tpl: NewBlockTemplate, testId: string, hint?: string) {
    const label = locale === 'zh-CN' ? tpl.labelZh : tpl.labelEn;
    const added = !canPlace(composition, tpl, lane);
    return (
      <button
        key={testId}
        type="button"
        draggable
        data-testid={testId}
        aria-pressed={added}
        title={hint ? `${label}\n${hint}` : label}
        onDragStart={e => drag.start(e, { kind: 'template', block: tpl })}
        onClick={() => onAddBlock(tpl)}
        className={ROW}
      >
        <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: tpl.accent || BLOCK_KIND_COLORS[tpl.kind] }} />
        <span className="min-w-0 flex-1 truncate">{label}</span>
        {hint && <span className="shrink-0 text-[11px] text-muted-foreground">{hint}</span>}
        {added ? (
          <Check className="h-3 w-3 shrink-0 text-foreground" />
        ) : (
          <Plus className="h-3 w-3 shrink-0 text-muted-foreground" />
        )}
      </button>
    );
  }

  function paletteRows(
    kind: BlockKind,
    options: Array<{ en: string; 'zh-CN': string; ensembles?: string[] }> | undefined,
    prefix: string,
  ) {
    return suitedFirst(options || []).flatMap((o, i) =>
      matches(o.en, o['zh-CN'])
        ? [
            moduleRow(
              { kind, value: o.en, labelZh: o['zh-CN'], labelEn: o.en },
              `${prefix}-${i}`,
              suits(o) ? t('modules.suits') : undefined,
            ),
          ]
        : [],
    );
  }

  const presets = catalog.presets.filter(p => (q || category === 'all' || p.category === category) && presetMatches(p, q));
  const customs = (catalog.custom_presets || []).filter(p => matches(p.name, p.summary));
  const combos = (catalog.starter_combos || []).filter(c => matches(both(c.name), both(c.summary)));
  const kitsShown = (catalog.ensembles || []).filter(e => (q || family === 'all') && matches(e.id, both(e.name)));
  const roles = INSTRUMENT_ROLES.map(role => ({
    role,
    rows: suitedFirst((catalog.palettes.instruments[role] || []).filter(o => q || family === 'all' || o.family === family)).flatMap(
      (o, i) =>
        matches(o.en, o['zh-CN'])
          ? [
              moduleRow(
                { kind: 'instrument', role, value: o.en, labelZh: o['zh-CN'], labelEn: o.en },
                `dock-inst-${role}-${i}`,
                suits(o) ? t('modules.suits') : undefined,
              ),
            ]
          : [],
    ),
  }));
  const mixing = paletteRows('mixing', catalog.palettes.mixing_post, 'dock-mix');
  const macros = (catalog.macros || []).filter(m => matches(both(m.name), both(m.desc)));
  const modes = (catalog.palettes.mode_flavors || [])
    .filter(m => matches(m.id, m.en, m['zh-CN']))
    .map(m => moduleRow({ kind: 'mode', value: m.id, labelZh: m['zh-CN'], labelEn: m.en }, `dock-mode-${m.id}`));
  const colors: Array<[string, React.ReactNode[]]> = [
    ['modules.modes', modes],
    ['modules.emotions', paletteRows('emotion', catalog.palettes.emotions, 'dock-emo')],
    ['modules.arcs', paletteRows('arc', catalog.palettes.dynamic_arcs, 'dock-arc')],
    ['modules.atmospheres', paletteRows('atmosphere', catalog.palettes.atmospheres, 'dock-atmo')],
    ['modules.motifs', paletteRows('motif', catalog.palettes.motifs, 'dock-motif')],
  ];
  const blueprints = (catalog.blueprints || []).filter(b => matches(both(b.name), both(b.summary)));
  const sections = SECTION_TYPES.filter(tag => matches(tag, sectionLabel(tag, 'zh-CN')));
  const nothing =
    q &&
    ![presets, customs, combos, kitsShown, mixing, macros, blueprints, sections].some(list => list.length) &&
    !roles.some(r => r.rows.length) &&
    !colors.some(([, rows]) => rows.length);

  return (
    <aside
      data-testid="module-dock"
      aria-label={t('modules.title')}
      className="flex w-60 shrink-0 select-none flex-col border-r border-border bg-card xl:w-64"
    >
      <div className="shrink-0 space-y-2 border-b border-border p-2.5">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2 top-2 h-3.5 w-3.5 text-muted-foreground" />
          <input
            type="search"
            data-testid="dock-search"
            aria-label={t('modules.search')}
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder={t('modules.search')}
            className="h-8 w-full rounded-md border border-input bg-background pl-7 pr-2 text-xs outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
        <div role="tablist" className={cn('grid grid-cols-4 gap-0.5 rounded-lg bg-muted p-0.5', q && 'opacity-50')}>
          {TABS.map(name => (
            <button
              key={name}
              type="button"
              role="tab"
              aria-selected={!q && tab === name}
              data-testid={`dock-tab-${name}`}
              onClick={() => {
                setQuery('');
                onTab(name);
              }}
              className="rounded-md py-1 text-xs text-muted-foreground hover:text-foreground aria-selected:bg-background aria-selected:font-medium aria-selected:text-foreground cursor-pointer"
            >
              {t(`modules.tab.${name}`)}
            </button>
          ))}
        </div>
        {(q || tab === 'sound' || tab === 'color') && (
          <label className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
            <span className="shrink-0">{t('modules.addTo')}</span>
            <select
              data-testid="select-add-target"
              value={lane === 'global' ? 'global' : lane.stageId}
              onChange={e => onLane(e.target.value === 'global' ? 'global' : { stageId: e.target.value })}
              className="h-6 min-w-0 flex-1 rounded-md border border-input bg-background px-1 text-xs font-medium text-foreground outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="global">{t('pro.song')}</option>
              {composition.stages.map(s => (
                <option key={s.id} value={s.id}>
                  {laneName(composition, { stageId: s.id }, locale, t)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-1.5">
        {nothing && <p className="px-2 py-6 text-center text-xs text-muted-foreground">{t('modules.none')}</p>}

        {shows('presets') && (
          <>
            <Group title={t('modules.mine')}>
              {customs.map(p =>
                deleting === p.id ? (
                  <div key={p.id} role="alertdialog" className="flex items-center justify-between gap-1 px-2 py-1 text-xs text-destructive">
                    <span className="truncate">{t('modules.deleteAsk', { name: p.name })}</span>
                    <span className="flex shrink-0 gap-1">
                      <Button
                        variant="destructive"
                        size="xs"
                        data-testid="btn-confirm-delete-preset"
                        onClick={() => {
                          setDeleting(null);
                          onDeleteCustom(p.id);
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
                  <div key={p.id} data-testid={`custom-preset-${p.id}`} className="flex items-center">
                    <button type="button" className={ROW} title={p.summary || p.name} onClick={() => onLoadCustom(p)}>
                      <DawIcon name={p.icon || 'sparkles'} className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      <span className="truncate">{p.name}</span>
                    </button>
                    <button
                      type="button"
                      data-testid={`btn-delete-preset-${p.id}`}
                      aria-label={`${t('studio.delete')} ${p.name}`}
                      onClick={() => setDeleting(p.id)}
                      className="rounded p-1.5 text-muted-foreground hover:text-destructive cursor-pointer"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                ),
              )}
            </Group>
            {!q && (
              <div className="px-1">
                <select
                  data-testid="module-category-select"
                  aria-label={t('modules.tab.presets')}
                  value={category}
                  onChange={e => setCategory(e.target.value)}
                  className="h-7 w-full rounded-md border border-input bg-background px-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                >
                  <option value="all">{t('musician.categoryAll')}</option>
                  {presetCategories(catalog, locale).map(c => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div data-testid="musician-preset-grid" className="space-y-0.5">
              {presets.map(p => {
                const isPlaying = playingId === `musician:${p.id}`;
                const name = pickLocalized(p.name, locale);
                return (
                  <div
                    key={p.id}
                    draggable
                    data-testid={`musician-preset-${p.id}`}
                    onDragStart={e => drag.start(e, { kind: 'preset', id: p.id })}
                    className={cn('group flex items-center rounded-md', composition.basePresetId === p.id && 'bg-accent')}
                  >
                    <button
                      type="button"
                      data-testid={`btn-load-preset-${p.id}`}
                      aria-pressed={composition.basePresetId === p.id}
                      title={`${pickLocalized(p.summary, locale)}\n${t('modules.loadHint')}`}
                      onClick={() => onLoadPreset(p)}
                      className={ROW}
                    >
                      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded text-white" style={{ backgroundColor: p.accent }}>
                        <DawIcon name={p.icon} className="h-3.5 w-3.5" />
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{name}</span>
                        <span className="block truncate text-[11px] text-muted-foreground">{presetMeta(p, locale, t)}</span>
                      </span>
                    </button>
                    {p.sample_audio_path && (
                      <button
                        type="button"
                        aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${name}`}
                        onClick={() => onPlay(...presetPlayback(p, catalog, locale, t))}
                        className={cn(
                          'shrink-0 rounded p-1 text-muted-foreground hover:text-foreground transition-opacity cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                          isPlaying
                            ? 'opacity-100 text-action-text'
                            : 'opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 focus:opacity-100',
                        )}
                      >
                        {isPlaying ? <Pause className="h-3 w-3 text-action-text" /> : <Play className="h-3 w-3" />}
                      </button>
                    )}
                    <button
                      type="button"
                      data-testid={`btn-mashup-preset-${p.id}`}
                      aria-label={`${t('modules.mix')} ${name}`}
                      title={t('modules.mix')}
                      onClick={() => onMixPreset(p)}
                      className="shrink-0 rounded p-1 text-muted-foreground hover:text-foreground opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 focus:opacity-100 transition-opacity cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <Plus className="h-3 w-3" />
                    </button>
                  </div>
                );
              })}
            </div>
            <Group title={t('modules.combos')}>
              {combos.map(c => (
                <button
                  key={c.id}
                  type="button"
                  data-testid={`btn-combo-${c.id}`}
                  title={pickLocalized(c.summary, locale)}
                  onClick={() => onCombo(c)}
                  className={ROW}
                >
                  <DawIcon name={c.icon} className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                  <span className="truncate">{pickLocalized(c.name, locale)}</span>
                </button>
              ))}
            </Group>
          </>
        )}

        {shows('sound') && (
          <>
            {!q && (
              <div data-testid="dock-family-filter">
                <Filters
                  label={t('modules.tab.sound')}
                  prefix="dock-family"
                  value={family}
                  onChange={setFamily}
                  items={[
                    { id: 'all', label: t('modules.all') },
                    ...(catalog.families || []).map(f => ({ id: f.id, label: pickLocalized(f.name, locale) })),
                  ]}
                />
              </div>
            )}
            <Group title={t('modules.ensembles')}>
              {kitsShown.map(e =>
                moduleRow(
                  { kind: 'ensemble', value: e.id, labelZh: e.name['zh-CN'], labelEn: e.name.en, accent: e.accent },
                  `dock-ens-${e.id}`,
                ),
              )}
            </Group>
            {roles.map(({ role, rows }) => (
              <Group key={role} title={t(ROLE_KEYS[role])}>
                {rows}
              </Group>
            ))}
            {(q || family === 'all') && <Group title={t('modules.mixing')}>{mixing}</Group>}
          </>
        )}

        {shows('color') && (
          <>
            <Group title={t('modules.macros')}>
              {macros.map(m => (
                <button
                  key={m.id}
                  type="button"
                  data-testid={`musician-macro-${m.id}`}
                  title={pickLocalized(m.desc, locale)}
                  onClick={() => onMacro(m)}
                  className={ROW}
                >
                  <DawIcon name={m.icon} className="h-3.5 w-3.5 shrink-0" style={{ color: m.accent }} />
                  <span className="truncate">{pickLocalized(m.name, locale)}</span>
                </button>
              ))}
            </Group>
            {colors.map(([key, rows]) => (
              <Group key={key} title={t(key)}>
                {rows}
              </Group>
            ))}
          </>
        )}

        {shows('form') && (
          <>
            <Group title={t('modules.sections')}>
              {sections.map(tag => (
                <button
                  key={tag}
                  type="button"
                  draggable
                  data-testid={`dock-section-${tag.toLowerCase()}`}
                  onDragStart={e => drag.start(e, { kind: 'new-stage', tag })}
                  onClick={() => onAddSection(tag)}
                  className={ROW}
                >
                  <span className="flex-1">{sectionLabel(tag, locale)}</span>
                  <Plus className="h-3 w-3 text-muted-foreground" />
                </button>
              ))}
            </Group>
            <div data-testid="dock-blueprints-section">
              <Group title={t(creationModeOf(composition) === 'instrumental' ? 'modules.blueprintsInstrumental' : 'modules.blueprints')}>
                {blueprints.map(b => (
                  <button
                    key={b.id}
                    type="button"
                    data-testid={`btn-blueprint-${b.id}`}
                    title={pickLocalized(b.summary, locale)}
                    onClick={() => onBlueprint(b)}
                    className={ROW}
                  >
                    <DawIcon name={b.icon} className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                    <span className="min-w-0">
                      <span className="block truncate">{pickLocalized(b.name, locale)}</span>
                      <span className="block truncate text-[11px] text-muted-foreground">
                        {t('recipe.sections', { count: b.stages.length })} · {b.recommended_duration}s
                      </span>
                    </span>
                  </button>
                ))}
              </Group>
            </div>
          </>
        )}
      </div>
    </aside>
  );
}
