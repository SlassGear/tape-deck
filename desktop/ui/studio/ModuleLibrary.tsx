import React, { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Check, GripVertical, LayoutTemplate, Plus, Search } from 'lucide-react';
import { QuietDisclosure, cn } from '../components/ui';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import { BLOCK_KIND_COLORS } from '../modularUtils';
import type {
  BlockKind,
  Locale,
  LocalizedText,
  ModularComposition,
  MusicianCatalog,
  MusicianVariationMacro,
  StructureBlueprint,
} from '../types';
import { INSTRUMENT_ROLES, canPlace, creationModeOf, type LaneId, type NewBlockTemplate } from './compositionOps';
import { SECTION_TYPES, laneName, sectionLabel, type StudioDrag, type Translate } from './musicianModel';
import { matchesQuery } from './presetCatalog';

export type LibraryTab = 'sound' | 'color' | 'form';
const TABS: LibraryTab[] = ['sound', 'color', 'form'];

export interface ModuleLibraryProps {
  catalog: MusicianCatalog;
  composition: ModularComposition;
  locale: Locale;
  t: Translate;
  tab: LibraryTab;
  onTab: (tab: LibraryTab) => void;
  /** Whether section stage cards are currently visible on the canvas. */
  showSections?: boolean;
  drag: StudioDrag;
  onAddBlock: (tpl: NewBlockTemplate, targetLane: LaneId) => void;
  onAddSection: (tag: string) => void;
  onMacro: (macro: MusicianVariationMacro) => void;
  onBlueprint: (blueprint: StructureBlueprint) => void;
}

const DRAG_ROW =
  'group flex w-full min-w-0 items-center gap-1.5 rounded-md px-1.5 py-1.5 text-left text-xs hover:bg-accent cursor-grab active:cursor-grabbing focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';
const ACTION_ROW =
  'flex w-full min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';
const APPLY_PILL =
  'shrink-0 rounded border border-border/80 bg-background px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground';
const ROLE_KEYS = {
  lead: 'musician.roleLead',
  harmony: 'musician.roleHarmony',
  bass: 'musician.roleBass',
  rhythm: 'musician.roleRhythm',
  texture: 'musician.roleTexture',
} as const;

export function ModuleLibrary({
  catalog,
  composition,
  locale,
  t,
  tab,
  onTab,
  showSections = true,
  drag,
  onAddBlock,
  onAddSection,
  onMacro,
  onBlueprint,
}: ModuleLibraryProps): React.ReactElement {
  const [query, setQuery] = useState('');
  const [family, setFamily] = useState('all');
  const [pendingAdd, setPendingAdd] = useState<{
    tpl: NewBlockTemplate;
    testId: string;
    trigger: HTMLButtonElement;
  } | null>(null);
  const [popupPos, setPopupPos] = useState<{ left: number; top: number }>({ left: -9999, top: -9999 });
  const popupRef = useRef<HTMLDivElement | null>(null);
  const popupId = useId();

  useLayoutEffect(() => {
    if (!pendingAdd) return;
    const panel = popupRef.current;
    if (!panel) return;
    const tr = pendingAdd.trigger.getBoundingClientRect();
    const pr = panel.getBoundingClientRect();
    const pad = 8;
    const gap = 6;
    const rightSpace = window.innerWidth - tr.right - gap - pad;
    const left =
      rightSpace >= pr.width
        ? tr.right + gap
        : Math.max(pad, Math.min(tr.left, window.innerWidth - pr.width - pad));
    const top = Math.max(pad, Math.min(tr.top, window.innerHeight - pr.height - pad));
    setPopupPos({ left, top });
  }, [pendingAdd, composition.stages.length]);

  useEffect(() => {
    if (!pendingAdd) return;
    const trigger = pendingAdd.trigger;
    const raf = window.requestAnimationFrame(() => {
      popupRef.current?.querySelector<HTMLButtonElement>('button')?.focus();
    });
    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (popupRef.current?.contains(target) || trigger.contains(target)) return;
      setPendingAdd(null);
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        setPendingAdd(null);
        trigger.focus();
      }
    }
    function onOtherOpen(e: Event) {
      const detail = (e as CustomEvent<string>).detail;
      if (detail !== popupId) setPendingAdd(null);
    }
    function onScroll(e: Event) {
      if (popupRef.current?.contains(e.target as Node)) return;
      setPendingAdd(null);
    }
    function onResize() {
      setPendingAdd(null);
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
  }, [pendingAdd, popupId]);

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

  const dragHint = t('modules.dragOrClickHint');

  function moduleRow(tpl: NewBlockTemplate, testId: string, hint?: string) {
    const label = locale === 'zh-CN' ? tpl.labelZh : tpl.labelEn;
    const placedAnywhere =
      !canPlace(composition, tpl, 'global') ||
      composition.stages.some(s => !canPlace(composition, tpl, { stageId: s.id }));
    const isMenuOpen = pendingAdd?.testId === testId;
    return (
      <button
        key={testId}
        type="button"
        draggable
        data-testid={testId}
        aria-haspopup="dialog"
        aria-expanded={isMenuOpen}
        aria-controls={isMenuOpen ? popupId : undefined}
        title={hint ? `${label} · ${hint}\n${dragHint}` : `${label}\n${dragHint}`}
        onDragStart={e => {
          setPendingAdd(null);
          drag.start(e, { kind: 'template', block: tpl });
        }}
        onClick={e => {
          if (isMenuOpen) {
            setPendingAdd(null);
            return;
          }
          window.dispatchEvent(new CustomEvent('tape-deck:info-popover-open', { detail: popupId }));
          setPendingAdd({ tpl, testId, trigger: e.currentTarget });
        }}
        className={cn(DRAG_ROW, isMenuOpen && 'bg-accent text-foreground')}
      >
        <GripVertical
          className="h-3 w-3 shrink-0 text-muted-foreground/70 transition-colors group-hover:text-foreground"
          aria-hidden="true"
        />
        <span
          className="h-2 w-2 shrink-0 rounded-full"
          style={{ backgroundColor: tpl.accent || BLOCK_KIND_COLORS[tpl.kind] }}
        />
        <span className="min-w-0 flex-1 truncate">{label}</span>
        {hint && <span className="shrink-0 text-[11px] text-muted-foreground">{hint}</span>}
        {placedAnywhere ? (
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

  const kitsShown = (catalog.ensembles || []).filter(e => (q || family === 'all') && matches(e.id, both(e.name)));
  const roles = INSTRUMENT_ROLES.map(role => ({
    role,
    rows: suitedFirst(
      (catalog.palettes.instruments[role] || []).filter(o => q || family === 'all' || o.family === family),
    ).flatMap((o, i) =>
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
  const colors: Array<{ id: string; key: string; defaultOpen: boolean; rows: React.ReactNode[] }> = [
    { id: 'modes', key: 'modules.modes', defaultOpen: false, rows: modes },
    { id: 'emotions', key: 'modules.emotions', defaultOpen: false, rows: paletteRows('emotion', catalog.palettes.emotions, 'dock-emo') },
    { id: 'arcs', key: 'modules.arcs', defaultOpen: false, rows: paletteRows('arc', catalog.palettes.dynamic_arcs, 'dock-arc') },
    { id: 'atmospheres', key: 'modules.atmospheres', defaultOpen: false, rows: paletteRows('atmosphere', catalog.palettes.atmospheres, 'dock-atmo') },
    { id: 'motifs', key: 'modules.motifs', defaultOpen: false, rows: paletteRows('motif', catalog.palettes.motifs, 'dock-motif') },
  ];
  const blueprints = (catalog.blueprints || []).filter(b => matches(both(b.name), both(b.summary)));
  const sections = SECTION_TYPES.filter(tag => matches(tag, sectionLabel(tag, 'zh-CN')));
  const nothing =
    q &&
    ![kitsShown, mixing, macros, blueprints, sections].some(list => list.length) &&
    !roles.some(r => r.rows.length) &&
    !colors.some(c => c.rows.length);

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
            onChange={e => {
              setQuery(e.target.value);
              setPendingAdd(null);
            }}
            placeholder={t('modules.search')}
            className="h-8 w-full rounded-md border border-input bg-background pl-7 pr-2 text-xs outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
        <div role="tablist" className={cn('grid grid-cols-3 gap-0.5 rounded-lg bg-muted p-0.5', q && 'opacity-50')}>
          {TABS.map(name => (
            <button
              key={name}
              type="button"
              role="tab"
              aria-selected={!q && tab === name}
              data-testid={`dock-tab-${name}`}
              onClick={() => {
                setQuery('');
                setPendingAdd(null);
                onTab(name);
              }}
              className="rounded-md py-1 text-xs text-muted-foreground hover:text-foreground aria-selected:bg-background aria-selected:font-medium aria-selected:text-foreground cursor-pointer"
            >
              {t(`modules.tab.${name}`)}
            </button>
          ))}
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-2.5 overflow-y-auto p-2">
        {nothing && <p className="px-2 py-6 text-center text-xs text-muted-foreground">{t('modules.none')}</p>}

        {shows('sound') && (
          <>
            {!q && (
              <div data-testid="dock-family-filter">
                <select
                  data-testid="dock-family-select"
                  aria-label={t('modules.allFamilies')}
                  value={family}
                  onChange={e => {
                    setFamily(e.target.value);
                    setPendingAdd(null);
                  }}
                  className="h-7 w-full rounded-md border border-input bg-background px-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                >
                  <option value="all">{t('modules.allFamilies')}</option>
                  {(catalog.families || []).map(f => (
                    <option key={f.id} value={f.id}>
                      {pickLocalized(f.name, locale)}
                    </option>
                  ))}
                </select>
              </div>
            )}
            {kitsShown.length > 0 && (
              <QuietDisclosure
                key={q ? 'ensembles-q' : 'ensembles-browse'}
                compact
                persistId="v82-dock-sound-ensembles"
                testId="dock-sound-toggle-ensembles"
                title={t('modules.ensembles')}
                note={String(kitsShown.length)}
                defaultOpen={false}
                force={Boolean(q)}
                bodyClassName="space-y-0.5 px-1 py-1"
              >
                {kitsShown.map(e =>
                  moduleRow(
                    { kind: 'ensemble', value: e.id, labelZh: e.name['zh-CN'], labelEn: e.name.en, accent: e.accent },
                    `dock-ens-${e.id}`,
                  ),
                )}
              </QuietDisclosure>
            )}
            {roles.map(({ role, rows }) =>
              rows.length > 0 ? (
                <QuietDisclosure
                  key={`${role}-${q ? 'q' : family}`}
                  compact
                  persistId={`v82-dock-sound-${role}`}
                  testId={`dock-sound-toggle-${role}`}
                  title={t(ROLE_KEYS[role])}
                  note={String(rows.length)}
                  defaultOpen={false}
                  force={Boolean(q) || (family !== 'all' && rows.length > 0)}
                  bodyClassName="space-y-0.5 px-1 py-1"
                >
                  {rows}
                </QuietDisclosure>
              ) : null,
            )}
            {(q || family === 'all') && mixing.length > 0 && (
              <QuietDisclosure
                key={q ? 'mixing-q' : 'mixing-browse'}
                compact
                persistId="v82-dock-sound-mixing"
                testId="dock-sound-toggle-mixing"
                title={t('modules.mixing')}
                note={String(mixing.length)}
                defaultOpen={false}
                force={Boolean(q)}
                bodyClassName="space-y-0.5 px-1 py-1"
              >
                {mixing}
              </QuietDisclosure>
            )}
          </>
        )}

        {shows('color') && (
          <>
            {macros.length > 0 && (
              <section
                data-testid="dock-macros-section"
                className="space-y-1 rounded-lg border border-border/80 bg-muted/25 p-1.5"
              >
                <h3
                  className="px-1.5 text-[11px] font-semibold text-muted-foreground"
                  title={t('modules.actionsClickHint')}
                >
                  {t('modules.actionsGroupTitle')}
                </h3>
                <div className="space-y-0.5">
                  {macros.map(m => (
                    <button
                      key={m.id}
                      type="button"
                      data-testid={`musician-macro-${m.id}`}
                      title={`${pickLocalized(m.desc, locale)}\n${t('modules.actionsClickHint')}`}
                      onClick={() => onMacro(m)}
                      className={ACTION_ROW}
                    >
                      <DawIcon name={m.icon} className="h-3.5 w-3.5 shrink-0" style={{ color: m.accent }} />
                      <span className="min-w-0 flex-1 truncate">{pickLocalized(m.name, locale)}</span>
                      <span className={APPLY_PILL}>{t('modules.applyAction')}</span>
                    </button>
                  ))}
                </div>
              </section>
            )}
            {colors.map(({ id, key, defaultOpen, rows }) =>
              rows.length > 0 ? (
                <QuietDisclosure
                  key={`${id}-${q ? 'q' : 'browse'}`}
                  compact
                  persistId={`v82-dock-color-${id}`}
                  testId={`dock-color-toggle-${id}`}
                  title={t(key)}
                  note={String(rows.length)}
                  defaultOpen={defaultOpen}
                  force={Boolean(q)}
                  bodyClassName="space-y-0.5 px-1 py-1"
                >
                  {rows}
                </QuietDisclosure>
              ) : null,
            )}
          </>
        )}

        {shows('form') && (
          <>
            {sections.length > 0 && (
              <section className="space-y-0.5">
                <h3 className="px-1.5 text-[11px] font-semibold text-muted-foreground">{t('modules.sections')}</h3>
                {sections.map(tag => (
                  <button
                    key={tag}
                    type="button"
                    draggable
                    data-testid={`dock-section-${tag.toLowerCase()}`}
                    title={`${sectionLabel(tag, locale)}\n${dragHint}`}
                    onDragStart={e => drag.start(e, { kind: 'new-stage', tag })}
                    onClick={() => onAddSection(tag)}
                    className={DRAG_ROW}
                  >
                    <GripVertical
                      className="h-3 w-3 shrink-0 text-muted-foreground/45 transition-colors group-hover:text-muted-foreground"
                      aria-hidden="true"
                    />
                    <span className="min-w-0 flex-1 truncate">{sectionLabel(tag, locale)}</span>
                    <Plus className="h-3 w-3 shrink-0 text-muted-foreground" />
                  </button>
                ))}
              </section>
            )}
            {blueprints.length > 0 && (
              <section
                data-testid="dock-blueprints-section"
                className="space-y-1 rounded-lg border border-border/80 bg-muted/25 p-1.5"
              >
                <h3
                  className="px-1.5 text-[11px] font-semibold text-muted-foreground"
                  title={t('modules.actionsClickHint')}
                >
                  {t(creationModeOf(composition) === 'instrumental' ? 'modules.blueprintsInstrumental' : 'modules.blueprints')}
                </h3>
                <div className="space-y-0.5">
                  {blueprints.map(b => (
                    <button
                      key={b.id}
                      type="button"
                      data-testid={`btn-blueprint-${b.id}`}
                      title={`${pickLocalized(b.summary, locale)}\n${t('modules.actionsClickHint')}`}
                      onClick={() => onBlueprint(b)}
                      className={ACTION_ROW}
                    >
                      {b.icon ? (
                        <DawIcon name={b.icon} className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      ) : (
                        <LayoutTemplate className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      )}
                      <span className="min-w-0 flex-1">
                        <span className="block truncate">{pickLocalized(b.name, locale)}</span>
                        <span className="block truncate text-[11px] text-muted-foreground">
                          {t('recipe.sections', { count: b.stages.length })} · {b.recommended_duration}s
                        </span>
                      </span>
                      <span className={APPLY_PILL}>{t('modules.applyAction')}</span>
                    </button>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </div>

      {pendingAdd && (() => {
        const showStageTargets =
          showSections &&
          creationModeOf(composition) !== 'sfx' &&
          composition.stages.length > 0;
        const renderTargetRow = (
          key: string,
          targetLane: LaneId,
          label: string,
          rowTestId: string,
          opts?: { bold?: boolean; disabledStage?: boolean },
        ) => {
          const alreadyAdded = !canPlace(composition, pendingAdd.tpl, targetLane);
          return (
            <button
              key={key}
              type="button"
              data-testid={rowTestId}
              onClick={() => {
                const triggerEl = pendingAdd.trigger;
                onAddBlock(pendingAdd.tpl, targetLane);
                setPendingAdd(null);
                if (!alreadyAdded) {
                  window.requestAnimationFrame(() => triggerEl.focus());
                }
              }}
              className={cn(
                'flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                opts?.disabledStage && 'opacity-55',
              )}
            >
              <span
                className={cn(
                  'truncate text-popover-foreground',
                  opts?.bold && 'font-medium',
                  opts?.disabledStage && 'line-through',
                )}
              >
                {label}
              </span>
              {alreadyAdded ? (
                <Check className="h-3 w-3 shrink-0 text-foreground" aria-hidden="true" />
              ) : (
                <Plus className="h-3 w-3 shrink-0 text-muted-foreground" aria-hidden="true" />
              )}
            </button>
          );
        };
        return (
          <div
            ref={popupRef}
            id={popupId}
            role="dialog"
            aria-label={t('modules.addTo')}
            data-testid="dock-add-target-popover"
            style={{ left: popupPos.left, top: popupPos.top }}
            className="fixed z-50 w-52 max-w-[calc(100vw-1rem)] overflow-hidden rounded-lg border border-border bg-popover text-popover-foreground shadow-xl"
          >
            <div className="flex items-center gap-1.5 border-b border-border/80 px-2.5 py-2">
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: pendingAdd.tpl.accent || BLOCK_KIND_COLORS[pendingAdd.tpl.kind] }}
              />
              <span className="min-w-0 flex-1 truncate text-xs font-semibold text-foreground">
                {locale === 'zh-CN' ? pendingAdd.tpl.labelZh : pendingAdd.tpl.labelEn}
              </span>
            </div>
            <div className="max-h-60 space-y-0.5 overflow-y-auto p-1">
              <p className="px-2 py-1 text-[10px] font-medium text-muted-foreground">{t('modules.addTo')}</p>
              {renderTargetRow('global', 'global', t('pro.song'), 'dock-add-target-global', { bold: true })}
              {showStageTargets && <div className="my-1 border-t border-border/60" />}
              {showStageTargets &&
                composition.stages.map((s, idx) => {
                  const stageLane: LaneId = { stageId: s.id };
                  return renderTargetRow(
                    s.id,
                    stageLane,
                    laneName(composition, stageLane, locale, t),
                    `dock-add-target-stage-${idx}`,
                    { disabledStage: !s.enabled },
                  );
                })}
            </div>
          </div>
        );
      })()}
    </aside>
  );
}
