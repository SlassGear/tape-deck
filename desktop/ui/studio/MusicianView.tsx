import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AudioLines,
  BookmarkPlus,
  Eraser,
  ListMusic,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Redo2,
  Settings,
  SlidersHorizontal,
  Undo2,
  type LucideIcon,
} from 'lucide-react';
import { Button, Menu, cn } from '../components/ui';
import { getDroppedAudioFilePath, hasDraggedAudioFiles, readDroppedTextFile } from '../dndUtils';
import { pickLocalized } from '../i18n';
import {
  applyBlueprintToComposition,
  applyMacroToComposition,
  applyStarterCombo,
  mergePresetIntoComposition,
} from '../modularUtils';
import type {
  AppState,
  JobRecord,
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
  type NewBlockTemplate,
} from './compositionOps';
import { GenerateBar } from './GenerateBar';
import { compileComposition } from './generate';
import { Inspector, type InspectorField } from './Inspector';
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
import { isAdvisoryStructureHealth, visibleStructureHealth } from './recipeInfo';
import { SavePresetDialog, type CustomPresetData } from './SavePresetDialog';
import { changedSettings, settingsBaseline } from './settingsMeta';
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
/** Below this the inspector lies over the page and opens when it is needed. */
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
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [libraryTab, setLibraryTab] = useState<LibraryTab>('presets');
  const [request, setRequest] = useState<{ field: InspectorField } | null>(null);
  const [saving, setSaving] = useState(false);
  const [generatingSkeleton, setGeneratingSkeleton] = useState(false);
  const [presetZone, setPresetZone] = useState<'replace' | 'mix' | null>(null);
  const [compiled, setCompiled] = useState<MusicianCompiledResult | null>(null);
  const takesRef = useRef<HTMLDivElement | null>(null);
  const compositionRef = useRef(composition);
  compositionRef.current = composition;
  const skeletonAutoEnabledAbcRef = useRef(false);
  const drag = useStudioDrag();

  useEffect(() => setLibraryOpen(wide), [wide]);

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
    if (job) takesRef.current?.scrollIntoView({ block: 'nearest' });
  }, [job?.id]);

  const mode = creationModeOf(composition);
  const needsDraftLyrics =
    mode === 'instrumental' &&
    !(composition.score || '').trim() &&
    composition.instrumentalStrategy === 'vocal-score-transfer' &&
    !(composition.draftLyrics || '').trim();
  const baseline = useMemo(
    () => settingsBaseline(composition, catalog, locale),
    [composition.basePresetId, mode, catalog, locale],
  );
  const hissyReady = Boolean(state.engine_capabilities?.hissyfilter_ready);
  const changed = changedSettings(composition, baseline, hissyReady);
  const health = visibleStructureHealth(composition, compiled?.structure_health);
  const warnings = (compiled?.warnings?.length || 0) + (health && !isAdvisoryStructureHealth(health) ? 1 : 0);
  const lane = laneOfSelection(composition, selection);
  const { item } = drag;

  function focusField(field: InspectorField) {
    setSelection(SONG);
    setInspectorOpen(true);
    setRequest({ field });
  }

  function openLibrary(tab: LibraryTab) {
    setLibraryTab(tab);
    setLibraryOpen(true);
  }

  /** A click on a module that is already there shows it instead. */
  function addModule(tpl: NewBlockTemplate) {
    if (canPlace(composition, tpl, lane)) {
      const block = makeBlock(tpl);
      setComposition(prev => addBlock(prev, block, lane));
      return;
    }
    const existing = laneBlocks(composition, lane).find(b => sameBlock(b, tpl));
    if (existing) setSelection({ type: 'block', uid: existing.uid });
  }

  /** After the section being edited, or at the end. */
  function addSection(tag: string) {
    const stage = newStage(nextSectionTag(composition, tag));
    const at = lane === 'global' ? -1 : composition.stages.findIndex(s => s.id === lane.stageId);
    setComposition(prev => insertStage(prev, stage, at < 0 ? undefined : at + 1));
    setSelection({ type: 'stage', id: stage.id });
  }

  function dropStage(id: string) {
    const stage = composition.stages.find(s => s.id === id);
    if (!stage || composition.stages.length < 2) return;
    setComposition(prev => removeStage(prev, id));
    onReplaced(t('pro.sectionRemoved', { name: sectionLabel(stage.tag, locale) }));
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

  function dropPreset(e: React.DragEvent, zone: 'replace' | 'mix') {
    e.preventDefault();
    setPresetZone(null);
    const preset = item?.kind === 'preset' && catalog?.presets.find(p => p.id === item.id);
    if (!preset) return;
    if (zone === 'replace') onLoadPreset(preset);
    else mixPreset(preset);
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

  const starts: Array<{ id: string; testId: string; icon: LucideIcon; run: () => void }> = [
    ...(libraryOpen && libraryTab === 'presets'
      ? []
      : [{ id: 'preset', testId: 'start-preset', icon: SlidersHorizontal, run: () => openLibrary('presets') }]),
    { id: 'form', testId: 'start-structure', icon: ListMusic, run: () => openLibrary('form') },
    { id: 'audio', testId: 'start-audio', icon: AudioLines, run: onChooseReference },
  ];

  return (
    <div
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
            playingId={playingId}
            onPlay={onPlayItem}
            onAddBlock={addModule}
            onAddSection={addSection}
            onLoadPreset={onLoadPreset}
            onMixPreset={mixPreset}
            onLoadCustom={preset => onLoadComposition(normalizeComposition(preset.composition), preset.name)}
            onDeleteCustom={id => void onDeletePreset(id)}
            onCombo={combo => {
              const next = catalog && applyStarterCombo(combo, catalog, locale);
              if (next) onLoadComposition({ ...next, seed: '' }, pickLocalized(combo.name, locale));
            }}
            onMacro={macro => {
              setComposition(prev => applyMacroToComposition(prev, macro, catalog));
              onReplaced(t('pro.macroApplied', { name: pickLocalized(macro.name, locale) }));
            }}
            onBlueprint={blueprint => {
              setComposition(prev => applyBlueprintToComposition(prev, blueprint));
              onReplaced(t('pro.blueprintApplied', { name: pickLocalized(blueprint.name, locale) }));
            }}
          />
        )}

        <div className="relative flex min-w-0 flex-1 flex-col">
          <div className="flex shrink-0 items-center gap-1 px-4 pt-3">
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
            <span className="ml-1 min-w-0 flex-1 truncate text-xs text-muted-foreground">{composition.name}</span>
            {!roomy && (
              <Button
                variant="outline"
                size="xs"
                data-testid="btn-toggle-inspector"
                aria-expanded={inspectorOpen}
                onClick={() => setInspectorOpen(open => !open)}
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                <span>{t('pro.inspector')}</span>
              </Button>
            )}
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
            {!hasContent(composition) && (
              <div
                data-testid="musician-starts"
                className="flex flex-wrap items-center gap-1.5 rounded-lg border border-border/80 bg-muted/30 px-3 py-1.5"
              >
                <span className="text-[11px] font-medium text-muted-foreground">
                  {t('musician.emptyQuickStart')}
                </span>
                {starts.map(({ id, testId, icon: Icon, run }) => (
                  <Button
                    key={id}
                    variant="outline"
                    size="xs"
                    data-testid={testId}
                    title={t(`pro.start.${id}Hint`)}
                    onClick={run}
                  >
                    <Icon className="h-3 w-3 text-muted-foreground" />
                    <span>{t(`pro.start.${id}`)}</span>
                  </Button>
                ))}
              </div>
            )}
            <Timeline
              composition={composition}
              setComposition={setComposition}
              locale={locale}
              t={t}
              selection={selection}
              onSelect={next => {
                setSelection(next);
                setInspectorOpen(true);
              }}
              drag={drag}
              onRemoveStage={dropStage}
              arrangementArc={compiled?.arrangement_arc?.active}
              draftLyricsTemplates={catalog?.draft_lyrics_templates}
              onOpenScore={onOpenScore}
              onClearLockedScore={handleClearLockedScore}
              onReplaced={onReplaced}
              onNotice={onNotice}
            />
            <div ref={takesRef}>{takes}</div>
          </div>

          {item?.kind === 'preset' && (
            <div className="absolute inset-0 z-30 grid grid-cols-2 gap-3 bg-background/95 p-4">
              {(['replace', 'mix'] as const).map(zone => (
                <div
                  key={zone}
                  data-testid={`drop-preset-${zone}`}
                  onDragOver={e => {
                    e.preventDefault();
                    e.dataTransfer.dropEffect = 'copy';
                    setPresetZone(zone);
                  }}
                  onDragLeave={() => setPresetZone(null)}
                  onDrop={e => dropPreset(e, zone)}
                  className={cn(
                    'flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-ring p-4 text-center',
                    presetZone === zone && 'daw-drop-active',
                  )}
                >
                  <span className="pointer-events-none text-sm font-semibold">{t(`pro.drop.${zone}`)}</span>
                  <span className="pointer-events-none text-xs text-muted-foreground">{t(`pro.drop.${zone}Hint`)}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {(roomy || inspectorOpen) && (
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
            onRemoveStage={dropStage}
            onReplaced={onReplaced}
            onOpenScore={onOpenScore}
            onGenerateSkeleton={() => void handleGenerateSkeleton()}
            generatingSkeleton={generatingSkeleton}
            onNotice={onNotice}
            onClose={roomy ? undefined : () => setInspectorOpen(false)}
          />
        )}
      </div>

      <GenerateBar
        composition={composition}
        setComposition={setComposition}
        locale={locale}
        t={t}
        changed={changed.length}
        warnings={warnings}
        submitting={submitting}
        queueing={Boolean(job)}
        showLcd={!roomy || selection.type !== 'song'}
        blocked={
          hasContent(composition)
            ? needsDraftLyrics
              ? t('timeline.draftLyricsRequired')
              : blocked
            : t('quick.generateEmpty')
        }
        onFocusField={focusField}
        onGenerate={() => {
          if (!hasContent(composition)) {
            focusField('freePrompt');
            onNotice(t('quick.generateEmpty'));
          } else if (needsDraftLyrics) {
            const el = document.querySelector<HTMLTextAreaElement>('[data-testid="input-draft-lyrics"]');
            el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
            el?.focus();
            onNotice(t('timeline.draftLyricsRequired'));
          } else onGenerate();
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
    </div>
  );
}
