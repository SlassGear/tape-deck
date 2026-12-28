import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AudioLines,
  BookmarkPlus,
  ChevronDown,
  Eraser,
  LayoutList,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Redo2,
  Settings,
  SlidersHorizontal,
  Sparkles,
  TriangleAlert,
  Undo2,
} from 'lucide-react';
import { Button, InfoPopover, Menu, SegmentedTabs, cn } from '../components/ui';
import { getDroppedAudioFilePath, hasDraggedAudioFiles, readDroppedTextFile } from '../dndUtils';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import {
  applyBlueprintToComposition,
  applyMacroToComposition,
  applyStarterCombo,
  mergePresetIntoComposition,
} from '../modularUtils';
import type {
  AppState,
  CreationMode,
  JobRecord,
  Locale,
  ModularComposition,
  MusicianCompiledResult,
  MusicianPreset,
  PlayableItem,
} from '../types';
import {
  KEY_OPTIONS,
  addBlock,
  applyScore,
  canPlace,
  clearStyle,
  creationModeOf,
  hasContent,
  hasStyle,
  importLyrics,
  insertStage,
  laneBlocks,
  makeBlock,
  newStage,
  normalizeComposition,
  removeStage,
  sameBlock,
  setLyrics,
  switchCreationMode,
  type LaneId,
  type NewBlockTemplate,
} from './compositionOps';
import { GenerateBar } from './GenerateBar';
import { compileComposition } from './generate';
import { Inspector, NumberInput, type DrawerTab, type InspectorField } from './Inspector';
import { ModuleLibrary, type LibraryTab } from './ModuleLibrary';
import {
  SONG,
  laneOfSelection,
  nextSectionTag,
  sectionLabel,
  useStudioDrag,
  validSelection,
  type Selection,
  type Translate,
} from './musicianModel';
import { LYRICS_TEMPLATES, SURPRISE_PROMPTS } from './quickContent';
import { isAdvisoryStructureHealth, keyLabel, visibleStructureHealth } from './recipeInfo';
import { SavePresetDialog, type CustomPresetData } from './SavePresetDialog';
import { changedSettings, settingsBaseline } from './settingsMeta';
import { TemplateBrowserModal } from './TemplateBrowserModal';
import { Timeline } from './Timeline';
import type { SetComposition } from './useCompositionHistory';

export interface MusicianViewProps {
  state: AppState;
  locale: Locale;
  t: Translate;
  composition: ModularComposition;
  setComposition: SetComposition;
  undo: () => void;
  redo: () => void;
  canUndo: boolean;
  canRedo: boolean;
  job?: JobRecord;
  blocked: string | null;
  submitting: boolean;
  playingId: string | null;
  referenceSlot?: React.ReactNode;
  takes: React.ReactNode;
  /** The melody score was just filled in: show it, then tell with onScoreShown. */
  showScore: boolean;
  onScoreShown: () => void;
  onPlayItem: (item: PlayableItem, queue: PlayableItem[]) => void;
  onLoadPreset: (preset: MusicianPreset) => void;
  /** Start over from a complete composition; the reference audio no longer applies. */
  onLoadComposition: (composition: ModularComposition, name: string) => void;
  onGenerate: () => void;
  onSavePreset: (data: CustomPresetData) => Promise<void>;
  onDeletePreset: (id: string) => Promise<void>;
  onOpenSettings: () => void;
  onChooseReference: () => void;
  onReferenceAudio: (audioPath: string) => void;
  onOpenScore: () => void;
  onReplaced: (message: string) => void;
  onNotice: (message: string) => void;
  onError: (message: string) => void;
}

interface AbcSkeletonResult {
  score_abc: string;
  bpm: number;
  keyscale: string;
  abc_key: string;
  timesignature: number;
  total_bars: number;
  estimated_seconds: number;
  mode_flavor: string;
  sections: Array<{
    stage_tag: string;
    abc_marker: string;
    start_bar: number;
    bar_count: number;
    start_seconds: number;
    end_seconds: number;
  }>;
}

const WIDE = '(min-width: 1200px)';
/** Below this the right drawer overlays the canvas instead of docking beside it. */
const ROOMY = '(min-width: 900px)';
const SPEC_PILL =
  'rounded-md border border-input bg-background px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground hover:text-foreground aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-medium aria-pressed:text-selected-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';
const SPEC_INPUT =
  'h-7 rounded-md border border-input bg-background px-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring';

function useMedia(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const media = window.matchMedia(query);
    const follow = () => setMatches(media.matches);
    media.addEventListener('change', follow);
    return () => media.removeEventListener('change', follow);
  }, [query]);
  return matches;
}

export function MusicianView({
  state,
  locale,
  t,
  composition,
  setComposition,
  undo,
  redo,
  canUndo,
  canRedo,
  job,
  blocked,
  submitting,
  playingId,
  referenceSlot,
  takes,
  showScore,
  onScoreShown,
  onPlayItem,
  onLoadPreset,
  onLoadComposition,
  onGenerate,
  onSavePreset,
  onDeletePreset,
  onOpenSettings,
  onChooseReference,
  onReferenceAudio,
  onOpenScore,
  onReplaced,
  onNotice,
  onError,
}: MusicianViewProps): React.ReactElement {
  const catalog = state.musician;
  const [chosen, setSelection] = useState<Selection>(SONG);
  const selection = validSelection(composition, chosen);
  const wide = useMedia(WIDE);
  const roomy = useMedia(ROOMY);
  const [libraryOpen, setLibraryOpen] = useState(wide);
  const [libraryTab, setLibraryTab] = useState<LibraryTab>('sound');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState<DrawerTab>('properties');
  const [templateModalOpen, setTemplateModalOpen] = useState(false);
  const [stagesRevealed, setStagesRevealed] = useState(false);
  const [request, setRequest] = useState<{ field: InspectorField } | null>(null);
  const [saving, setSaving] = useState(false);
  const [generatingSkeleton, setGeneratingSkeleton] = useState(false);
  const [compiled, setCompiled] = useState<MusicianCompiledResult | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const prevJobIdRef = useRef<string | undefined>(job?.id);
  const compositionRef = useRef(composition);
  compositionRef.current = composition;
  const skeletonAutoEnabledAbcRef = useRef(false);
  const drag = useStudioDrag();

  useEffect(() => setLibraryOpen(wide), [wide]);

  useEffect(() => {
    if (!drawerOpen) setRequest(null);
  }, [drawerOpen]);

  // Preview and warnings; the request itself is compiled again when it is sent.
  useEffect(() => {
    let alive = true;
    const timer = setTimeout(() => {
      compileComposition(composition)
        .then(res => {
          if (alive) setCompiled(res);
        })
        .catch(() => {});
    }, 75);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [composition]);

  useEffect(() => {
    if (!(composition.score || '').trim()) {
      skeletonAutoEnabledAbcRef.current = false;
    }
  }, [composition.score]);

  useEffect(() => {
    if (!showScore) return;
    focusField('score');
    onScoreShown();
  }, [showScore]);

  useEffect(() => {
    const prevId = prevJobIdRef.current;
    prevJobIdRef.current = job?.id;
    if (job?.id && job.id !== prevId) {
      setRequest(null);
      setDrawerTab('takes');
      setDrawerOpen(true);
    }
  }, [job?.id]);

  const mode = creationModeOf(composition);
  const sfx = mode === 'sfx';
  const hasLockedScore = Boolean((composition.score || '').trim());
  const needsDraftLyrics =
    mode === 'instrumental' &&
    !hasLockedScore &&
    composition.instrumentalStrategy === 'vocal-score-transfer' &&
    !(composition.draftLyrics || '').trim();
  const baseline = useMemo(
    () => settingsBaseline(composition, catalog, locale),
    [composition.basePresetId, mode, catalog, locale],
  );
  const hissyReady = Boolean(state.engine_capabilities?.hissyfilter_ready);
  const changed = changedSettings(composition, baseline, hissyReady);
  const warningsList = compiled?.warnings || [];
  const health = visibleStructureHealth(composition, compiled?.structure_health);
  const warningsCount = warningsList.length + (health && !isAdvisoryStructureHealth(health) ? 1 : 0);
  const blueprint = health && catalog?.blueprints?.find(b => b.id === health.suggested_blueprint_id);
  const lane = laneOfSelection(composition, selection);
  const { item } = drag;

  const activePreset = useMemo(
    () => catalog?.presets.find(p => p.id === composition.basePresetId) || null,
    [catalog?.presets, composition.basePresetId],
  );
  const patchLabel = activePreset
    ? pickLocalized(activePreset.name, locale)
    : composition.name.trim() || t('templates.pickStarter');
  const durations: Array<number | null> = sfx ? [1.5, 2, 3, 4, 6, 8] : [null, 30, 60, 90, 120, 180, 300];
  const empty = !hasContent(composition);
  const showSections = !empty || mode === 'vocal' || stagesRevealed || hasLockedScore;
  const takesCount = state.tracks.length;

  const edit = (patch: Partial<ModularComposition>) => setComposition(prev => ({ ...prev, ...patch }));

  function focusField(field: InspectorField) {
    if (field === 'freePrompt') {
      const el = rootRef.current?.querySelector<HTMLTextAreaElement>('[data-testid="input-prompt"]');
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el?.focus();
      return;
    }
    if (field === 'warnings') {
      const el = rootRef.current?.querySelector<HTMLElement>('[data-field="warnings"]');
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el?.focus();
      return;
    }
    if (field === 'bpm' || field === 'keyscale' || field === 'timesignature' || field === 'duration') {
      const el = rootRef.current?.querySelector<HTMLElement>(`[data-field="${field}"]`);
      el?.scrollIntoView({ block: 'nearest' });
      const input = el?.matches('input, select, button')
        ? el
        : el?.querySelector<HTMLElement>('input, select, button');
      input?.focus();
      return;
    }
    setDrawerTab('output');
    setDrawerOpen(true);
    setRequest({ field });
  }

  function toggleDrawerTab(nextTab: DrawerTab) {
    setRequest(null);
    if (drawerOpen && drawerTab === nextTab) {
      setDrawerOpen(false);
    } else {
      setDrawerTab(nextTab);
      setDrawerOpen(true);
    }
  }

  /** A click on a module that is already there selects & inspects it instead. */
  function addModuleToLane(tpl: NewBlockTemplate, targetLane: LaneId) {
    if (canPlace(composition, tpl, targetLane)) {
      const block = makeBlock(tpl);
      setComposition(prev => addBlock(prev, block, targetLane));
      return;
    }
    const existing = laneBlocks(composition, targetLane).find(b => sameBlock(b, tpl));
    if (existing) {
      setRequest(null);
      setSelection({ type: 'block', uid: existing.uid });
      setDrawerTab('properties');
      setDrawerOpen(true);
    }
  }

  /** After the section being edited, or at the end. */
  function addSection(tag: string) {
    const stage = newStage(nextSectionTag(composition, tag));
    const at = lane === 'global' ? -1 : composition.stages.findIndex(s => s.id === lane.stageId);
    setComposition(prev => insertStage(prev, stage, at < 0 ? undefined : at + 1));
    setStagesRevealed(true);
    setSelection({ type: 'stage', id: stage.id });
    setDrawerTab('properties');
    setDrawerOpen(true);
  }

  function dropStage(id: string) {
    const stage = composition.stages.find(s => s.id === id);
    if (!stage || composition.stages.length < 2) return;
    setComposition(prev => removeStage(prev, id));
    onReplaced(t('pro.sectionRemoved', { name: sectionLabel(stage.tag, locale) }));
  }

  function handleSurprise() {
    const pool = SURPRISE_PROMPTS[mode][locale];
    if (!pool.length) return;
    const current = composition.freePrompt.trim();
    const candidates = pool.filter(p => p !== current);
    const list = candidates.length > 0 ? candidates : pool;
    const picked = list[Math.floor(Math.random() * list.length)];
    setComposition(prev => ({ ...prev, freePrompt: picked }), { merge: false });
  }

  async function handleGenerateSkeleton() {
    if (generatingSkeleton || creationModeOf(composition) === 'sfx') return;
    setGeneratingSkeleton(true);
    try {
      const res = await window.aceStudio.call<AbcSkeletonResult>('musician.generateAbcSkeleton', {
        composition,
      });
      const scoreAbc = (res?.score_abc || '').trim();
      if (!scoreAbc) {
        onError(t('timeline.skeletonEmptyError'));
        return;
      }
      if (creationModeOf(compositionRef.current) === 'sfx') return;
      skeletonAutoEnabledAbcRef.current = !compositionRef.current.abc;
      setComposition(
        prev => {
          if (creationModeOf(prev) === 'sfx') return prev;
          return {
            ...prev,
            score: scoreAbc,
            abc: true,
            scoreSemitones: 0,
            scoreOctaves: 0,
          };
        },
        { merge: false },
      );
      onReplaced(t('timeline.skeletonGenerated'));
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      onError(t('timeline.skeletonFailed', { error: msg }));
    } finally {
      setGeneratingSkeleton(false);
    }
  }

  function handleClearLockedScore() {
    if (!(composition.score || '').trim()) return;
    const restoreAbcOff = skeletonAutoEnabledAbcRef.current;
    skeletonAutoEnabledAbcRef.current = false;
    setComposition(
      prev => ({
        ...prev,
        score: '',
        ...(restoreAbcOff ? { abc: false } : {}),
      }),
      { merge: false },
    );
    onReplaced(t('timeline.scoreLockCleared'));
  }

  function mixPreset(preset: MusicianPreset) {
    setComposition(prev => mergePresetIntoComposition(prev, preset, catalog, locale));
    onReplaced(t('pro.mixed', { name: pickLocalized(preset.name, locale) }));
  }

  async function dropFiles(e: React.DragEvent) {
    // The browser empties dataTransfer after this event: read the path before the first await.
    const audioPath = getDroppedAudioFilePath(e);
    if (audioPath) {
      onReferenceAudio(audioPath);
      return;
    }
    const file = await readDroppedTextFile(e, ['.abc', '.txt', '.lrc']);
    if (!file?.text.trim()) {
      onNotice(t('pro.drop.unsupported'));
      return;
    }
    if (file.ext === '.abc') {
      setComposition(prev => applyScore(prev, file.text, locale));
      focusField('score');
      onReplaced(t('pro.scoreImported', { name: file.name }));
    } else {
      setComposition(prev => importLyrics(prev, file, locale));
      onReplaced(t('simple.dropLyricsToast', { name: file.name }));
    }
  }

  const emptyStartsStrip = empty ? (
    <div
      data-testid="musician-starts"
      className="flex flex-wrap items-center gap-1.5 rounded-lg border border-border/80 bg-muted/30 px-3 py-1.5"
    >
      <span className="text-[11px] font-medium text-muted-foreground">
        {t('musician.emptyQuickStart')}
      </span>
      <Button
        variant="outline"
        size="xs"
        data-testid="start-preset"
        title={t('pro.start.presetHint')}
        onClick={() => setTemplateModalOpen(true)}
      >
        <SlidersHorizontal className="h-3 w-3 text-muted-foreground" />
        <span>{t('pro.start.preset')}</span>
      </Button>
      <Button
        variant="outline"
        size="xs"
        data-testid="start-audio"
        title={t('pro.start.audioHint')}
        onClick={onChooseReference}
      >
        <AudioLines className="h-3 w-3 text-muted-foreground" />
        <span>{t('pro.start.audio')}</span>
      </Button>
      {!stagesRevealed && mode !== 'vocal' && (
        <Button
          variant="outline"
          size="xs"
          data-testid="btn-reveal-stages"
          onClick={() => setStagesRevealed(true)}
        >
          <LayoutList className="h-3 w-3 text-muted-foreground" />
          <span>{t('timeline.revealStages')}</span>
        </Button>
      )}
    </div>
  ) : null;

  return (
    <div
      ref={rootRef}
      data-testid="studio-view"
      className="relative flex min-h-0 flex-1 flex-col overflow-hidden"
      onDragOver={e => {
        if (!hasDraggedAudioFiles(e)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = 'copy';
        drag.enterFiles();
      }}
      onDragLeave={e => {
        if (item?.kind === 'files' && !e.currentTarget.contains(e.relatedTarget as Node | null)) drag.end();
      }}
      onDrop={e => {
        if (!e.dataTransfer.files.length) return;
        e.preventDefault();
        void dropFiles(e);
      }}
    >
      <div className="relative flex min-h-0 flex-1">
        {libraryOpen && catalog && (
          <ModuleLibrary
            catalog={catalog}
            composition={composition}
            locale={locale}
            t={t}
            tab={libraryTab}
            onTab={setLibraryTab}
            lane={lane}
            onLane={next => setSelection(next === 'global' ? SONG : { type: 'stage', id: next.stageId })}
            drag={drag}
            onAddBlock={tpl => addModuleToLane(tpl, lane)}
            onAddSection={addSection}
            onMacro={macro => {
              setComposition(prev => applyMacroToComposition(prev, macro, catalog));
              onReplaced(t('pro.macroApplied', { name: pickLocalized(macro.name, locale) }));
            }}
            onBlueprint={blueprintItem => {
              setComposition(prev => applyBlueprintToComposition(prev, blueprintItem));
              setStagesRevealed(true);
              onReplaced(t('pro.blueprintApplied', { name: pickLocalized(blueprintItem.name, locale) }));
            }}
          />
        )}

        <div className="relative flex min-w-0 flex-1 flex-col">
          {/* Top DAW Control & Spec Bar */}
          <div className="shrink-0 space-y-2 border-b border-border bg-card/70 px-4 py-2">
            {/* Row 1: Dock toggle + Creation Mode + Patch selector + Undo/Redo/Drawer/More */}
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="outline"
                size="xs"
                data-testid="btn-toggle-dock"
                aria-expanded={libraryOpen}
                onClick={() => setLibraryOpen(open => !open)}
              >
                {libraryOpen ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
                <span>{t('modules.title')}</span>
              </Button>

              <SegmentedTabs<CreationMode>
                value={mode}
                onValueChange={next => {
                  const loses = hasStyle(composition) && (next === 'sfx' || sfx);
                  setComposition(prev => switchCreationMode(prev, next, locale));
                  if (loses) onReplaced(t('quick.typeCleared'));
                }}
                items={(['instrumental', 'vocal', 'sfx'] as const).map(value => ({
                  value,
                  label: t(`recipe.mode.${value}`),
                  testId: `btn-mode-${value}`,
                }))}
              />

              <button
                type="button"
                data-testid="btn-open-template-browser"
                title={t('templates.changePatch')}
                onClick={() => setTemplateModalOpen(true)}
                className="inline-flex h-7 max-w-[240px] items-center gap-1.5 rounded-md border border-border bg-background px-2.5 text-xs font-medium text-foreground transition-colors hover:border-foreground/30 hover:bg-accent cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {activePreset ? (
                  <span
                    className="flex h-4 w-4 shrink-0 items-center justify-center rounded text-white"
                    style={{ backgroundColor: activePreset.accent }}
                  >
                    <DawIcon name={activePreset.icon} className="h-2.5 w-2.5" />
                  </span>
                ) : (
                  <Sparkles className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                )}
                <span className="min-w-0 flex-1 truncate">{patchLabel}</span>
                <ChevronDown className="h-3 w-3 shrink-0 text-muted-foreground" />
              </button>

              <div className="ml-auto flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-7 w-7"
                  data-testid="btn-undo"
                  aria-label={t('notice.undo')}
                  title={`${t('notice.undo')} (Ctrl+Z)`}
                  disabled={!canUndo}
                  onClick={undo}
                >
                  <Undo2 className="h-3.5 w-3.5" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-7 w-7"
                  data-testid="btn-redo"
                  aria-label={t('pro.redo')}
                  title={`${t('pro.redo')} (Ctrl+Shift+Z)`}
                  disabled={!canRedo}
                  onClick={redo}
                >
                  <Redo2 className="h-3.5 w-3.5" />
                </Button>
                <Button
                  variant={drawerOpen ? 'secondary' : 'outline'}
                  size="xs"
                  data-testid="btn-toggle-inspector"
                  aria-expanded={drawerOpen}
                  onClick={() => setDrawerOpen(open => !open)}
                >
                  {drawerOpen ? <PanelRightClose className="h-3.5 w-3.5" /> : <PanelRightOpen className="h-3.5 w-3.5" />}
                  <span>{t('pro.inspector')}</span>
                </Button>
                <Menu
                  label={t('takes.more')}
                  testId="btn-studio-more"
                  items={[
                    {
                      id: 'save',
                      label: t('modular.savePreset'),
                      icon: <BookmarkPlus className="h-3.5 w-3.5" />,
                      testId: 'btn-save-custom-preset',
                      onSelect: () => setSaving(true),
                    },
                    {
                      id: 'audio',
                      label: t('quick.fromAudio'),
                      icon: <AudioLines className="h-3.5 w-3.5" />,
                      testId: 'btn-pro-reverse-audio',
                      onSelect: onChooseReference,
                    },
                    {
                      id: 'clear',
                      label: t('pro.clear'),
                      hint: t('pro.clearHint'),
                      icon: <Eraser className="h-3.5 w-3.5" />,
                      testId: 'btn-clear-blocks',
                      onSelect: () => {
                        setComposition(clearStyle);
                        onReplaced(t('quick.styleCleared'));
                      },
                    },
                  ]}
                >
                  <MoreHorizontal className="h-4 w-4" />
                </Menu>
              </div>
            </div>

            {/* Row 2: Compact Traditional DAW Spec Bar */}
            <div
              data-testid="daw-spec-bar"
              className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs"
            >
              {!sfx && (
                <>
                  <label className="inline-flex shrink-0 items-center gap-1.5" data-field="bpm">
                    <span className="shrink-0 whitespace-nowrap text-[11px] font-medium text-muted-foreground">{t('recipe.bpm')}</span>
                    <NumberInput
                      id="song-bpm"
                      data-testid="input-bpm"
                      aria-label={t('recipe.bpm')}
                      min={40}
                      max={220}
                      value={composition.bpm}
                      onChange={bpm => edit({ bpm })}
                      placeholder={t('recipe.auto')}
                      className="h-7 w-16 shrink-0 px-1.5 text-center"
                    />
                  </label>

                  <label className="inline-flex shrink-0 items-center gap-1.5" data-field="keyscale">
                    <span className="shrink-0 whitespace-nowrap text-[11px] font-medium text-muted-foreground">{t('recipe.key')}</span>
                    <select
                      id="song-key"
                      data-testid="select-key"
                      aria-label={t('recipe.key')}
                      value={composition.keyscale}
                      onChange={e => edit({ keyscale: e.target.value })}
                      className={cn(SPEC_INPUT, 'max-w-[136px]')}
                    >
                      {KEY_OPTIONS.map(k => (
                        <option key={k || 'auto'} value={k}>
                          {keyLabel(k, locale, t)}
                        </option>
                      ))}
                    </select>
                  </label>

                  <div
                    className="inline-flex shrink-0 items-center gap-1"
                    data-field="timesignature"
                    role="group"
                    aria-label={t('recipe.meter')}
                  >
                    <span className="mr-0.5 shrink-0 whitespace-nowrap text-[11px] font-medium text-muted-foreground">{t('recipe.meter')}</span>
                    {[4, 3, 6].map(m => (
                      <button
                        key={m}
                        type="button"
                        data-testid={`btn-meter-${m}`}
                        aria-pressed={composition.timesignature === m}
                        onClick={() => edit({ timesignature: m })}
                        className={SPEC_PILL}
                      >
                        {m === 6 ? '6/8' : `${m}/4`}
                      </button>
                    ))}
                  </div>
                </>
              )}

              <div className="inline-flex flex-wrap items-center gap-1" data-field="duration">
                <span className="mr-0.5 shrink-0 whitespace-nowrap text-[11px] font-medium text-muted-foreground">{t('recipe.duration')}</span>
                {durations.map(sec => (
                  <button
                    key={String(sec)}
                    type="button"
                    data-testid={`btn-${sfx ? 'sfx-' : ''}dur-${sec === null ? 'auto' : String(sec).replace('.', '_')}`}
                    aria-pressed={composition.duration === sec}
                    onClick={() => edit({ duration: sec })}
                    className={SPEC_PILL}
                  >
                    {sec === null ? t('recipe.auto') : `${sec}s`}
                  </button>
                ))}
                <NumberInput
                  id="song-duration"
                  data-testid="input-duration"
                  aria-label={t('recipe.duration')}
                  min={sfx ? 1 : 10}
                  max={sfx ? 10 : 600}
                  step={sfx ? 0.5 : 1}
                  value={composition.duration}
                  onChange={duration => {
                    if (duration !== null || !sfx) edit({ duration });
                  }}
                  placeholder={t('recipe.auto')}
                  className="ml-0.5 h-7 w-16 shrink-0 px-1.5 text-center"
                />
                <span className="shrink-0 whitespace-nowrap text-[11px] text-muted-foreground">{t('pro.seconds')}</span>
                {composition.duration === null && !sfx && (
                  <InfoPopover label={t('info.helpLabel')} align="right">
                    {t('studio.durationAutoHint')}
                  </InfoPopover>
                )}
              </div>
            </div>

            {/* Row 3a: Vocal Strip (only in vocal mode) */}
            {mode === 'vocal' && (
              <div
                data-testid="daw-vocal-strip"
                className="flex flex-wrap items-center gap-2 border-t border-border/60 pt-2 text-xs"
              >
                <span className="text-[11px] font-semibold text-muted-foreground">{t('pro.vocalStrip')}</span>
                <select
                  id="song-language"
                  data-testid="select-vocal-language"
                  aria-label={t('simple.lyricsLang')}
                  value={composition.language}
                  onChange={e => edit({ language: e.target.value })}
                  className={SPEC_INPUT}
                >
                  <option value="">{t('recipe.auto')}</option>
                  <option value="zh">中文</option>
                  <option value="en">English</option>
                  <option value="ja">日本語</option>
                  <option value="ko">한국어</option>
                </select>
                <input
                  id="song-vocal"
                  data-testid="input-vocal-style"
                  aria-label={t('musician.vocalStyle')}
                  value={composition.vocalStyle}
                  onChange={e => edit({ vocalStyle: e.target.value })}
                  placeholder={t('pro.vocalPlaceholder')}
                  className={cn(SPEC_INPUT, 'min-w-[160px] flex-1 max-w-xs')}
                />
                <div className="flex items-center gap-1">
                  {(['zh', 'en', 'ja'] as const).map(lang => (
                    <Button
                      key={lang}
                      variant="outline"
                      size="xs"
                      data-testid={`btn-skeleton-${lang}`}
                      onClick={() => {
                        const had = composition.stages.some(s => s.lyrics.trim());
                        setComposition(prev => ({
                          ...setLyrics(prev, LYRICS_TEMPLATES[lang]),
                          language: lang,
                          duration: prev.duration === null ? null : Math.max(prev.duration, 120),
                        }));
                        if (had) onReplaced(t('quick.lyricsReplaced'));
                      }}
                    >
                      {{ zh: '中文', en: 'English', ja: '日本語' }[lang]}
                    </Button>
                  ))}
                  <InfoPopover label={t('info.helpLabel')} align="right">
                    {t('pro.lyricsWhere')}
                  </InfoPopover>
                </div>
              </div>
            )}

            {/* Row 3b: Contextual Health / Warning Strip (0px when healthy) */}
            {(warningsList.length > 0 || health) && (
              <div className="space-y-1.5 border-t border-border/60 pt-2">
                {warningsList.length > 0 && (
                  <ul
                    data-field="warnings"
                    data-testid="warning-list"
                    tabIndex={-1}
                    className="space-y-1 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground outline-none"
                  >
                    {warningsList.map((w, i) => (
                      <li key={i} className="flex gap-1.5">
                        <TriangleAlert className="mt-0.5 h-3 w-3 shrink-0" />
                        <span>{w[locale]}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {health && (() => {
                  const isAdvisory = isAdvisoryStructureHealth(health);
                  const isTransfer =
                    mode === 'instrumental' && composition.instrumentalStrategy === 'vocal-score-transfer';
                  return (
                    <div
                      data-testid="structure-health-bar"
                      data-severity={isAdvisory ? 'advisory' : 'warning'}
                      data-field={!isAdvisory && warningsList.length === 0 ? 'warnings' : undefined}
                      tabIndex={-1}
                      className={cn(
                        'flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs outline-none',
                        isAdvisory
                          ? 'border-border bg-muted/50 text-foreground'
                          : 'border-warning/35 bg-warning/10 text-warning-foreground',
                      )}
                    >
                      <div className="min-w-0 flex-1 space-y-0.5">
                        {isAdvisory && (
                          <p className="font-medium text-foreground">{t('structure.advisoryTitle')}</p>
                        )}
                        <p>{health[locale]}</p>
                      </div>
                      <div className="flex shrink-0 flex-wrap gap-1.5">
                        {blueprint && !hasLockedScore && !isTransfer && (
                          <Button
                            variant="outline"
                            size="xs"
                            data-testid="btn-apply-suggested-blueprint"
                            onClick={() => {
                              setComposition(prev => applyBlueprintToComposition(prev, blueprint));
                              setStagesRevealed(true);
                              onReplaced(t('pro.blueprintApplied', { name: blueprint.name[locale] }));
                            }}
                          >
                            {t('studio.applyBlueprint')}
                          </Button>
                        )}
                        <Button
                          variant="outline"
                          size="xs"
                          data-testid="btn-sync-recommended-duration"
                          onClick={() => edit({ duration: health.recommended_duration })}
                        >
                          {t('studio.syncRecDuration', { sec: health.recommended_duration })}
                        </Button>
                      </div>
                    </div>
                  );
                })()}
              </div>
            )}
          </div>

          {/* Central Scrollable Full-Width Rack */}
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-3">
            {!state.setup.ready_to_generate && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground">
                <span>{t('quick.engineOff')}</span>
                <Button variant="outline" size="xs" onClick={onOpenSettings}>
                  <Settings className="h-3 w-3" />
                  <span>{t('simple.openSettings')}</span>
                </Button>
              </div>
            )}
            {referenceSlot}
            <Timeline
              composition={composition}
              setComposition={setComposition}
              catalog={catalog}
              locale={locale}
              t={t}
              selection={selection}
              onSelect={next => {
                setSelection(next);
                if (next.type !== 'song') {
                  setRequest(null);
                  setDrawerTab('properties');
                  setDrawerOpen(true);
                }
              }}
              drag={drag}
              showSections={showSections}
              onAddBlock={addModuleToLane}
              onRemoveStage={dropStage}
              onSurprise={handleSurprise}
              afterSongSlot={emptyStartsStrip}
              arrangementArc={compiled?.arrangement_arc?.active}
              draftLyricsTemplates={catalog?.draft_lyrics_templates}
              onOpenScore={onOpenScore}
              onClearLockedScore={handleClearLockedScore}
              onReplaced={onReplaced}
              onNotice={onNotice}
            />
          </div>
        </div>

        {/* On-Demand 3-Tab Right Drawer */}
        {drawerOpen && (
          <Inspector
            composition={composition}
            setComposition={setComposition}
            catalog={catalog}
            engineCapabilities={state.engine_capabilities}
            compiled={compiled}
            locale={locale}
            t={t}
            selection={selection}
            onSelect={setSelection}
            baseline={baseline}
            changed={changed}
            request={request}
            onRequestHandled={() => setRequest(null)}
            activeTab={drawerTab}
            onTabChange={next => {
              if (next !== 'output') setRequest(null);
              setDrawerTab(next);
            }}
            takes={takes}
            takesCount={takesCount}
            hasActiveJob={Boolean(job)}
            overlay={!roomy}
            onRemoveStage={dropStage}
            onOpenScore={onOpenScore}
            onGenerateSkeleton={() => void handleGenerateSkeleton()}
            generatingSkeleton={generatingSkeleton}
            onNotice={onNotice}
            onClose={() => setDrawerOpen(false)}
          />
        )}
      </div>

      <GenerateBar
        composition={composition}
        setComposition={setComposition}
        t={t}
        changed={changed.length}
        warnings={warningsCount}
        takesCount={takesCount}
        submitting={submitting}
        queueing={Boolean(job)}
        activeDrawerTab={drawerOpen ? drawerTab : null}
        blocked={
          hasContent(composition)
            ? needsDraftLyrics
              ? t('timeline.draftLyricsRequired')
              : blocked
            : t('quick.generateEmpty')
        }
        onOpenOutput={() => toggleDrawerTab('output')}
        onOpenChanged={() => focusField('changed')}
        onOpenTakes={() => toggleDrawerTab('takes')}
        onOpenScore={onOpenScore}
        onDropScore={handleClearLockedScore}
        onShowWarnings={() => focusField('warnings')}
        onGenerate={() => {
          if (!hasContent(composition)) {
            focusField('freePrompt');
            onNotice(t('quick.generateEmpty'));
          } else if (needsDraftLyrics) {
            const el = rootRef.current?.querySelector<HTMLTextAreaElement>('[data-testid="input-draft-lyrics"]');
            el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
            el?.focus();
            onNotice(t('timeline.draftLyricsRequired'));
          } else {
            if (!blocked) {
              setRequest(null);
              setDrawerTab('takes');
              setDrawerOpen(true);
            }
            onGenerate();
          }
        }}
      />

      {item?.kind === 'files' && (
        <div
          data-testid="drop-files"
          className="pointer-events-none absolute inset-2 z-40 flex flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-primary bg-background/90 text-center"
        >
          {['audio', 'score', 'lyrics'].map(kind => (
            <p key={kind} className="text-sm">
              {t(`pro.drop.${kind}`)}
            </p>
          ))}
        </div>
      )}

      {saving && (
        <SavePresetDialog composition={composition} t={t} onSave={onSavePreset} onClose={() => setSaving(false)} />
      )}

      <TemplateBrowserModal
        open={templateModalOpen}
        mode="musician"
        catalog={catalog}
        locale={locale}
        t={t}
        selectedId={composition.basePresetId}
        playingId={playingId}
        onClose={() => setTemplateModalOpen(false)}
        onRestoreFocus={() => {
          rootRef.current?.querySelector<HTMLElement>('[data-testid="btn-open-template-browser"]')?.focus();
        }}
        onSelectPreset={onLoadPreset}
        onMixPreset={mixPreset}
        onSelectCustom={preset => onLoadComposition(normalizeComposition(preset.composition), preset.name)}
        onDeleteCustom={id => void onDeletePreset(id)}
        onSelectCombo={combo => {
          const next = catalog && applyStarterCombo(combo, catalog, locale);
          if (next) onLoadComposition({ ...next, seed: '' }, pickLocalized(combo.name, locale));
        }}
        onPlay={onPlayItem}
      />
    </div>
  );
}
