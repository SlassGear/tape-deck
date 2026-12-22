import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  AudioLines,
  Dice5,
  Loader2,
  Mic2,
  Music,
  Play,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Square,
  Undo2,
  Wand2,
  X,
  Zap,
} from 'lucide-react';
import { PixelSeedLock } from '../components/brand';
import { Button, SegmentedTabs, cn } from '../components/ui';
import { DropZone } from '../components/daw';
import {
  DND_MIME_PRESET,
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
  JobRecord,
  LibraryEntry,
  Locale,
  ModularComposition,
  MusicianPreset,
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
import { compositionSummary } from './recipeInfo';
import { changedSettings, resetSettings, settingValueLabel, settingsBaseline } from './settingsMeta';
import type { SetComposition } from './useCompositionHistory';

export interface QuickViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  composition: ModularComposition;
  setComposition: SetComposition;
  job?: JobRecord;
  submitting: boolean;
  playingId: string | null;
  /** Reference audio: the analysis, or the bar of the reference in use. */
  referenceSlot?: React.ReactNode;
  takes: React.ReactNode;
  onLoadPreset: (preset: MusicianPreset) => void;
  onApplyEntry: (entry: LibraryEntry) => void;
  onPlayEntry: (entry: LibraryEntry) => void;
  onGenerate: () => void;
  onReferenceAudio: (audioPath: string) => void;
  onChooseReference: () => void;
  onOpenMusician: () => void;
  onOpenLibrary: () => void;
  onOpenSettings: () => void;
  /** Tell what a replacing action did, with an undo button. */
  onReplaced: (message: string) => void;
  onNotice: (message: string) => void;
}

const MODES: Array<{ value: CreationMode; icon: typeof Music; labelKey: string }> = [
  { value: 'instrumental', icon: Music, labelKey: 'recipe.mode.instrumental' },
  { value: 'vocal', icon: Mic2, labelKey: 'recipe.mode.vocal' },
  { value: 'sfx', icon: Zap, labelKey: 'recipe.mode.sfx' },
];

const FIELD =
  'w-full rounded-lg border border-input bg-background px-3 py-2.5 text-sm leading-relaxed text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring';

/** What releasing here will do. Only types can be read while dragging, not the content. */
function dropHintKey(e: React.DragEvent): string | null {
  const types = Array.from(e.dataTransfer.types);
  if (types.includes(DND_MIME_VIBE) || types.includes(DND_MIME_PRESET)) return 'quick.drop.style';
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
  submitting,
  playingId,
  referenceSlot,
  takes,
  onLoadPreset,
  onApplyEntry,
  onPlayEntry,
  onGenerate,
  onReferenceAudio,
  onChooseReference,
  onOpenMusician,
  onOpenLibrary,
  onOpenSettings,
  onReplaced,
  onNotice,
}: QuickViewProps): React.ReactElement {
  const [dropHint, setDropHint] = useState<string | null>(null);
  const [source, setSource] = useState<'style' | 'example'>('style');
  const [picking, setPicking] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const mode = creationModeOf(composition);
  const catalog = state.musician;
  const styled = hasStyle(composition);
  const summary = compositionSummary(composition, locale, t);
  const baseline = useMemo(
    () => settingsBaseline(composition, catalog, locale),
    [composition.basePresetId, mode, catalog, locale],
  );
  const changed = changedSettings(composition, baseline);
  // The seed has its own badge next to the description.
  const carried = changed.filter(key => key !== 'seed');

  const vibes = useMemo(
    () =>
      CURATED_VIBES.flatMap(meta => {
        const preset = catalog?.presets.find(p => p.id === meta.presetId);
        return preset ? [{ meta, preset }] : [];
      }),
    [catalog?.presets],
  );
  const examples = useMemo(() => pickDiverseShowcases(state.library.entries), [state.library.entries]);

  const lyricsText = useMemo(() => stagesToLyricsText(composition.stages), [composition.stages]);
  const [lyricsDraft, setLyricsDraft] = useState(lyricsText);
  useEffect(() => {
    // Keep what is being typed; replace it only when the lyrics changed somewhere else.
    setLyricsDraft(draft => (stagesToLyricsText(parseLyricsIntoStages(draft)) === lyricsText ? draft : lyricsText));
  }, [lyricsText]);

  const language = (['zh', 'en', 'ja'] as const).find(l => l === composition.language) || (locale === 'zh-CN' ? 'zh' : 'en');
  const canGenerate = hasContent(composition) && !job && !submitting;

  const durations: Array<number | null> = mode === 'sfx' ? [2, 4, 6] : [30, 60, 120, null];
  if (!durations.includes(composition.duration)) {
    durations.push(composition.duration);
    durations.sort((a, b) => (a ?? Infinity) - (b ?? Infinity)); // "auto" stays last
  }

  function chooseStyle(preset: MusicianPreset) {
    onLoadPreset(preset);
    setPicking(false);
  }

  function chooseExample(entry: LibraryEntry) {
    onApplyEntry(entry);
    setPicking(false);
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
    <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4" data-testid="simple-studio-view">
      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-5 md:grid-cols-[minmax(0,1.25fr)_minmax(320px,0.75fr)]">
        <DropZone
          testId="simple-drop-zone"
          active={dropHint !== null}
          hint={dropHint ? t(dropHint) : undefined}
          className="self-start"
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
          <div className="space-y-4 rounded-xl border border-border bg-card p-5">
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
                      className="inline-flex items-center gap-1.5 rounded-md border border-[#4ADE80]/50 bg-[#4ADE80]/10 py-0.5 pl-2 pr-1 text-[11px] text-[#15803d] dark:text-[#4ADE80]"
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

            {/* Style: one line once chosen, the choices until then */}
            {styled && !picking ? (
              <div
                data-testid="quick-style-summary"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-semibold">{composition.name || t('quick.customStyle')}</p>
                  <p className="truncate text-[11px] text-muted-foreground" title={summary}>{summary}</p>
                </div>
                <div className="flex items-center gap-1">
                  <Button variant="ghost" size="xs" data-testid="btn-quick-change-style" onClick={() => setPicking(true)}>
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
                    onClick={() => {
                      setComposition(clearStyle);
                      onReplaced(t('quick.styleCleared'));
                    }}
                    className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-2" data-testid="quick-style-picker">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-3 text-xs">
                    {(['style', 'example'] as const).map(tab => (
                      <button
                        key={tab}
                        type="button"
                        data-testid={`quick-source-${tab}`}
                        aria-pressed={source === tab}
                        onClick={() => setSource(tab)}
                        className={cn(
                          'border-b-2 pb-0.5 cursor-pointer',
                          source === tab
                            ? 'border-primary font-semibold text-foreground'
                            : 'border-transparent text-muted-foreground hover:text-foreground',
                        )}
                      >
                        {t(`quick.source.${tab}`)}
                      </button>
                    ))}
                  </div>
                  {picking ? (
                    <Button variant="ghost" size="xs" onClick={() => setPicking(false)}>
                      <Undo2 className="h-3 w-3" />
                      <span>{t('quick.keepStyle')}</span>
                    </Button>
                  ) : source === 'example' ? (
                    <Button variant="ghost" size="xs" onClick={onOpenLibrary}>
                      <span>{t('simple.browseAllLibrary')}</span>
                      <ArrowRight className="h-3 w-3" />
                    </Button>
                  ) : (
                    <span className="text-[11px] text-muted-foreground">{t('quick.styleOptional')}</span>
                  )}
                </div>
                {source === 'style' ? (
                  <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                    {vibes.map(({ meta, preset }) => (
                      <button
                        key={preset.id}
                        type="button"
                        draggable
                        data-testid={`simple-vibe-${preset.id}`}
                        aria-pressed={composition.basePresetId === preset.id}
                        onDragStart={e => writeDndPayload(e, DND_MIME_VIBE, { type: 'vibe', presetId: preset.id })}
                        onClick={() => chooseStyle(preset)}
                        className="flex min-w-0 items-center gap-2 rounded-lg border border-border bg-background px-2.5 py-2 text-left hover:border-foreground/30 hover:bg-accent/50 aria-pressed:border-primary cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <DawIcon name={meta.icon} className="h-4 w-4 shrink-0 text-muted-foreground" />
                        <span className="min-w-0">
                          <span className="block truncate text-xs font-medium">
                            {locale === 'zh-CN' ? meta.labelZh : meta.labelEn}
                          </span>
                          <span className="block truncate text-[11px] text-muted-foreground">
                            {locale === 'zh-CN' ? meta.tagZh : meta.tagEn}
                          </span>
                        </span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                    {examples.map(entry => {
                      const isPlaying = playingId === `lib:${entry.id}`;
                      return (
                        <div
                          key={entry.id}
                          draggable
                          data-testid={`inspiration-card-${entry.id}`}
                          onDragStart={e => writeDndPayload(e, DND_MIME_SHOWCASE, { type: 'showcase', entryId: entry.id })}
                          className="flex min-w-0 items-center gap-2 rounded-lg border border-border bg-background px-2 py-1.5"
                        >
                          <Button
                            variant={isPlaying ? 'default' : 'secondary'}
                            size="icon"
                            className="h-7 w-7 shrink-0"
                            aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${pickLocalized(entry.title, locale)}`}
                            onClick={() => onPlayEntry(entry)}
                          >
                            {isPlaying ? <Square className="h-3 w-3 fill-current" /> : <Play className="h-3 w-3" />}
                          </Button>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-xs font-medium">{pickLocalized(entry.title, locale)}</span>
                            <span className="block truncate text-[11px] text-muted-foreground">
                              {pickLocalized(entry.genre, locale)}
                            </span>
                          </span>
                          <Button variant="outline" size="xs" onClick={() => chooseExample(entry)}>
                            {t('quick.useExample')}
                          </Button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Length */}
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs font-semibold">{t('quick.duration')}</span>
              {durations.map(value => (
                <Button
                  key={String(value)}
                  variant={composition.duration === value ? 'default' : 'outline'}
                  size="xs"
                  data-testid={`simple-duration-${value ?? 'auto'}`}
                  aria-pressed={composition.duration === value}
                  title={value === null ? t('studio.durationAutoHint') : undefined}
                  onClick={() => setComposition(prev => ({ ...prev, duration: value }))}
                >
                  {value === null ? t('simple.durationAuto') : `${value}s`}
                </Button>
              ))}
            </div>

            {carried.length > 0 && (
              <div data-testid="quick-carried-settings" className="rounded-lg border border-border px-3 py-2 text-xs">
                <button
                  type="button"
                  aria-expanded={showAdvanced}
                  onClick={() => setShowAdvanced(v => !v)}
                  className="flex w-full items-center gap-1.5 text-muted-foreground hover:text-foreground cursor-pointer"
                >
                  <SlidersHorizontal className="h-3 w-3" />
                  {t('quick.carried', { count: carried.length })}
                </button>
                {showAdvanced && (
                  <ul className="mt-2 space-y-1">
                    {carried.map(key => (
                      <li key={key} className="flex items-center justify-between gap-2">
                        <span>
                          {t(`setting.${key}`)}: <strong>{settingValueLabel(composition, key, t)}</strong>
                        </span>
                        <Button
                          variant="ghost"
                          size="xs"
                          onClick={() => setComposition(prev => resetSettings(prev, baseline, [key]))}
                        >
                          {t('setting.reset')}
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {!state.setup.ready_to_generate && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-300">
                <span>{t('quick.engineOff')}</span>
                <Button variant="outline" size="xs" onClick={onOpenSettings}>
                  <Settings className="h-3 w-3" />
                  <span>{t('simple.openSettings')}</span>
                </Button>
              </div>
            )}

            <Button
              size="lg"
              data-testid="btn-simple-generate"
              disabled={!canGenerate}
              onClick={onGenerate}
              className="w-full font-semibold"
            >
              {job || submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              <span>
                {job || submitting
                  ? t('simple.generating')
                  : !hasContent(composition)
                    ? t('quick.generateEmpty')
                    : t(mode === 'sfx' ? 'quick.generateSfx' : 'quick.generate', { count: composition.takeCount })}
              </span>
            </Button>
          </div>
        </DropZone>

        <div className="min-w-0">{takes}</div>
      </div>
    </div>
  );
}
