import React, { useCallback, useMemo, useRef, useState } from 'react';
import { ArrowRight, RotateCcw, Settings } from 'lucide-react';
import { Button, InfoPopover, QuietDisclosure } from '../components/ui';
import { DropZone } from '../components/daw';
import {
  DND_MIME_SHOWCASE,
  DND_MIME_VIBE,
  getDroppedAudioFilePath,
  readDndPayload,
  readDroppedTextFile,
} from '../dndUtils';
import { pickLocalized } from '../i18n';
import {
  applyBlueprintToComposition,
  findPresetAndVariant,
  formatSelectedPresetId,
} from '../modularUtils';
import type {
  AppState,
  CustomModularPreset,
  JobRecord,
  LibraryEntry,
  Locale,
  ModularComposition,
  MusicianPreset,
  PlayableItem,
  StarterCombo,
} from '../types';
import {
  clearStyle,
  creationModeOf,
  hasContent,
  hasStyle,
  importLyrics,
} from './compositionOps';
import { ComposerBox } from './ComposerBox';
import { DurationFormDialog } from './DurationFormDialog';
import { AdvancedSettings, FormatSelect, ModifiedStar, QualityTierControl } from './Inspector';
import { SURPRISE_PROMPTS } from './quickContent';
import {
  findDurationFormSuggestion,
  quickDurationFit,
  type DurationFormSuggestion,
} from './recipeInfo';
import {
  changedSettings,
  qualityTierOf,
  resetSettings,
  settingsBaseline,
  settingValueLabel,
  type SettingKey,
} from './settingsMeta';
import { TemplateBrowserModal } from './TemplateBrowserModal';
import type { SetComposition } from './useCompositionHistory';

export interface QuickViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  composition: ModularComposition;
  setComposition: SetComposition;
  job?: JobRecord;
  /** Why nothing can be made right now, although there is something to make. */
  blocked: string | null;
  submitting: boolean;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  /** Reference audio: the analysis, or the bar of the reference in use. */
  referenceSlot?: React.ReactNode;
  takes: React.ReactNode;
  onLoadPreset: (preset: MusicianPreset) => void;
  onLoadCustom: (preset: CustomModularPreset) => void;
  onDeleteCustom?: (id: string) => void;
  onSelectCombo?: (combo: StarterCombo) => void;
  onApplyEntry: (entry: LibraryEntry) => void;
  onUseAsStyleRef?: (entry: LibraryEntry) => void;
  onPlayPreset: (preset: MusicianPreset) => void;
  onPlayEntry: (entry: LibraryEntry, seekSeconds?: number) => void;
  onDownloadPreset?: (preset: MusicianPreset) => void;
  onDownloadEntry?: (entry: LibraryEntry) => void;
  onRefreshLibrary?: () => void;
  onGenerate: () => void;
  onReferenceAudio: (audioPath: string) => void;
  onChooseReference: () => void;
  onOpenMusician: () => void;
  onOpenSettings: () => void;
  onOpenScore: () => void;
  /** Tell what a replacing action did, with an undo button. */
  onReplaced: (message: string) => void;
  onNotice: (message: string) => void;
  moreOpen?: boolean;
  onMoreOpenChange?: (open: boolean) => void;
}

/** Settings always shown directly in the composer toolbar. */
const SHOWN_ELSEWHERE: SettingKey[] = ['takeCount', 'takeStrategy'];
/** Settings shown at the top of quick-more-panel (so excluded from the nested engine params disclosure). */
const QUICK_ENGINE_HIDDEN: SettingKey[] = [...SHOWN_ELSEWHERE, 'format'];

/** What releasing here will do. Only types can be read while dragging, not the content. */
function dropHintKey(e: React.DragEvent): string | null {
  const types = Array.from(e.dataTransfer.types);
  if (types.includes(DND_MIME_VIBE)) return 'quick.drop.style';
  if (types.includes(DND_MIME_SHOWCASE)) return 'quick.drop.example';
  if (!types.includes('Files')) return null;
  const kinds = Array.from(e.dataTransfer.items).map(i => i.type);
  if (kinds.some(k => k.startsWith('audio/'))) return 'quick.drop.audio';
  if (kinds.some(k => k.startsWith('text/'))) return 'quick.drop.lyrics';
  return 'quick.drop.file';
}

export function QuickView({
  state,
  locale,
  t,
  composition,
  setComposition,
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
  onLoadPreset,
  onLoadCustom,
  onDeleteCustom,
  onSelectCombo,
  onApplyEntry,
  onUseAsStyleRef,
  onPlayPreset,
  onPlayEntry,
  onDownloadPreset,
  onDownloadEntry,
  onRefreshLibrary,
  onGenerate,
  onReferenceAudio,
  onChooseReference,
  onOpenMusician,
  onOpenSettings,
  onOpenScore,
  onReplaced,
  onNotice,
  moreOpen,
  onMoreOpenChange,
}: QuickViewProps): React.ReactElement {
  const [dropHint, setDropHint] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [internalShowMore, setInternalShowMore] = useState(false);
  const showMore = moreOpen ?? internalShowMore;
  const setShowMore = useCallback(
    (next: boolean | ((prev: boolean) => boolean)) => {
      const resolved = typeof next === 'function' ? next(showMore) : next;
      if (onMoreOpenChange) {
        onMoreOpenChange(resolved);
      } else {
        setInternalShowMore(resolved);
      }
    },
    [onMoreOpenChange, showMore],
  );
  const [pendingDurationForm, setPendingDurationForm] = useState<DurationFormSuggestion | null>(null);
  const promptRef = useRef<HTMLTextAreaElement | null>(null);
  const engineRef = useRef<HTMLDivElement | null>(null);
  const closeModal = useCallback(() => setModalOpen(false), []);

  const playingId = playing ? currentPlayable?.id || null : null;
  const mode = creationModeOf(composition);
  const catalog = state.musician;
  const allPresets = catalog?.presets || [];
  const customPresets = catalog?.custom_presets || [];
  const totalTemplates = allPresets.length + customPresets.length + state.library.entries.length;
  const styled = hasStyle(composition);
  const baseline = useMemo(
    () => settingsBaseline(composition, catalog, locale),
    [composition.basePresetId, composition.baseVariantId, mode, catalog, locale],
  );
  const hissyReady = Boolean(state.engine_capabilities?.hissyfilter_ready);
  const changed = changedSettings(composition, baseline, hissyReady);
  const carried = changed.filter(key => !SHOWN_ELSEWHERE.includes(key));
  const hasScore = Boolean(composition.score.trim());
  const quickFit = useMemo(() => quickDurationFit(composition), [composition]);
  const qualityTier = qualityTierOf(composition.sampler, composition.steps);

  const engineParamsNote = useMemo(() => {
    const parts: string[] = [];
    if (mode !== 'sfx') {
      parts.push(t('quick.engineParamsNote', { quality: t(`quality.${qualityTier}`) }));
    }
    if (qualityTier === 'custom' || carried.includes('sampler') || carried.includes('steps')) {
      parts.push(`${composition.sampler}/${composition.steps}`);
    }
    if (carried.includes('loopPenalty')) {
      parts.push(`loop ${composition.loopPenalty.toFixed(2)}`);
    }
    if (composition.seed.trim()) {
      parts.push(`#${composition.seed.trim()}`);
    }
    if (carried.includes('cfgScale')) {
      parts.push(`CFG ${composition.cfgScale.toFixed(1)}`);
    }
    if (mode !== 'sfx' && (composition.abc || hasScore)) {
      parts.push(t('drawer.abcOnTag'));
    }
    if (parts.length === 0) {
      parts.push(`${composition.sampler}/${composition.steps}`);
    }
    return parts.join(' · ');
  }, [
    mode,
    qualityTier,
    carried,
    composition.sampler,
    composition.steps,
    composition.loopPenalty,
    composition.seed,
    composition.cfgScale,
    composition.abc,
    hasScore,
    t,
  ]);

  function chooseStyle(preset: MusicianPreset) {
    onLoadPreset(preset);
    setModalOpen(false);
  }

  function chooseExample(entry: LibraryEntry) {
    onApplyEntry(entry);
    setModalOpen(false);
  }

  function dropStyle() {
    setComposition(clearStyle);
    setModalOpen(false);
    onReplaced(t('quick.styleCleared'));
  }

  function handleRequestDurationChange(nextDur: number | null) {
    const suggestion = findDurationFormSuggestion(composition, nextDur, catalog);
    if (suggestion) {
      setPendingDurationForm(suggestion);
      return;
    }
    setComposition(prev => ({ ...prev, duration: nextDur }));
  }

  /** Generate, or go to what is missing and say so. */
  function generate() {
    if (!hasContent(composition)) {
      promptRef.current?.focus();
      onNotice(t('quick.generateEmpty'));
      return;
    }
    if (blocked) {
      engineRef.current?.scrollIntoView({ block: 'center' });
      engineRef.current?.querySelector('button')?.focus({ preventScroll: true });
    }
    onGenerate();
  }

  function surprise() {
    const pool = SURPRISE_PROMPTS[mode][locale];
    const others = pool.filter(p => p !== composition.freePrompt.trim());
    const freePrompt = others[Math.floor(Math.random() * others.length)] || pool[0];
    setComposition(prev => ({ ...prev, freePrompt }));
  }

  async function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDropHint(null);
    // The browser empties dataTransfer after this event: read everything before the first await.
    const payload = readDndPayload(e);
    const audioPath = getDroppedAudioFilePath(e);
    if (audioPath) {
      onReferenceAudio(audioPath);
      return;
    }
    if (e.dataTransfer.files.length > 0) {
      const file = await readDroppedTextFile(e, ['.txt', '.lrc']);
      if (file?.text.trim()) {
        setComposition(prev => importLyrics(prev, file, locale));
        onReplaced(t('simple.dropLyricsToast', { name: file.name }));
      } else {
        onNotice(t('quick.drop.unsupported'));
      }
      return;
    }
    if (payload?.type === 'showcase') {
      const entry = state.library.entries.find(x => x.id === payload.entryId);
      if (entry) chooseExample(entry);
    } else if (payload?.type === 'vibe') {
      const match = findPresetAndVariant(
        catalog,
        typeof payload.presetId === 'string' ? payload.presetId : null,
      );
      if (match) chooseStyle(match.resolved);
    }
  }

  const formatChanged = carried.includes('format');
  const engineParamsModified = carried.some(k => !QUICK_ENGINE_HIDDEN.includes(k));

  const topNoticeSlot =
    !state.setup.ready_to_generate || referenceSlot ? (
      <>
        {!state.setup.ready_to_generate && (
          <div
            ref={engineRef}
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground"
          >
            <span>{t('quick.engineOff')}</span>
            <Button variant="outline" size="xs" onClick={onOpenSettings}>
              <Settings className="h-3 w-3" />
              <span>{t('simple.openSettings')}</span>
            </Button>
          </div>
        )}
        {referenceSlot}
      </>
    ) : undefined;

  const moreSettingsSlot = (
    <div className="space-y-3" data-testid="quick-more-panel">
      {mode !== 'sfx' && (
        <QualityTierControl
          composition={composition}
          setComposition={setComposition}
          t={t}
          modified={carried.includes('sampler') || carried.includes('steps')}
          onReset={() => setComposition(prev => resetSettings(prev, baseline, ['sampler', 'steps']))}
        />
      )}
      <div className="space-y-1" data-testid="setting-format">
        <div className="flex items-center justify-between gap-2 text-xs font-medium">
          <span className="inline-flex items-center">
            <span>{t('setting.format')}</span>
            {formatChanged && (
              <ModifiedStar
                testId="modified-mark-format"
                title={t('composer.modifiedTip', {
                  default: settingValueLabel(baseline, 'format', t, hissyReady),
                })}
              />
            )}
          </span>
          <span className="inline-flex items-center gap-1.5">
            {formatChanged && (
              <button
                type="button"
                data-testid="reset-format"
                title={`${t('setting.reset')}: ${settingValueLabel(baseline, 'format', t, hissyReady)}`}
                aria-label={`${t('setting.reset')}: ${t('setting.format')}`}
                onClick={() => setComposition(prev => resetSettings(prev, baseline, ['format']))}
                className="rounded p-0.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer"
              >
                <RotateCcw className="h-3 w-3" />
              </button>
            )}
            <InfoPopover label={t('info.helpLabel')} testId="info-setting-format" align="right">
              {t('hint.format')}
            </InfoPopover>
          </span>
        </div>
        <FormatSelect composition={composition} setComposition={setComposition} t={t} />
      </div>
      <QuietDisclosure
        compact
        persistId="quick-engine-params"
        testId="quick-engine-params-toggle"
        title={
          <>
            {t('quick.engineParams')}
            {engineParamsModified && (
              <ModifiedStar
                testId="modified-mark-engine-params"
                title={t('composer.modifiedShort')}
              />
            )}
          </>
        }
        note={engineParamsNote}
      >
        <AdvancedSettings
          composition={composition}
          setComposition={setComposition}
          engineCapabilities={state.engine_capabilities}
          locale={locale}
          t={t}
          baseline={baseline}
          changed={carried}
          hide={QUICK_ENGINE_HIDDEN}
          hideQualityTier
          groupedDisclosures={false}
          onOpenScore={onOpenScore}
          onNotice={onNotice}
        />
      </QuietDisclosure>
    </div>
  );

  return (
    <div
      className="studio-canvas-surface min-h-0 flex-1 overflow-y-auto px-5 md:overflow-hidden"
      data-testid="simple-studio-view"
    >
      {/* Side by side each half scrolls on its own, keeping the focal composer clean and centered. */}
      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-5 md:h-full md:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.65fr)] md:grid-rows-[minmax(0,1fr)]">
        <DropZone
          testId="simple-drop-zone"
          active={dropHint !== null}
          hint={dropHint ? t(dropHint) : undefined}
          className="my-2 self-start md:my-4 md:flex md:max-h-[calc(100%-2rem)] md:min-h-0 md:flex-col"
          onDragOver={e => {
            const hint = dropHintKey(e);
            if (!hint) return;
            e.preventDefault();
            e.dataTransfer.dropEffect = 'copy';
            if (hint !== dropHint) setDropHint(hint);
          }}
          onDragLeave={e => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDropHint(null);
          }}
          onDrop={handleDrop}
        >
          <div className="space-y-2 md:min-h-0 md:flex-1 md:overflow-y-auto md:pr-0.5">
            <ComposerBox
              variant="quick"
              state={state}
              locale={locale}
              t={t}
              composition={composition}
              setComposition={setComposition}
              baseline={baseline}
              changed={carried}
              playingId={playingId}
              totalTemplates={totalTemplates}
              job={job}
              blocked={blocked}
              submitting={submitting}
              promptRef={promptRef}
              onSurprise={surprise}
              onChooseReference={onChooseReference}
              onSelectPreset={chooseStyle}
              onClearStyle={dropStyle}
              onOpenTemplateBrowser={() => setModalOpen(true)}
              onPlayPreset={onPlayPreset}
              onOpenScore={onOpenScore}
              onDropScore={() => {
                setComposition(prev => ({ ...prev, score: '' }));
                onReplaced(t('quick.scoreDropped'));
              }}
              onRequestDurationChange={handleRequestDurationChange}
              onGenerate={generate}
              onReplaced={onReplaced}
              moreSettingsOpen={showMore}
              onToggleMoreSettings={() => setShowMore(v => !v)}
              moreSettingsSlot={moreSettingsSlot}
              topNoticeSlot={topNoticeSlot}
            />

            {/* Minimalist single subtle footer row below ComposerBox */}
            <div className="flex flex-wrap items-center justify-between gap-2 px-1 pt-2 text-[11px] text-muted-foreground">
              {styled ? (
                <button
                  type="button"
                  data-testid="btn-switch-to-pro"
                  onClick={onOpenMusician}
                  className="inline-flex items-center gap-1 text-muted-foreground transition-colors hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-xs"
                >
                  <span>{t('quick.openMusician')}</span>
                  <ArrowRight className="h-3 w-3" />
                </button>
              ) : (
                <span>{t('composer.openComposerHint')}</span>
              )}
            </div>

            {/* Quiet backup fit bar shown whenever a mismatch remains without an open modal */}
            {!pendingDurationForm && quickFit && (
              <div
                data-testid="quick-duration-fit-bar"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground"
              >
                <span>
                  {t(
                    quickFit.status === 'too_short'
                      ? 'quick.durationTooShort'
                      : 'quick.durationTooLong',
                    {
                      dur: composition.duration ?? 0,
                      sections: quickFit.sections,
                      min: quickFit.min,
                      max: quickFit.max,
                    },
                  )}
                </span>
                <Button
                  variant="outline"
                  size="xs"
                  data-testid="btn-quick-sync-duration"
                  onClick={() =>
                    setComposition(prev => ({ ...prev, duration: quickFit.recommendedDuration }))
                  }
                >
                  {t('studio.syncRecDuration', { sec: quickFit.recommendedDuration })}
                </Button>
              </div>
            )}
          </div>
        </DropZone>

        <div className="min-w-0 pb-4 md:min-h-0 md:overflow-y-auto md:pb-5 md:pr-1 md:pt-4">
          {takes}
        </div>
      </div>

      <DurationFormDialog
        suggestion={pendingDurationForm}
        composition={composition}
        locale={locale}
        t={t}
        onApplyBlueprint={(bp, targetDuration) => {
          setComposition(prev => ({
            ...applyBlueprintToComposition(prev, bp),
            ...(targetDuration !== null ? { duration: targetDuration } : {}),
          }));
          setPendingDurationForm(null);
          onReplaced(t('pro.blueprintApplied', { name: pickLocalized(bp.name, locale) }));
        }}
        onKeepCurrent={(targetDuration, _reason) => {
          setComposition(prev => ({ ...prev, duration: targetDuration }));
          setPendingDurationForm(null);
        }}
      />

      <TemplateBrowserModal
        open={modalOpen}
        mode="quick"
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
        onClose={closeModal}
        onRestoreFocus={() => {
          const target = document.querySelector<HTMLElement>(
            '[data-testid="composer-preset-btn"], [data-testid="btn-quick-browse-templates"]',
          );
          target?.focus();
        }}
        onSelectPreset={chooseStyle}
        onClearStyle={dropStyle}
        onSelectCustom={preset => {
          onLoadCustom(preset);
          setModalOpen(false);
        }}
        onDeleteCustom={onDeleteCustom}
        onSelectCombo={onSelectCombo}
        onSelectExample={chooseExample}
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
