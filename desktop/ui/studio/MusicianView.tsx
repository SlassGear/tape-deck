import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AudioLines,
  BookmarkPlus,
  Eraser,
  LayoutList,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Redo2,
  Settings,
  TriangleAlert,
  Undo2,
} from 'lucide-react';
import { Button, Menu, cn } from '../components/ui';
import { getDroppedAudioFilePath, hasDraggedAudioFiles, readDroppedTextFile } from '../dndUtils';
import { pickLocalized } from '../i18n';
import {
  applyBlueprintToComposition,
  applyMacroToComposition,
  applyStarterCombo,
  formatSelectedPresetId,
  mergePresetIntoComposition,
} from '../modularUtils';
import type {
  AppState,
  JobRecord,
  LibraryEntry,
  Locale,
  ModularComposition,
  MusicianCompiledResult,
  MusicianPreset,
  PlayableItem,
} from '../types';
import {
  addBlock,
  applyScore,
  canPlace,
  clearStyle,
  creationModeOf,
  hasContent,
  importLyrics,
  insertStage,
  laneBlocks,
  makeBlock,
  newStage,
  normalizeComposition,
  removeStage,
  sameBlock,
  type LaneId,
  type NewBlockTemplate,
} from './compositionOps';
import { ComposerBox } from './ComposerBox';
import { DurationFormDialog } from './DurationFormDialog';
import { compileComposition } from './generate';
import { Inspector, type DrawerTab, type InspectorField } from './Inspector';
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
import { SURPRISE_PROMPTS } from './quickContent';
import {
  findDurationFormSuggestion,
  isAdvisoryStructureHealth,
  visibleStructureHealth,
  type DurationFormSuggestion,
} from './recipeInfo';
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
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  referenceSlot?: React.ReactNode;
  takes: React.ReactNode;
  /** The melody score was just filled in: show it, then tell with onScoreShown. */
  showScore: boolean;
  onScoreShown: () => void;
  onPlayPreset: (preset: MusicianPreset) => void;
  onPlayEntry: (entry: LibraryEntry, seekSeconds?: number) => void;
  onDownloadPreset?: (preset: MusicianPreset) => void;
  onDownloadEntry?: (entry: LibraryEntry) => void;
  onRefreshLibrary?: () => void;
  onLoadPreset: (preset: MusicianPreset) => void;
  onApplyEntry: (entry: LibraryEntry) => void;
  onUseAsStyleRef?: (entry: LibraryEntry) => void;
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
  onStudioStatusChange?: (meta: {
    warningsCount: number;
    onOpenWarnings?: () => void;
    onOpenOutput?: () => void;
  }) => void;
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

/** Below this the right drawer overlays the canvas instead of docking beside it. */
const ROOMY = '(min-width: 900px)';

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
  currentPlayable,
  playing,
  currentTime = 0,
  playerDuration = 0,
  loop = false,
  onToggleLoop,
  referenceSlot,
  takes,
  showScore,
  onScoreShown,
  onPlayPreset,
  onPlayEntry,
  onDownloadPreset,
  onDownloadEntry,
  onRefreshLibrary,
  onLoadPreset,
  onApplyEntry,
  onUseAsStyleRef,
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
  onStudioStatusChange,
}: MusicianViewProps): React.ReactElement {
  const catalog = state.musician;
  const playingId = playing ? currentPlayable?.id || null : null;
  const [chosen, setSelection] = useState<Selection>(SONG);
  const selection = validSelection(composition, chosen);
  const roomy = useMedia(ROOMY);
  const [libraryOpen, setLibraryOpen] = useState(() => window.matchMedia(ROOMY).matches);
  const [libraryTab, setLibraryTab] = useState<LibraryTab>('sound');
  const [drawerOpen, setDrawerOpen] = useState(() => window.matchMedia(ROOMY).matches);
  const [drawerTab, setDrawerTab] = useState<DrawerTab>('takes');
  const [templateModalOpen, setTemplateModalOpen] = useState(false);
  const [stagesRevealed, setStagesRevealed] = useState(false);
  const [pendingDurationForm, setPendingDurationForm] = useState<DurationFormSuggestion | null>(null);
  const [request, setRequest] = useState<{ field: InspectorField } | null>(null);
  const [saving, setSaving] = useState(false);
  const [generatingSkeleton, setGeneratingSkeleton] = useState(false);
  const [compiled, setCompiled] = useState<MusicianCompiledResult | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const promptRef = useRef<HTMLTextAreaElement | null>(null);
  const prevJobIdRef = useRef<string | undefined>(job?.id);
  const compositionRef = useRef(composition);
  compositionRef.current = composition;
  const skeletonAutoEnabledAbcRef = useRef(false);
  const drag = useStudioDrag();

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
    [composition.basePresetId, composition.baseVariantId, mode, catalog, locale],
  );
  const hissyReady = Boolean(state.engine_capabilities?.hissyfilter_ready);
  const changed = useMemo(
    () => changedSettings(composition, baseline, hissyReady),
    [composition, baseline, hissyReady],
  );
  const outputChanged = useMemo(
    () => changed.filter(k => k !== 'takeCount'),
    [changed],
  );
  const warningsList = compiled?.warnings || [];
  const health = visibleStructureHealth(composition, compiled?.structure_health);
  const warningsCount = warningsList.length + (health && !isAdvisoryStructureHealth(health) ? 1 : 0);
  const blueprint = health && catalog?.blueprints?.find(b => b.id === health.suggested_blueprint_id);
  const lane = laneOfSelection(composition, selection);
  const { item } = drag;

  const totalTemplates =
    (catalog?.presets.length || 0) +
    (catalog?.custom_presets?.length || 0) +
    state.library.entries.length;
  const empty = !hasContent(composition);
  const showSections = !empty || mode === 'vocal' || stagesRevealed || hasLockedScore;
  const takesCount = state.tracks.length;

  const edit = (patch: Partial<ModularComposition>) => setComposition(prev => ({ ...prev, ...patch }));

  function focusField(field: InspectorField) {
    if (field === 'freePrompt') {
      const el =
        promptRef.current ||
        rootRef.current?.querySelector<HTMLTextAreaElement>(
          '[data-testid="input-prompt"], [data-testid="simple-prompt-input"]',
        );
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

  function handleRequestDurationChange(nextDuration: number | null) {
    if (nextDuration === null && sfx) return;
    const suggestion = findDurationFormSuggestion(composition, nextDuration, catalog);
    if (suggestion) {
      setPendingDurationForm(suggestion);
    } else {
      edit({ duration: nextDuration });
    }
  }

  const statusActionsRef = useRef({
    openWarnings: () => {},
    openOutput: () => {},
  });
  statusActionsRef.current.openWarnings = () => focusField('warnings');
  statusActionsRef.current.openOutput = () => {
    setRequest(null);
    setDrawerTab('output');
    setDrawerOpen(true);
  };

  useEffect(() => {
    if (!onStudioStatusChange) return;
    onStudioStatusChange({
      warningsCount,
      onOpenWarnings: () => statusActionsRef.current.openWarnings(),
      onOpenOutput: () => statusActionsRef.current.openOutput(),
    });
  }, [warningsCount, onStudioStatusChange]);

  useEffect(() => {
    return () => {
      onStudioStatusChange?.({ warningsCount: 0 });
    };
  }, [onStudioStatusChange]);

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

  const composerTopNotice =
    !state.setup.ready_to_generate || referenceSlot ? (
      <div className="space-y-2">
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
      </div>
    ) : undefined;

  const composerBlocked = hasContent(composition)
    ? needsDraftLyrics
      ? t('timeline.draftLyricsRequired')
      : blocked
    : t('quick.generateEmpty');

  function handleComposerGenerate() {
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
  }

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
          {/* Minimal Studio Toolbar */}
          <div className="shrink-0 space-y-2 border-b border-border bg-card/80 px-3 py-1 md:px-4 md:py-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1">
                <Button
                  variant={libraryOpen ? 'secondary' : 'outline'}
                  size="xs"
                  data-testid="btn-toggle-dock"
                  aria-expanded={libraryOpen}
                  onClick={() => setLibraryOpen(open => !open)}
                >
                  {libraryOpen ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
                  <span>{t('modules.title')}</span>
                </Button>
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
              </div>

              <div className="flex items-center gap-1">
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

            {/* Contextual Health / Warning Strip (0px when healthy) */}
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
          <div className="studio-canvas-surface min-h-0 flex-1 space-y-4 overflow-y-auto px-3 py-1.5 md:px-4 md:py-3">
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
              renderComposer={globalBlocksNode => (
                <ComposerBox
                  variant="musician"
                  state={state}
                  locale={locale}
                  t={t}
                  composition={composition}
                  setComposition={setComposition}
                  baseline={baseline}
                  changed={outputChanged}
                  playingId={playingId}
                  totalTemplates={totalTemplates}
                  job={job}
                  blocked={composerBlocked}
                  submitting={submitting}
                  promptRef={promptRef}
                  onSurprise={handleSurprise}
                  onChooseReference={onChooseReference}
                  onSelectPreset={onLoadPreset}
                  onClearStyle={() => {
                    setComposition(clearStyle);
                    onReplaced(t('quick.styleCleared'));
                  }}
                  onOpenTemplateBrowser={() => setTemplateModalOpen(true)}
                  onPlayPreset={onPlayPreset}
                  onOpenScore={onOpenScore}
                  onDropScore={handleClearLockedScore}
                  onRequestDurationChange={handleRequestDurationChange}
                  onGenerate={handleComposerGenerate}
                  onReplaced={onReplaced}
                  moreSettingsOpen={drawerOpen && drawerTab === 'output'}
                  onToggleMoreSettings={() => toggleDrawerTab('output')}
                  topNoticeSlot={composerTopNotice}
                  footerExtensionSlot={globalBlocksNode}
                />
              )}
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

        {/* 3-Tab Right Drawer (open on Takes by default) */}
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
            changed={outputChanged}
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

      <DurationFormDialog
        suggestion={pendingDurationForm}
        composition={composition}
        locale={locale}
        t={t}
        onApplyBlueprint={(bp, targetDuration) => {
          setComposition(prev => ({ ...applyBlueprintToComposition(prev, bp), duration: targetDuration }));
          setStagesRevealed(true);
          setPendingDurationForm(null);
          onReplaced(t('pro.blueprintApplied', { name: pickLocalized(bp.name, locale) }));
        }}
        onKeepCurrent={targetDuration => {
          edit({ duration: targetDuration });
          setPendingDurationForm(null);
        }}
      />

      <TemplateBrowserModal
        open={templateModalOpen}
        mode="musician"
        catalog={catalog}
        library={state.library}
        locale={locale}
        t={t}
        selectedId={formatSelectedPresetId(composition.basePresetId, composition.baseVariantId)}
        currentPlayable={currentPlayable}
        playing={playing}
        currentTime={currentTime}
        playerDuration={playerDuration}
        loop={loop}
        onToggleLoop={onToggleLoop}
        onClose={() => setTemplateModalOpen(false)}
        onRestoreFocus={() => {
          rootRef.current
            ?.querySelector<HTMLElement>('[data-testid="composer-preset-btn"], [data-testid="btn-open-template-browser"]')
            ?.focus();
        }}
        onSelectPreset={onLoadPreset}
        onMixPreset={mixPreset}
        onSelectCustom={preset => onLoadComposition(normalizeComposition(preset.composition), preset.name)}
        onDeleteCustom={id => void onDeletePreset(id)}
        onSelectCombo={combo => {
          const next = catalog && applyStarterCombo(combo, catalog, locale);
          if (next) onLoadComposition({ ...next, seed: '' }, pickLocalized(combo.name, locale));
        }}
        onSelectExample={onApplyEntry}
        onUseAsStyleRef={onUseAsStyleRef}
        onPlayPreset={onPlayPreset}
        onPlayExample={onPlayEntry}
        onDownloadPreset={onDownloadPreset}
        onDownloadExample={onDownloadEntry}
        onRefreshLibrary={onRefreshLibrary}
        onCopyNotice={onNotice}
      />
    </div>
  );
}
