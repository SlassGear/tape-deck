import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowRight,
  AudioLines,
  ChevronDown,
  Dice5,
  Mic2,
  Music,
  Pause,
  Play,
  Settings,
  Wand2,
  X,
  Zap,
} from 'lucide-react';
import { PixelSeedLock } from '../components/brand';
import { Button, InfoPopover, QuietDisclosure, SegmentedTabs, cn } from '../components/ui';
import { DropZone } from '../components/daw';
import {
  DND_MIME_SHOWCASE,
  DND_MIME_VIBE,
  getDroppedAudioFilePath,
  readDndPayload,
  readDroppedTextFile,
  writeDndPayload,
} from '../dndUtils';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import { parseLyricsIntoStages } from '../modularUtils';
import type {
  AppState,
  CreationMode,
  CustomModularPreset,
  JobRecord,
  LibraryEntry,
  Locale,
  ModularComposition,
  MusicianPreset,
  PlayableItem,
} from '../types';
import {
  clearStyle,
  creationModeOf,
  hasContent,
  hasStyle,
  importLyrics,
  setLyrics,
  stagesToLyricsText,
  switchCreationMode,
} from './compositionOps';
import { CURATED_VIBES, LYRICS_TEMPLATES, SURPRISE_PROMPTS, pickDiverseShowcases } from './quickContent';
import { GenerateButton } from './GenerateBar';
import { AdvancedSettings, FormatSelect, QualityTierControl, SongBasics } from './Inspector';
import { presetMeta, presetPlayback } from './presetCatalog';
import { compositionSummary, keyLabel, quickDurationFit } from './recipeInfo';
import { changedSettings, qualityTierOf, settingsBaseline, type SettingKey } from './settingsMeta';
import { TakeControls } from './TakeControls';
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
  playingId: string | null;
  /** Reference audio: the analysis, or the bar of the reference in use. */
  referenceSlot?: React.ReactNode;
  takes: React.ReactNode;
  onLoadPreset: (preset: MusicianPreset) => void;
  onLoadCustom: (preset: CustomModularPreset) => void;
  onApplyEntry: (entry: LibraryEntry) => void;
  onPlayItem: (item: PlayableItem, queue: PlayableItem[]) => void;
  onPlayEntry: (entry: LibraryEntry) => void;
  onGenerate: () => void;
  onReferenceAudio: (audioPath: string) => void;
  onChooseReference: () => void;
  onOpenMusician: () => void;
  onOpenLibrary: () => void;
  onOpenSettings: () => void;
  onOpenScore: () => void;
  /** Tell what a replacing action did, with an undo button. */
  onReplaced: (message: string) => void;
  onNotice: (message: string) => void;
}

const MODES: Array<{ value: CreationMode; icon: typeof Music; labelKey: string }> = [
  { value: 'instrumental', icon: Music, labelKey: 'recipe.mode.instrumental' },
  { value: 'vocal', icon: Mic2, labelKey: 'recipe.mode.vocal' },
  { value: 'sfx', icon: Zap, labelKey: 'recipe.mode.sfx' },
];

/** Settings this page always shows. */
const SHOWN_ELSEWHERE: SettingKey[] = ['takeCount', 'takeStrategy'];
/** Settings shown at the top of quick-more-panel (so excluded from the nested engine params disclosure). */
const QUICK_ENGINE_HIDDEN: SettingKey[] = [...SHOWN_ELSEWHERE, 'format'];

const FIELD =
  'w-full rounded-lg border border-input bg-background px-3 py-2.5 text-sm leading-relaxed text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring';
const QUICK_STYLE_CARD =
  'flex w-full min-w-0 items-center gap-2 rounded-lg border border-border bg-background px-2.5 py-2 text-left transition-colors hover:border-foreground/30 hover:bg-accent/50 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';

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
  playingId,
  referenceSlot,
  takes,
  onLoadPreset,
  onLoadCustom,
  onApplyEntry,
  onPlayItem,
  onPlayEntry,
  onGenerate,
  onReferenceAudio,
  onChooseReference,
  onOpenMusician,
  onOpenLibrary,
  onOpenSettings,
  onOpenScore,
  onReplaced,
  onNotice,
}: QuickViewProps): React.ReactElement {
  const [dropHint, setDropHint] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [showMore, setShowMore] = useState(false);
  const promptRef = useRef<HTMLTextAreaElement | null>(null);
  const engineRef = useRef<HTMLDivElement | null>(null);
  const closeModal = useCallback(() => setModalOpen(false), []);

  const mode = creationModeOf(composition);
  const catalog = state.musician;
  const allPresets = catalog?.presets || [];
  const customPresets = catalog?.custom_presets || [];
  const totalTemplates = allPresets.length + customPresets.length;
  const quickVibes = useMemo(
    () =>
      CURATED_VIBES.slice(0, 6).flatMap(meta => {
        const preset = allPresets.find(p => p.id === meta.presetId);
        return preset ? [{ meta, preset }] : [];
      }),
    [allPresets],
  );
  const styled = hasStyle(composition);
  const summary = compositionSummary(composition, locale, t);
  const baseline = useMemo(
    () => settingsBaseline(composition, catalog, locale),
    [composition.basePresetId, mode, catalog, locale],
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
    if (mode !== 'sfx' && !composition.abc && !hasScore) {
      parts.push(t('drawer.abcOffTag'));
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

  const examples = useMemo(() => pickDiverseShowcases(state.library.entries), [state.library.entries]);

  const lyricsText = useMemo(() => stagesToLyricsText(composition.stages), [composition.stages]);
  const [lyricsDraft, setLyricsDraft] = useState(lyricsText);
  useEffect(() => {
    // Keep what is being typed; replace it only when the lyrics changed somewhere else.
    setLyricsDraft(draft => (stagesToLyricsText(parseLyricsIntoStages(draft)) === lyricsText ? draft : lyricsText));
  }, [lyricsText]);

  const language = (['zh', 'en', 'ja'] as const).find(l => l === composition.language) || (locale === 'zh-CN' ? 'zh' : 'en');

  const durations: Array<number | null> = mode === 'sfx' ? [2, 4, 6] : [30, 60, 120, null];
  if (!durations.includes(composition.duration)) {
    durations.push(composition.duration);
    durations.sort((a, b) => (a ?? Infinity) - (b ?? Infinity)); // "auto" stays last
  }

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

  function fillLyricsTemplate() {
    setComposition(prev => ({
      ...setLyrics(prev, LYRICS_TEMPLATES[language]),
      language,
      duration: prev.duration === null ? null : Math.max(prev.duration, 120),
    }));
    if (lyricsText) onReplaced(t('quick.lyricsReplaced'));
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
      const preset = catalog?.presets.find(p => p.id === payload.presetId);
      if (preset) chooseStyle(preset);
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-5 md:overflow-hidden" data-testid="simple-studio-view">
      {/* Side by side each half scrolls on its own, so that the generate button stays in view. */}
      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-5 md:h-full md:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.65fr)] md:grid-rows-[minmax(0,1fr)]">
        <DropZone
          testId="simple-drop-zone"
          active={dropHint !== null}
          hint={dropHint ? t(dropHint) : undefined}
          className="my-4 self-start md:max-h-[calc(100%-2rem)] md:min-h-0 md:flex md:flex-col"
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
          <div className="flex flex-col rounded-xl border border-border bg-card md:min-h-0">
            <div className="space-y-4 p-5 md:min-h-0 md:flex-1 md:overflow-y-auto">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <SegmentedTabs<CreationMode>
                value={mode}
                onValueChange={next => {
                  const loses = styled && (next === 'sfx' || mode === 'sfx');
                  setComposition(prev => switchCreationMode(prev, next, locale));
                  if (loses) onReplaced(t('quick.typeCleared'));
                }}
                items={MODES.map(({ value, icon: Icon, labelKey }) => ({
                  value,
                  testId: `simple-mode-${value}`,
                  label: (
                    <span className="inline-flex items-center gap-1.5">
                      <Icon className="h-3.5 w-3.5" />
                      {t(labelKey)}
                    </span>
                  ),
                }))}
              />
              <Button variant="ghost" size="xs" data-testid="btn-simple-reverse-audio" onClick={onChooseReference}>
                <AudioLines className="h-3.5 w-3.5" />
                <span>{t('quick.fromAudio')}</span>
              </Button>
            </div>

            {!state.setup.ready_to_generate && (
              <div ref={engineRef} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground">
                <span>{t('quick.engineOff')}</span>
                <Button variant="outline" size="xs" onClick={onOpenSettings}>
                  <Settings className="h-3 w-3" />
                  <span>{t('simple.openSettings')}</span>
                </Button>
              </div>
            )}
            {referenceSlot}

            {/* Description */}
            <div className="space-y-1.5">
              <div className="flex min-h-7 items-center justify-between gap-2">
                <label htmlFor="quick-prompt" className="text-xs font-semibold">
                  {t('quick.describe')}
                </label>
                <div className="flex items-center gap-1.5">
                  {composition.seed.trim() && (
                    <span
                      data-testid="simple-locked-seed-badge"
                      title={t('effect.seed')}
                      className="inline-flex items-center gap-1.5 rounded-md border border-selected-border bg-selected py-0.5 pl-2 pr-1 text-[11px] text-selected-foreground"
                    >
                      <PixelSeedLock locked size={11} />
                      {t('quick.sameSeed', { seed: composition.seed.trim() })}
                      <button
                        type="button"
                        aria-label={t('quick.unlockSeed')}
                        title={t('quick.unlockSeed')}
                        onClick={() => setComposition(prev => ({ ...prev, seed: '' }))}
                        className="rounded p-0.5 hover:bg-background cursor-pointer"
                      >
                        <X className="h-2.5 w-2.5" />
                      </button>
                    </span>
                  )}
                  <Button variant="ghost" size="xs" data-testid="btn-simple-surprise" onClick={surprise}>
                    <Dice5 className="h-3.5 w-3.5" />
                    <span>{t('simple.surpriseMe')}</span>
                  </Button>
                </div>
              </div>
              <textarea
                id="quick-prompt"
                ref={promptRef}
                data-testid="simple-prompt-input"
                rows={3}
                value={composition.freePrompt}
                onChange={e => {
                  const freePrompt = e.target.value;
                  setComposition(prev => ({ ...prev, freePrompt }));
                }}
                placeholder={t(
                  mode === 'sfx'
                    ? 'simple.promptPlaceholderSfx'
                    : mode === 'vocal'
                      ? 'simple.promptPlaceholderVocal'
                      : 'simple.promptPlaceholder',
                )}
                className={cn(FIELD, 'resize-none')}
              />
            </div>

            {/* Lyrics, only for songs */}
            {mode === 'vocal' && (
              <div data-testid="simple-lyrics-panel" className="space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label htmlFor="quick-lyrics" className="text-xs font-semibold">
                    {t('quick.lyrics')}
                  </label>
                  <div className="flex items-center gap-1.5">
                    <select
                      data-testid="simple-language"
                      aria-label={t('simple.lyricsLang')}
                      value={language}
                      onChange={e => {
                        const next = e.target.value;
                        setComposition(prev => ({ ...prev, language: next }));
                      }}
                      className="h-7 rounded-md border border-input bg-background px-2 text-xs outline-none focus:ring-2 focus:ring-ring"
                    >
                      <option value="zh">{t('simple.langZh')}</option>
                      <option value="en">{t('simple.langEn')}</option>
                      <option value="ja">{t('simple.langJa')}</option>
                    </select>
                    <Button variant="outline" size="xs" data-testid="btn-simple-lyrics-template" onClick={fillLyricsTemplate}>
                      <Wand2 className="h-3 w-3" />
                      <span>{t('quick.lyricsTemplate')}</span>
                    </Button>
                  </div>
                </div>
                <textarea
                  id="quick-lyrics"
                  data-testid="simple-lyrics-input"
                  rows={4}
                  value={lyricsDraft}
                  onChange={e => {
                    const text = e.target.value;
                    setLyricsDraft(text);
                    setComposition(prev => setLyrics(prev, text));
                  }}
                  placeholder={t('quick.lyricsPlaceholder')}
                  className={cn(FIELD, 'resize-y text-xs')}
                />
              </div>
            )}

            {/* Length */}
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs font-semibold">{t('quick.duration')}</span>
              {durations.map(value => (
                <Button
                  key={String(value)}
                  variant="outline"
                  size="xs"
                  data-testid={`simple-duration-${value ?? 'auto'}`}
                  aria-pressed={composition.duration === value}
                  title={value === null ? t('studio.durationAutoHint') : undefined}
                  onClick={() => setComposition(prev => ({ ...prev, duration: value }))}
                  className="aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:text-selected-foreground"
                >
                  {value === null ? t('simple.durationAuto') : `${value}s`}
                </Button>
              ))}
            </div>
            {quickFit && (
              <div
                data-testid="quick-duration-fit-bar"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground"
              >
                <span>
                  {t(
                    quickFit.status === 'too_short' ? 'quick.durationTooShort' : 'quick.durationTooLong',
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
                  onClick={() => setComposition(prev => ({ ...prev, duration: quickFit.recommendedDuration }))}
                >
                  {t('studio.syncRecDuration', { sec: quickFit.recommendedDuration })}
                </Button>
              </div>
            )}

            {/* Style: compact summary once chosen, or a calm 6-chip strip with full template browser */}
            {styled ? (
              <div
                data-testid="quick-style-summary"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-semibold">{composition.name || t('quick.customStyle')}</p>
                  <p className="truncate text-[11px] text-muted-foreground" title={summary}>{summary}</p>
                </div>
                <div className="flex items-center gap-1">
                  <Button
                    variant="ghost"
                    size="xs"
                    data-testid="btn-quick-change-style"
                    aria-haspopup="dialog"
                    onClick={() => setModalOpen(true)}
                  >
                    {t('quick.changeStyle')}
                  </Button>
                  <Button variant="ghost" size="xs" data-testid="btn-switch-to-pro" onClick={onOpenMusician}>
                    <span>{t('quick.openMusician')}</span>
                    <ArrowRight className="h-3 w-3" />
                  </Button>
                  <button
                    type="button"
                    data-testid="btn-simple-clear-style"
                    aria-label={t('simple.clearStyle')}
                    title={t('simple.clearStyle')}
                    onClick={dropStyle}
                    className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-2" data-testid="quick-style-picker">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold">{t('quick.style')}</h3>
                  <Button
                    variant="ghost"
                    size="xs"
                    data-testid="btn-quick-browse-templates"
                    aria-haspopup="dialog"
                    onClick={() => setModalOpen(true)}
                  >
                    {t('templates.browseAll', { count: totalTemplates })}
                  </Button>
                </div>
                {quickVibes.length > 0 && (
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-3" data-testid="quick-style-grid">
                    {quickVibes.map(({ meta, preset }) => {
                      const label = locale === 'zh-CN' ? meta.labelZh : meta.labelEn;
                      const isPlaying = playingId === `musician:${preset.id}`;
                      return (
                        <div key={preset.id} className="group relative min-w-0">
                          <button
                            type="button"
                            draggable
                            data-testid={`simple-vibe-${preset.id}`}
                            title={`${pickLocalized(preset.name, locale)}\n${pickLocalized(preset.summary, locale)}`}
                            onDragStart={e => writeDndPayload(e, DND_MIME_VIBE, { type: 'vibe', presetId: preset.id })}
                            onClick={() => chooseStyle(preset)}
                            className={cn(QUICK_STYLE_CARD, preset.sample_audio_path && 'pr-8')}
                          >
                            <DawIcon name={meta.icon || preset.icon} className="h-4 w-4 shrink-0 text-muted-foreground" />
                            <span className="min-w-0">
                              <span className="block truncate text-xs font-medium text-foreground">{label}</span>
                              <span className="block truncate text-[11px] text-muted-foreground">
                                {presetMeta(preset, locale, t)}
                              </span>
                            </span>
                          </button>
                          {preset.sample_audio_path && catalog && (
                            <button
                              type="button"
                              data-testid={`btn-play-style-${preset.id}`}
                              aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${label}`}
                              onClick={() => onPlayItem(...presetPlayback(preset, catalog, locale, t))}
                              className={cn(
                                'absolute right-1 top-1/2 -translate-y-1/2 rounded p-1.5 text-muted-foreground hover:text-action-text transition-opacity cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                                isPlaying
                                  ? 'opacity-100 text-action-text'
                                  : 'pointer-events-none opacity-0 group-hover:pointer-events-auto group-hover:opacity-100 group-focus-within:pointer-events-auto group-focus-within:opacity-100 focus:pointer-events-auto focus:opacity-100 [@media(hover:none)]:pointer-events-auto [@media(hover:none)]:opacity-100',
                              )}
                            >
                              {isPlaying ? <Pause className="h-3 w-3 text-action-text" /> : <Play className="h-3 w-3" />}
                            </button>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Everything else, folded: the line says what is in use */}
            <div className="rounded-lg border border-border">
              <button
                type="button"
                data-testid="btn-quick-more"
                aria-expanded={showMore}
                onClick={() => setShowMore(v => !v)}
                className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <ChevronDown className={cn('h-3.5 w-3.5 shrink-0 text-muted-foreground', !showMore && '-rotate-90')} />
                <span className="font-semibold">{t('quick.more')}</span>
                <span className="min-w-0 truncate text-[11px] text-muted-foreground">
                  {(mode === 'sfx'
                    ? [composition.format.toUpperCase()]
                    : [
                        `${t('recipe.bpm')} ${composition.bpm || t('recipe.auto')}`,
                        `${t('recipe.key')} ${keyLabel(composition.keyscale, locale, t)}`,
                        composition.format.toUpperCase(),
                      ]
                  ).join(' · ')}
                </span>
                {carried.length > 0 && (
                  <span data-testid="quick-carried-settings" className="ml-auto shrink-0 rounded bg-selected px-1.5 py-0.5 text-[11px] text-selected-foreground">
                    {t('pro.changed', { count: carried.length })}
                  </span>
                )}
              </button>
              {showMore && (
                <div className="space-y-3 border-t border-border p-3" data-testid="quick-more-panel">
                  {mode !== 'sfx' && <SongBasics composition={composition} setComposition={setComposition} locale={locale} t={t} />}
                  {mode !== 'sfx' && (
                    <QualityTierControl composition={composition} setComposition={setComposition} t={t} />
                  )}
                  <div className="space-y-1" data-testid="setting-format">
                    <div className="flex items-center justify-between gap-2 text-xs font-medium">
                      <span>{t('setting.format')}</span>
                      <InfoPopover label={t('info.helpLabel')} testId="info-setting-format" align="right">
                        {t('hint.format')}
                      </InfoPopover>
                    </div>
                    <FormatSelect composition={composition} setComposition={setComposition} t={t} />
                  </div>
                  <QuietDisclosure
                    compact
                    persistId="quick-engine-params"
                    testId="quick-engine-params-toggle"
                    title={t('quick.engineParams')}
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
              )}
            </div>
            </div>
            <div className="sticky bottom-0 z-10 flex shrink-0 flex-wrap items-center justify-between gap-2 rounded-b-xl border-t border-border bg-card px-5 py-3">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <TakeControls composition={composition} setComposition={setComposition} t={t} />
                {mode !== 'sfx' && hasScore && (
                  <span
                    data-testid="simple-using-score"
                    className="inline-flex items-center gap-1 rounded-md border border-selected-border bg-selected px-2 py-1 text-xs font-semibold text-selected-foreground"
                    title={t('effect.scoreForcesAbc')}
                  >
                    <button type="button" data-testid="btn-simple-open-score" className="cursor-pointer" onClick={onOpenScore}>
                      {t('quick.usingScore')}
                    </button>
                    <button
                      type="button"
                      data-testid="btn-simple-drop-score"
                      aria-label={t('quick.dropScore')}
                      title={t('quick.dropScore')}
                      className="cursor-pointer rounded p-0.5 hover:bg-background"
                      onClick={() => {
                        setComposition(prev => ({ ...prev, score: '' }));
                        onReplaced(t('quick.scoreDropped'));
                      }}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                )}
              </div>
              <GenerateButton
                testId="btn-simple-generate"
                label={
                  hasContent(composition)
                    ? t(mode === 'sfx' ? 'quick.generateSfx' : 'quick.generate', { count: composition.takeCount })
                    : t('quick.generateEmpty')
                }
                submitting={submitting}
                queueing={Boolean(job) && hasContent(composition)}
                blocked={hasContent(composition) ? blocked : t('quick.generateEmpty')}
                onGenerate={generate}
                t={t}
              />
            </div>
          </div>
        </DropZone>

        <div className="min-w-0 pb-4 md:min-h-0 md:overflow-y-auto md:pb-5 md:pr-1 md:pt-4">{takes}</div>
      </div>

      <TemplateBrowserModal
        open={modalOpen}
        mode="quick"
        catalog={catalog}
        examples={examples}
        locale={locale}
        t={t}
        selectedId={composition.basePresetId}
        playingId={playingId}
        onClose={closeModal}
        onRestoreFocus={() => {
          const target = document.querySelector<HTMLElement>(
            '[data-testid="btn-quick-change-style"], [data-testid="btn-quick-browse-templates"]',
          );
          target?.focus();
        }}
        onSelectPreset={chooseStyle}
        onClearStyle={dropStyle}
        onSelectCustom={preset => {
          onLoadCustom(preset);
          setModalOpen(false);
        }}
        onSelectExample={chooseExample}
        onPlay={onPlayItem}
        onPlayExample={onPlayEntry}
        onOpenLibrary={onOpenLibrary}
      />
    </div>
  );
}
