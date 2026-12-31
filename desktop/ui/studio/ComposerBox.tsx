import React, { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  AudioLines,
  Check,
  ChevronDown,
  Clock,
  Dice5,
  FileMusic,
  Mic2,
  Music,
  Pause,
  Play,
  RotateCcw,
  Settings,
  Sparkles,
  Wand2,
  X,
  Zap,
} from 'lucide-react';
import { PixelSeedLock } from '../components/brand';
import { Button, InfoPopover, cn } from '../components/ui';
import { DND_MIME_VIBE, writeDndPayload } from '../dndUtils';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import { findPresetAndVariant, parseLyricsIntoStages, resolvePresetVariant } from '../modularUtils';
import type {
  AppState,
  CreationMode,
  JobRecord,
  Locale,
  ModularComposition,
  MusicianPreset,
} from '../types';
import {
  KEY_OPTIONS,
  creationModeOf,
  hasContent,
  hasStyle,
  setLyrics,
  stagesToLyricsText,
  switchCreationMode,
} from './compositionOps';
import { GenerateButton } from './GenerateBar';
import { ModifiedStar, NumberInput } from './Inspector';
import { presetMeta } from './presetCatalog';
import { CURATED_VIBES, LYRICS_TEMPLATES, SURPRISE_PROMPTS } from './quickContent';
import { compositionSummary, keyLabel } from './recipeInfo';
import { isBasicParamModified, type SettingKey } from './settingsMeta';
import { TakeControls } from './TakeControls';
import type { SetComposition } from './useCompositionHistory';

export interface ComposerBoxProps {
  variant: 'quick' | 'musician';
  state: AppState;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  composition: ModularComposition;
  setComposition: SetComposition;
  baseline: ModularComposition;
  changed: SettingKey[];
  playingId: string | null;
  totalTemplates: number;
  job?: JobRecord;
  blocked: string | null;
  submitting: boolean;
  promptRef?: React.RefObject<HTMLTextAreaElement | null>;
  onSurprise?: () => void;
  onChooseReference?: () => void;
  onSelectPreset: (preset: MusicianPreset) => void;
  onClearStyle: () => void;
  onOpenTemplateBrowser: () => void;
  onPlayPreset: (preset: MusicianPreset) => void;
  onOpenScore: () => void;
  onDropScore?: () => void;
  onRequestDurationChange: (nextDuration: number | null) => void;
  onGenerate: () => void;
  onReplaced: (message: string) => void;
  moreSettingsOpen?: boolean;
  onToggleMoreSettings?: () => void;
  moreSettingsSlot?: React.ReactNode;
  footerExtensionSlot?: React.ReactNode;
  topNoticeSlot?: React.ReactNode;
}

type PopoverKey = 'mode' | 'preset' | 'duration' | 'bpm' | 'key';

const MODES: Array<{ value: CreationMode; icon: typeof Music; labelKey: string }> = [
  { value: 'instrumental', icon: Music, labelKey: 'recipe.mode.instrumental' },
  { value: 'vocal', icon: Mic2, labelKey: 'recipe.mode.vocal' },
  { value: 'sfx', icon: Zap, labelKey: 'recipe.mode.sfx' },
];

const QUICK_BPMS: Array<number | null> = [null, 75, 95, 120, 138, 156];

const PILL_BTN =
  'inline-flex h-7 items-center gap-1 rounded-md border border-border/80 bg-background/85 px-2 text-xs font-medium text-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';

const POPOVER_OPTION =
  'rounded-md border border-input bg-background px-2 py-1 font-mono text-[11px] text-muted-foreground transition-colors hover:text-foreground aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-semibold aria-pressed:text-selected-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';

const INLINE_INPUT =
  'h-7 rounded-md border border-input bg-background px-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring';

function InlineControlPopover({
  open,
  onOpenChange,
  align = 'left',
  ariaLabel,
  panelTestId,
  panelClassName,
  trigger,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  align?: 'left' | 'right' | 'center';
  ariaLabel: string;
  panelTestId?: string;
  panelClassName?: string;
  trigger: (panelId: string) => React.ReactNode;
  children: React.ReactNode;
}): React.ReactElement {
  const [pos, setPos] = useState<{ left: number; top: number }>({ left: -9999, top: -9999 });
  const rootRef = useRef<HTMLSpanElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const panelId = useId();
  const onOpenChangeRef = useRef(onOpenChange);
  onOpenChangeRef.current = onOpenChange;

  useLayoutEffect(() => {
    if (!open) return;
    const anchor = rootRef.current;
    const panel = panelRef.current;
    if (!anchor || !panel) return;
    const ar = anchor.getBoundingClientRect();
    const pr = panel.getBoundingClientRect();
    const pad = 8;
    const gap = 6;

    let left =
      align === 'left'
        ? ar.left
        : align === 'center'
          ? ar.left + ar.width / 2 - pr.width / 2
          : ar.right - pr.width;
    left = Math.max(pad, Math.min(left, window.innerWidth - pr.width - pad));

    const below = ar.bottom + gap;
    const above = ar.top - pr.height - gap;
    const top =
      below + pr.height <= window.innerHeight - pad
        ? below
        : above >= pad
          ? above
          : Math.max(pad, window.innerHeight - pr.height - pad);

    setPos({ left, top });
  }, [open, align]);

  useEffect(() => {
    if (!open) return;
    window.dispatchEvent(new CustomEvent('tape-deck:info-popover-open', { detail: panelId }));
    const initialAnchorTop = rootRef.current?.getBoundingClientRect().top ?? null;

    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (
        rootRef.current &&
        !rootRef.current.contains(target) &&
        (!panelRef.current || !panelRef.current.contains(target))
      ) {
        onOpenChangeRef.current(false);
      }
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        onOpenChangeRef.current(false);
        rootRef.current?.querySelector<HTMLElement>('button')?.focus();
      }
    }
    function onOtherOpen(e: Event) {
      const detail = (e as CustomEvent<string>).detail;
      if (detail !== panelId) onOpenChangeRef.current(false);
    }
    function onScroll(e: Event) {
      const target = e.target as Node | null;
      if (target && panelRef.current?.contains(target)) return;
      // Ignore unrelated panel scrolls or tiny Chromium scroll-anchoring ticks while typing in the popover
      const curTop = rootRef.current?.getBoundingClientRect().top ?? null;
      if (initialAnchorTop !== null && curTop !== null && Math.abs(curTop - initialAnchorTop) <= 6) {
        return;
      }
      onOpenChangeRef.current(false);
    }
    function onResize() {
      onOpenChangeRef.current(false);
    }

    document.addEventListener('mousedown', onPointerDown, true);
    document.addEventListener('keydown', onKeyDown, true);
    window.addEventListener('tape-deck:info-popover-open', onOtherOpen);
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onScroll, true);
    return () => {
      document.removeEventListener('mousedown', onPointerDown, true);
      document.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener('tape-deck:info-popover-open', onOtherOpen);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll, true);
    };
  }, [open, panelId]);

  return (
    <span ref={rootRef} className="relative inline-flex items-center">
      {trigger(panelId)}
      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-label={ariaLabel}
          data-testid={panelTestId}
          style={{ left: pos.left, top: pos.top }}
          onClick={e => e.stopPropagation()}
          className={cn(
            'fixed z-50 rounded-xl border border-border bg-popover p-3 text-xs text-popover-foreground shadow-xl',
            panelClassName,
          )}
        >
          {children}
        </div>
      )}
    </span>
  );
}

export function ComposerBox({
  variant,
  state,
  locale,
  t,
  composition,
  setComposition,
  baseline,
  changed,
  playingId,
  totalTemplates,
  job,
  blocked,
  submitting,
  promptRef,
  onSurprise,
  onChooseReference,
  onSelectPreset,
  onClearStyle,
  onOpenTemplateBrowser,
  onPlayPreset,
  onOpenScore,
  onDropScore,
  onRequestDurationChange,
  onGenerate,
  onReplaced,
  moreSettingsOpen = false,
  onToggleMoreSettings,
  moreSettingsSlot,
  footerExtensionSlot,
  topNoticeSlot,
}: ComposerBoxProps): React.ReactElement {
  const [openPopover, setOpenPopover] = useState<PopoverKey | null>(null);
  const isQuick = variant === 'quick';
  const catalog = state.musician;
  const allPresets = catalog?.presets || [];
  const mode = creationModeOf(composition);
  const activeMode = MODES.find(m => m.value === mode) || MODES[0];
  const ActiveModeIcon = activeMode.icon;
  const sfx = mode === 'sfx';
  const styled = hasStyle(composition);
  const hasScore = Boolean(composition.score.trim());
  const promptId = isQuick ? 'quick-prompt' : 'song-prompt';

  const activeMatch = useMemo(
    () => findPresetAndVariant(catalog, composition.basePresetId, composition.baseVariantId),
    [catalog, composition.basePresetId, composition.baseVariantId],
  );
  const activeBasePreset = activeMatch?.preset || null;
  const activePreset = activeMatch?.resolved || null;
  const currentVariantId = activeMatch?.variantId || 'default';
  const activePresetLabel = activePreset
    ? pickLocalized(activePreset.name, locale)
    : composition.name || t('quick.customStyle');
  const summary = useMemo(() => compositionSummary(composition, locale, t), [composition, locale, t]);

  const quickVibes = useMemo(
    () =>
      CURATED_VIBES.slice(0, 6).flatMap(meta => {
        const preset = allPresets.find(p => p.id === meta.presetId);
        return preset ? [{ meta, preset }] : [];
      }),
    [allPresets],
  );

  // Quick-mode vocal lyrics draft (preserves typing while keeping stages in sync)
  const lyricsText = useMemo(() => stagesToLyricsText(composition.stages), [composition.stages]);
  const [lyricsDraft, setLyricsDraft] = useState(lyricsText);
  useEffect(() => {
    setLyricsDraft(draft =>
      stagesToLyricsText(parseLyricsIntoStages(draft)) === lyricsText ? draft : lyricsText,
    );
  }, [lyricsText]);

  const quickLanguage =
    (['zh', 'en', 'ja'] as const).find(l => l === composition.language) ||
    (locale === 'zh-CN' ? 'zh' : 'en');

  const durationModified = isBasicParamModified(composition, baseline, 'duration');
  const bpmModified = isBasicParamModified(composition, baseline, 'bpm');
  const keyModified = isBasicParamModified(composition, baseline, 'keyscale');
  const meterModified = isBasicParamModified(composition, baseline, 'timesignature');
  const keyOrMeterModified = keyModified || meterModified;

  const quickDurations: Array<number | null> = sfx
    ? [1.5, 2, 3, 4, 6, 8]
    : [30, 60, 90, 120, 180, null];

  const durationMin = sfx ? 1 : 10;
  const durationMax = sfx ? 10 : 600;
  const durationStep = sfx ? 0.5 : 1;
  const [durationDraft, setDurationDraft] = useState(
    composition.duration === null ? '' : String(composition.duration),
  );
  const durationCommittedRef = useRef(false);
  useEffect(() => {
    setDurationDraft(composition.duration === null ? '' : String(composition.duration));
    durationCommittedRef.current = false;
  }, [composition.duration, openPopover]);

  function commitDurationDraft(rawValue: string, closeIfUnchanged = false) {
    if (durationCommittedRef.current) return;
    const trimmed = rawValue.trim();
    if (trimmed === '') {
      if (!sfx) {
        if (composition.duration !== null) {
          durationCommittedRef.current = true;
          setOpenPopover(null);
          onRequestDurationChange(null);
        } else if (closeIfUnchanged) {
          setOpenPopover(null);
        }
      } else {
        setDurationDraft(composition.duration === null ? '' : String(composition.duration));
        if (closeIfUnchanged) setOpenPopover(null);
      }
      return;
    }
    const parsed = Number(trimmed);
    if (!Number.isFinite(parsed)) {
      setDurationDraft(composition.duration === null ? '' : String(composition.duration));
      if (closeIfUnchanged) setOpenPopover(null);
      return;
    }
    const clamped = Math.max(durationMin, Math.min(durationMax, parsed));
    setDurationDraft(String(clamped));
    if (clamped !== composition.duration) {
      durationCommittedRef.current = true;
      setOpenPopover(null);
      onRequestDurationChange(clamped);
    } else if (closeIfUnchanged) {
      setOpenPopover(null);
    }
  }

  const togglePopover = (key: PopoverKey) => {
    setOpenPopover(prev => (prev === key ? null : key));
  };

  function handleSurprise() {
    if (onSurprise) {
      onSurprise();
      return;
    }
    const pool = SURPRISE_PROMPTS[mode][locale];
    const others = pool.filter(p => p !== composition.freePrompt.trim());
    const freePrompt = others[Math.floor(Math.random() * others.length)] || pool[0];
    setComposition(prev => ({ ...prev, freePrompt }));
  }

  function fillQuickLyricsTemplate() {
    setComposition(prev => ({
      ...setLyrics(prev, LYRICS_TEMPLATES[quickLanguage]),
      language: quickLanguage,
      duration: prev.duration === null ? null : Math.max(prev.duration, 120),
    }));
    if (lyricsText) onReplaced(t('quick.lyricsReplaced'));
  }

  function handleDropScore() {
    if (onDropScore) {
      onDropScore();
      return;
    }
    setComposition(prev => ({ ...prev, score: '' }));
    onReplaced(t('quick.scoreDropped'));
  }

  const promptPlaceholder = t(
    mode === 'sfx'
      ? 'simple.promptPlaceholderSfx'
      : mode === 'vocal'
        ? 'simple.promptPlaceholderVocal'
        : isQuick
          ? 'simple.promptPlaceholder'
          : 'pro.promptPlaceholder',
  );

  const generateLabel =
    isQuick && !hasContent(composition)
      ? t('quick.generateEmpty')
      : t(sfx ? 'quick.generateSfx' : 'quick.generate', { count: composition.takeCount });

  return (
    <div
      data-testid="composer-box"
      className="composer-card-surface flex flex-col rounded-2xl transition-all"
    >
      {/* Optional Top Notice Slot (engine offline warning / active reference audio bar) */}
      {topNoticeSlot && (
        <div className="space-y-2 border-b border-border/60 px-4 py-2.5">{topNoticeSlot}</div>
      )}

      {/* Focal Prompt Input Area */}
      <div className="flex flex-col">
        {/* Compact micro-header row */}
        <div className="flex min-h-6 items-center justify-between gap-2 px-3 pt-1 pb-0 md:min-h-8 md:px-4 md:pt-3 md:pb-0.5">
          <div className="flex min-w-0 items-center gap-2">
            {styled ? (
              <div
                data-testid={isQuick ? 'quick-style-summary' : 'musician-style-summary'}
                className="flex min-w-0 items-center gap-1.5 text-xs"
              >
                {activePreset ? (
                  <span
                    className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded text-white"
                    style={{ backgroundColor: activePreset.accent }}
                  >
                    <DawIcon name={activePreset.icon} className="h-2.5 w-2.5" />
                  </span>
                ) : (
                  <Sparkles className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                )}
                <span className="truncate font-semibold text-foreground">{activePresetLabel}</span>
                {summary && (
                  <span
                    className="hidden truncate text-[11px] text-muted-foreground sm:inline"
                    title={summary}
                  >
                    · {summary}
                  </span>
                )}
              </div>
            ) : (
              <label
                htmlFor={promptId}
                className="truncate text-xs font-medium text-muted-foreground"
              >
                {t('quick.describe')}
              </label>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            {composition.seed.trim() && (
              <span
                data-testid="simple-locked-seed-badge"
                title={t('effect.seed')}
                className="inline-flex items-center gap-1.5 rounded-md border border-selected-border bg-selected py-0.5 pl-2 pr-1 text-[11px] text-selected-foreground"
              >
                <PixelSeedLock locked size={11} />
                <span>{t('quick.sameSeed', { seed: composition.seed.trim() })}</span>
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
            <Button
              variant="ghost"
              size="xs"
              data-testid={isQuick ? 'btn-simple-surprise' : 'btn-pro-surprise'}
              onClick={handleSurprise}
              className="h-6 px-2 text-muted-foreground hover:text-foreground"
            >
              <Dice5 className="h-3.5 w-3.5" />
              <span>{t('simple.surpriseMe')}</span>
            </Button>
          </div>
        </div>

        {/* Main borderless prompt textarea */}
        <textarea
          id={promptId}
          ref={promptRef}
          aria-label={t('quick.describe')}
          data-testid={isQuick ? 'simple-prompt-input' : 'input-prompt'}
          data-field="freePrompt"
          rows={2}
          value={composition.freePrompt}
          onChange={e => {
            const freePrompt = e.target.value;
            setComposition(prev => ({ ...prev, freePrompt }));
          }}
          onKeyDown={e => {
            if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
              e.preventDefault();
              onGenerate();
            }
          }}
          placeholder={promptPlaceholder}
          className={cn(
            'w-full resize-none border-0 bg-transparent px-4 py-1 text-sm leading-relaxed text-foreground placeholder:text-muted-foreground/80 outline-none focus:ring-0 md:py-2',
            isQuick ? 'md:min-h-[96px]' : 'md:min-h-[72px]',
          )}
        />

        {/* Quick-mode Vocal Lyrics inline extension */}
        {isQuick && mode === 'vocal' && (
          <div
            data-testid="simple-lyrics-panel"
            className="space-y-1.5 border-t border-border/60 px-4 py-2.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="quick-lyrics" className="text-xs font-medium text-muted-foreground">
                {t('quick.lyrics')}
              </label>
              <div className="flex items-center gap-1.5">
                <select
                  data-testid="simple-language"
                  aria-label={t('simple.lyricsLang')}
                  value={quickLanguage}
                  onChange={e => {
                    const next = e.target.value;
                    setComposition(prev => ({ ...prev, language: next }));
                  }}
                  className={INLINE_INPUT}
                >
                  <option value="zh">{t('simple.langZh')}</option>
                  <option value="en">{t('simple.langEn')}</option>
                  <option value="ja">{t('simple.langJa')}</option>
                </select>
                <Button
                  variant="outline"
                  size="xs"
                  data-testid="btn-simple-lyrics-template"
                  onClick={fillQuickLyricsTemplate}
                >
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
              className="w-full resize-y rounded-lg border border-input/80 bg-background/60 px-3 py-2 text-xs leading-relaxed text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
        )}

        {/* Musician-mode Vocal compact strip */}
        {!isQuick && mode === 'vocal' && (
          <div
            data-testid="daw-vocal-strip"
            className="flex flex-wrap items-center gap-2 border-t border-border/60 px-4 py-2 text-xs"
          >
            <span className="text-[11px] font-semibold text-muted-foreground">
              {t('pro.vocalStrip')}
            </span>
            <select
              id="song-language"
              data-testid="select-vocal-language"
              aria-label={t('simple.lyricsLang')}
              value={composition.language}
              onChange={e => setComposition(prev => ({ ...prev, language: e.target.value }))}
              className={INLINE_INPUT}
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
              onChange={e => setComposition(prev => ({ ...prev, vocalStyle: e.target.value }))}
              placeholder={t('pro.vocalPlaceholder')}
              className={cn(INLINE_INPUT, 'min-w-[160px] flex-1 max-w-xs')}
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

        {/* Active multi-variant 1-click switcher */}
        {styled && activeBasePreset?.variants && activeBasePreset.variants.length > 1 && (
          <div
            data-testid="active-variant-switcher"
            role="group"
            aria-label={t('templates.switchVariant')}
            className="flex flex-wrap items-center gap-1.5 border-t border-border/60 bg-muted/20 px-4 py-1.5"
          >
            <span className="text-[11px] font-medium text-muted-foreground">
              {t('templates.variantsLabel')}
            </span>
            <div className="flex flex-wrap items-center gap-1">
              {activeBasePreset.variants.map(v => {
                const isCurrent = currentVariantId === v.id;
                return (
                  <button
                    key={v.id}
                    type="button"
                    data-testid={`active-variant-pill-${v.id}`}
                    aria-pressed={isCurrent}
                    onClick={() => {
                      if (!isCurrent) onSelectPreset(resolvePresetVariant(activeBasePreset, v.id));
                    }}
                    className={cn(
                      'rounded-md border px-2 py-0.5 text-[11px] leading-tight transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      isCurrent
                        ? 'border-selected-border bg-selected font-semibold text-selected-foreground'
                        : 'border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground',
                    )}
                  >
                    {pickLocalized(v.tag, locale)}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Row 1 — Creation Parameters Row */}
      <div
        data-testid="composer-params-row"
        className="flex flex-wrap items-center gap-1.5 border-t border-border/60 px-3 py-1 md:px-3.5 md:py-2"
      >
          {/* 1. Reference Audio icon button (Quick Mode only) */}
          {isQuick && onChooseReference && (
            <button
              type="button"
              data-testid="btn-simple-reverse-audio"
              aria-label={t('composer.referenceAudioTip')}
              title={t('composer.referenceAudioTip')}
              onClick={onChooseReference}
              className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-border/80 bg-background/85 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <AudioLines className="h-3.5 w-3.5" />
            </button>
          )}

          {/* 2. Creation Mode Dropdown + ? Mode Help InfoPopover */}
          <div className="inline-flex items-center gap-1">
            <InlineControlPopover
              open={openPopover === 'mode'}
              onOpenChange={next => setOpenPopover(next ? 'mode' : null)}
              ariaLabel={t('composer.creationMode')}
              panelTestId="composer-mode-popover"
              panelClassName="w-44 max-w-[calc(100vw-1rem)] p-1.5 space-y-0.5"
              trigger={panelId => (
                <button
                  type="button"
                  data-testid="composer-mode-btn"
                  aria-expanded={openPopover === 'mode'}
                  aria-controls={openPopover === 'mode' ? panelId : undefined}
                  aria-haspopup="dialog"
                  onClick={() => togglePopover('mode')}
                  className={cn(
                    PILL_BTN,
                    openPopover === 'mode' && 'border-selected-border bg-selected text-selected-foreground',
                  )}
                >
                  <ActiveModeIcon
                    className={cn(
                      'h-3.5 w-3.5',
                      openPopover === 'mode' ? 'text-selected-foreground' : 'text-muted-foreground',
                    )}
                  />
                  <span>{t(activeMode.labelKey)}</span>
                  <ChevronDown className="h-3 w-3 opacity-60" />
                </button>
              )}
            >
              {MODES.map(({ value, icon: Icon, labelKey }) => {
                const active = mode === value;
                return (
                  <button
                    key={value}
                    type="button"
                    data-testid={isQuick ? `simple-mode-${value}` : `btn-mode-${value}`}
                    aria-pressed={active}
                    onClick={() => {
                      const loses = styled && (value === 'sfx' || mode === 'sfx');
                      setComposition(prev => switchCreationMode(prev, value, locale));
                      setOpenPopover(null);
                      if (loses) onReplaced(t('quick.typeCleared'));
                    }}
                    className={cn(
                      'flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-xs transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      active
                        ? 'bg-selected font-semibold text-selected-foreground'
                        : 'text-popover-foreground hover:bg-accent hover:text-accent-foreground',
                    )}
                  >
                    <span className="inline-flex min-w-0 items-center gap-2">
                      <Icon className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{t(labelKey)}</span>
                    </span>
                    {active && <Check className="h-3.5 w-3.5 shrink-0" />}
                  </button>
                );
              })}
            </InlineControlPopover>
            <InfoPopover label={t('modeHelp.title')} testId="info-creation-mode" align="left">
              <p className="font-semibold text-popover-foreground">{t('modeHelp.title')}</p>
              <ul className="mt-1.5 space-y-1 text-popover-foreground/90">
                <li>• {t('modeHelp.instrumental')}</li>
                <li>• {t('modeHelp.vocal')}</li>
                <li>• {t('modeHelp.sfx')}</li>
              </ul>
            </InfoPopover>
          </div>

          {/* 3. Preset pill + popover */}
          <InlineControlPopover
            open={openPopover === 'preset'}
            onOpenChange={next => setOpenPopover(next ? 'preset' : null)}
            ariaLabel={t('composer.quickPicksTitle')}
            panelTestId="composer-preset-popover"
            panelClassName="w-80 max-w-[calc(100vw-1rem)] space-y-2.5"
            trigger={panelId =>
              styled ? (
                <span className="inline-flex h-7 items-center overflow-hidden rounded-md border border-selected-border bg-selected text-xs text-selected-foreground">
                  <button
                    type="button"
                    data-testid="composer-preset-btn"
                    aria-expanded={openPopover === 'preset'}
                    aria-controls={openPopover === 'preset' ? panelId : undefined}
                    aria-haspopup="dialog"
                    onClick={() => togglePopover('preset')}
                    className="inline-flex h-full max-w-[160px] items-center gap-1.5 pl-2 pr-1.5 font-medium transition-colors hover:bg-background/25 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {activePreset ? (
                      <span
                        className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded text-white"
                        style={{ backgroundColor: activePreset.accent }}
                      >
                        <DawIcon name={activePreset.icon} className="h-2.5 w-2.5" />
                      </span>
                    ) : (
                      <Sparkles className="h-3.5 w-3.5 shrink-0" />
                    )}
                    <span className="truncate">{activePresetLabel}</span>
                    <ChevronDown className="h-3 w-3 shrink-0 opacity-70" />
                  </button>
                  <button
                    type="button"
                    data-testid={isQuick ? 'btn-simple-clear-style' : 'btn-musician-clear-style'}
                    aria-label={t('simple.clearStyle')}
                    title={t('simple.clearStyle')}
                    onClick={e => {
                      e.stopPropagation();
                      setOpenPopover(null);
                      onClearStyle();
                    }}
                    className="inline-flex h-full items-center border-l border-selected-border/40 px-1.5 text-selected-foreground/75 transition-colors hover:bg-background/30 hover:text-selected-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ) : (
                <button
                  type="button"
                  data-testid="composer-preset-btn"
                  aria-expanded={openPopover === 'preset'}
                  aria-controls={openPopover === 'preset' ? panelId : undefined}
                  aria-haspopup="dialog"
                  onClick={() => togglePopover('preset')}
                  className={cn(
                    PILL_BTN,
                    openPopover === 'preset' && 'border-selected-border bg-selected text-selected-foreground',
                  )}
                >
                  <Sparkles className="h-3.5 w-3.5 text-muted-foreground" />
                  <span>{t('composer.selectPreset')}</span>
                  <ChevronDown className="h-3 w-3 opacity-60" />
                </button>
              )
            }
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold text-muted-foreground">
                {t('composer.quickPicksTitle')}
              </span>
              {styled && (
                <span className="truncate text-[11px] text-muted-foreground">
                  {t('composer.presetActive')}: {activePresetLabel}
                </span>
              )}
            </div>
            {quickVibes.length > 0 && (
              <div className="grid grid-cols-1 gap-1.5">
                {quickVibes.map(({ meta, preset }) => {
                  const label = locale === 'zh-CN' ? meta.labelZh : meta.labelEn;
                  const isPlaying = playingId === `musician:${preset.id}`;
                  const isActive = composition.basePresetId === preset.id;
                  const hasSample = Boolean(preset.sample_audio_path || preset.sample_audio);
                  return (
                    <div key={preset.id} className="relative flex items-center">
                      <button
                        type="button"
                        draggable={isQuick}
                        data-testid={`${isQuick ? 'simple' : 'musician'}-vibe-${preset.id}`}
                        title={`${pickLocalized(preset.name, locale)}\n${pickLocalized(preset.summary, locale)}`}
                        onDragStart={
                          isQuick
                            ? e => writeDndPayload(e, DND_MIME_VIBE, { type: 'vibe', presetId: preset.id })
                            : undefined
                        }
                        onClick={() => {
                          setOpenPopover(null);
                          onSelectPreset(preset);
                        }}
                        className={cn(
                          'flex w-full min-w-0 items-center gap-2 rounded-lg border px-2 py-1.5 text-left transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                          isActive
                            ? 'border-selected-border bg-selected text-selected-foreground'
                            : 'border-border/70 bg-background hover:border-foreground/30 hover:bg-accent/60',
                          hasSample && 'pr-8',
                        )}
                      >
                        <span
                          className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-white"
                          style={{ backgroundColor: preset.accent }}
                        >
                          <DawIcon name={meta.icon || preset.icon} className="h-3.5 w-3.5" />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-xs font-medium text-foreground">
                            {label}
                          </span>
                          <span className="block truncate text-[10px] text-muted-foreground">
                            {presetMeta(preset, locale, t)}
                          </span>
                        </span>
                      </button>
                      {hasSample && catalog && (
                        <button
                          type="button"
                          data-testid={`btn-play-style-${preset.id}`}
                          aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${label}`}
                          onClick={e => {
                            e.stopPropagation();
                            onPlayPreset(preset);
                          }}
                          className={cn(
                            'absolute right-1.5 top-1/2 -translate-y-1/2 rounded-md p-1.5 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                            isPlaying
                              ? 'bg-action text-action-foreground'
                              : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                          )}
                        >
                          {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
            <Button
              variant="outline"
              size="sm"
              data-testid={isQuick ? 'btn-quick-browse-templates' : 'btn-open-template-browser'}
              className="w-full justify-center"
              onClick={() => {
                setOpenPopover(null);
                onOpenTemplateBrowser();
              }}
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>{t('composer.browseAllPresets', { count: totalTemplates })}</span>
            </Button>
          </InlineControlPopover>

          {/* 4. Duration pill + popover */}
          <InlineControlPopover
            open={openPopover === 'duration'}
            onOpenChange={next => setOpenPopover(next ? 'duration' : null)}
            ariaLabel={t('composer.quickDuration')}
            panelTestId="composer-duration-popover"
            panelClassName="w-64 space-y-2.5"
            trigger={panelId => (
              <button
                type="button"
                data-testid="composer-duration-btn"
                data-field="duration"
                aria-expanded={openPopover === 'duration'}
                aria-controls={openPopover === 'duration' ? panelId : undefined}
                aria-haspopup="dialog"
                onClick={() => togglePopover('duration')}
                className={cn(
                  PILL_BTN,
                  openPopover === 'duration' && 'border-selected-border bg-selected text-selected-foreground',
                )}
              >
                <Clock className="h-3.5 w-3.5 text-muted-foreground" />
                <span className="font-mono">
                  {composition.duration === null ? t('recipe.auto') : `${composition.duration}s`}
                </span>
                {durationModified && (
                  <ModifiedStar
                    testId="modified-mark-duration"
                    title={t('composer.modifiedTip', {
                      default: baseline.duration === null ? t('recipe.auto') : `${baseline.duration}s`,
                    })}
                  />
                )}
                <ChevronDown className="h-3 w-3 opacity-60" />
              </button>
            )}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold text-muted-foreground">
                {t('composer.quickDuration')}
              </span>
              {durationModified && (
                <button
                  type="button"
                  data-testid="reset-duration"
                  title={`${t('setting.reset')}: ${baseline.duration === null ? t('recipe.auto') : `${baseline.duration}s`}`}
                  aria-label={`${t('setting.reset')}: ${t('recipe.duration')}`}
                  onClick={() => {
                    setOpenPopover(null);
                    onRequestDurationChange(baseline.duration);
                  }}
                  className="inline-flex items-center gap-1 rounded px-1 py-0.5 text-[11px] text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                >
                  <RotateCcw className="h-3 w-3" />
                  <span>{t('setting.reset')}</span>
                </button>
              )}
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              {quickDurations.map(value => {
                const testId = isQuick
                  ? `simple-duration-${value ?? 'auto'}`
                  : `btn-${sfx ? 'sfx-' : ''}dur-${value === null ? 'auto' : String(value).replace('.', '_')}`;
                return (
                  <button
                    key={String(value)}
                    type="button"
                    data-testid={testId}
                    aria-pressed={composition.duration === value}
                    title={value === null ? t('studio.durationAutoHint') : undefined}
                    onClick={() => {
                      setOpenPopover(null);
                      onRequestDurationChange(value);
                    }}
                    className={POPOVER_OPTION}
                  >
                    {value === null ? t('recipe.auto') : `${value}s`}
                  </button>
                );
              })}
            </div>
            <div className="flex items-center gap-1.5">
              <input
                id="composer-duration-input"
                type="number"
                data-testid="input-duration"
                aria-label={t('recipe.duration')}
                min={durationMin}
                max={durationMax}
                step={durationStep}
                value={durationDraft}
                onChange={e => {
                  durationCommittedRef.current = false;
                  setDurationDraft(e.target.value);
                }}
                onKeyDown={e => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    commitDurationDraft(e.currentTarget.value, true);
                  }
                }}
                onBlur={e => {
                  const related = e.relatedTarget as HTMLElement | null;
                  if (related?.closest('[data-testid="composer-duration-popover"] button')) return;
                  commitDurationDraft(e.currentTarget.value);
                }}
                placeholder={t('recipe.auto')}
                className="h-7 flex-1 rounded-md border border-input bg-background px-2 text-center font-mono text-xs outline-none focus:ring-2 focus:ring-ring disabled:opacity-50"
              />
              <span className="shrink-0 text-[11px] text-muted-foreground">{t('pro.seconds')}</span>
            </div>
            {!sfx && composition.duration === null && (
              <p className="text-[11px] leading-snug text-muted-foreground">
                {t('studio.durationAutoHint')}
              </p>
            )}
          </InlineControlPopover>

          {/* 5. BPM pill + popover (hidden in SFX mode) */}
          {!sfx && (
            <InlineControlPopover
              open={openPopover === 'bpm'}
              onOpenChange={next => setOpenPopover(next ? 'bpm' : null)}
              ariaLabel={t('composer.tempo')}
              panelTestId="composer-bpm-popover"
              panelClassName="w-60 space-y-2.5"
              trigger={panelId => (
                <button
                  type="button"
                  data-testid="composer-bpm-btn"
                  data-field="bpm"
                  aria-expanded={openPopover === 'bpm'}
                  aria-controls={openPopover === 'bpm' ? panelId : undefined}
                  aria-haspopup="dialog"
                  onClick={() => togglePopover('bpm')}
                  className={cn(
                    PILL_BTN,
                    openPopover === 'bpm' && 'border-selected-border bg-selected text-selected-foreground',
                  )}
                >
                  <span className="font-mono">
                    {composition.bpm
                      ? t('composer.bpmValue', { bpm: composition.bpm })
                      : t('composer.bpmAuto')}
                  </span>
                  {bpmModified && (
                    <ModifiedStar
                      testId="modified-mark-bpm"
                      title={t('composer.modifiedTip', {
                        default: baseline.bpm ? String(baseline.bpm) : t('recipe.auto'),
                      })}
                    />
                  )}
                  <ChevronDown className="h-3 w-3 opacity-60" />
                </button>
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold text-muted-foreground">
                  {t('composer.tempo')}
                </span>
                {bpmModified && (
                  <button
                    type="button"
                    data-testid="reset-bpm"
                    title={`${t('setting.reset')}: ${baseline.bpm ? String(baseline.bpm) : t('recipe.auto')}`}
                    aria-label={`${t('setting.reset')}: ${t('recipe.bpm')}`}
                    onClick={() => setComposition(prev => ({ ...prev, bpm: baseline.bpm }))}
                    className="inline-flex items-center gap-1 rounded px-1 py-0.5 text-[11px] text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                  >
                    <RotateCcw className="h-3 w-3" />
                    <span>{t('setting.reset')}</span>
                  </button>
                )}
              </div>
              <div className="grid grid-cols-3 gap-1.5">
                {QUICK_BPMS.map(val => (
                  <button
                    key={String(val)}
                    type="button"
                    data-testid={`btn-bpm-${val ?? 'auto'}`}
                    aria-pressed={composition.bpm === val}
                    onClick={() => setComposition(prev => ({ ...prev, bpm: val }))}
                    className={POPOVER_OPTION}
                  >
                    {val === null ? t('recipe.auto') : val}
                  </button>
                ))}
              </div>
              <NumberInput
                id="composer-bpm-input"
                data-testid="input-bpm"
                aria-label={t('recipe.bpm')}
                min={40}
                max={220}
                value={composition.bpm}
                onChange={bpm => setComposition(prev => ({ ...prev, bpm }))}
                placeholder={t('recipe.auto')}
                className="h-7 text-center"
              />
            </InlineControlPopover>
          )}

          {/* 6. Key / Meter pill + popover (hidden in SFX mode) */}
          {!sfx && (
            <InlineControlPopover
              open={openPopover === 'key'}
              onOpenChange={next => setOpenPopover(next ? 'key' : null)}
              ariaLabel={t('composer.keyAndMeter')}
              panelTestId="composer-key-popover"
              panelClassName="w-64 space-y-3"
              trigger={panelId => (
                <button
                  type="button"
                  data-testid="composer-key-btn"
                  data-field="keyscale"
                  aria-expanded={openPopover === 'key'}
                  aria-controls={openPopover === 'key' ? panelId : undefined}
                  aria-haspopup="dialog"
                  onClick={() => togglePopover('key')}
                  className={cn(
                    PILL_BTN,
                    openPopover === 'key' && 'border-selected-border bg-selected text-selected-foreground',
                  )}
                >
                  <span>
                    {`${composition.keyscale ? keyLabel(composition.keyscale, locale, t) : t('composer.keyAuto')} · ${composition.timesignature === 6 ? '6/8' : `${composition.timesignature}/4`}`}
                  </span>
                  {keyOrMeterModified && (
                    <ModifiedStar
                      testId="modified-mark-keyscale"
                      title={t('composer.modifiedTip', {
                        default: `${keyLabel(baseline.keyscale, locale, t)} · ${baseline.timesignature === 6 ? '6/8' : `${baseline.timesignature}/4`}`,
                      })}
                    />
                  )}
                  <ChevronDown className="h-3 w-3 opacity-60" />
                </button>
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold text-muted-foreground">
                  {t('composer.keyAndMeter')}
                </span>
                {keyOrMeterModified && (
                  <button
                    type="button"
                    data-testid="reset-key-meter"
                    aria-label={`${t('setting.reset')}: ${t('composer.keyAndMeter')}`}
                    onClick={() =>
                      setComposition(prev => ({
                        ...prev,
                        keyscale: baseline.keyscale,
                        timesignature: baseline.timesignature,
                      }))
                    }
                    className="inline-flex items-center gap-1 rounded px-1 py-0.5 text-[11px] text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                  >
                    <RotateCcw className="h-3 w-3" />
                    <span>{t('setting.reset')}</span>
                  </button>
                )}
              </div>
              <div className="space-y-1">
                <label
                  htmlFor="composer-key-select"
                  className="inline-flex items-center text-[11px] font-medium text-muted-foreground"
                >
                  <span>{t('recipe.key')}</span>
                  {keyModified && (
                    <ModifiedStar
                      testId="modified-mark-keyscale-field"
                      title={t('composer.modifiedTip', {
                        default: keyLabel(baseline.keyscale, locale, t),
                      })}
                    />
                  )}
                </label>
                <select
                  id="composer-key-select"
                  data-testid="select-key"
                  aria-label={t('recipe.key')}
                  value={composition.keyscale}
                  onChange={e => setComposition(prev => ({ ...prev, keyscale: e.target.value }))}
                  className={cn(INLINE_INPUT, 'w-full')}
                >
                  {KEY_OPTIONS.map(k => (
                    <option key={k || 'auto'} value={k}>
                      {keyLabel(k, locale, t)}
                    </option>
                  ))}
                </select>
              </div>
              <div
                className="flex items-center justify-between gap-2"
                data-field="timesignature"
                role="group"
                aria-label={t('recipe.meter')}
              >
                <span className="inline-flex items-center text-[11px] font-medium text-muted-foreground">
                  <span>{t('recipe.meter')}</span>
                  {meterModified && (
                    <ModifiedStar
                      testId="modified-mark-timesignature"
                      title={t('composer.modifiedTip', {
                        default: baseline.timesignature === 6 ? '6/8' : `${baseline.timesignature}/4`,
                      })}
                    />
                  )}
                </span>
                <span className="flex gap-1">
                  {[4, 3, 6].map(m => (
                    <button
                      key={m}
                      type="button"
                      data-testid={`btn-meter-${m}`}
                      aria-pressed={composition.timesignature === m}
                      onClick={() => setComposition(prev => ({ ...prev, timesignature: m }))}
                      className={POPOVER_OPTION}
                    >
                      {m === 6 ? '6/8' : `${m}/4`}
                    </button>
                  ))}
                </span>
              </div>
            </InlineControlPopover>
          )}

          {/* 7. Far-Right Advanced Settings ICON button */}
          <button
            type="button"
            data-testid={isQuick ? 'btn-quick-more' : 'btn-open-output-drawer'}
            aria-label={t('composer.advancedSettings')}
            title={t('composer.advancedSettings')}
            aria-expanded={moreSettingsOpen}
            onClick={() => {
              setOpenPopover(null);
              onToggleMoreSettings?.();
            }}
            className={cn(
              'relative ml-auto inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-border/80 bg-background/85 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
              moreSettingsOpen &&
                'border-selected-border bg-selected text-selected-foreground hover:bg-selected hover:text-selected-foreground',
            )}
          >
            <Settings className="h-3.5 w-3.5" />
            {changed.length > 0 && (
              <ModifiedStar
                testId="composer-more-modified"
                className="pointer-events-none absolute -right-0.5 -top-0.5 ml-0 text-[11px]"
                title={t('statusBar.modifiedSummary', { count: changed.length })}
              />
            )}
          </button>
      </div>

      {/* Row 2 — Generation Control Row */}
      <div
        data-testid="composer-generate-row"
        className={cn(
          'flex flex-wrap items-center justify-between gap-2 border-t border-border/50 bg-muted/15 px-3 py-1 md:px-3.5 md:py-2',
          !(moreSettingsOpen && moreSettingsSlot) && !footerExtensionSlot && 'rounded-b-2xl',
        )}
      >
        {/* Left-aligned: TakeControls + active score badge */}
        <div className="flex flex-wrap items-center gap-1.5">
          <TakeControls composition={composition} setComposition={setComposition} t={t} />
          {!sfx && hasScore && (
            <span
              data-testid={isQuick ? 'simple-using-score' : 'using-score'}
              className="inline-flex items-center gap-1 rounded-md border border-selected-border bg-selected px-2 py-1 text-xs font-medium text-selected-foreground"
              title={t('effect.scoreForcesAbc')}
            >
              <button
                type="button"
                data-testid={isQuick ? 'btn-simple-open-score' : 'btn-open-score-badge'}
                className="inline-flex items-center gap-1 hover:underline cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-xs"
                onClick={onOpenScore}
              >
                <FileMusic className="h-3 w-3 shrink-0" />
                <span>{t('quick.usingScore')}</span>
              </button>
              <button
                type="button"
                data-testid={isQuick ? 'btn-simple-drop-score' : 'btn-drop-score'}
                aria-label={t('quick.dropScore')}
                title={t('quick.dropScore')}
                className="cursor-pointer rounded p-0.5 text-selected-foreground/80 hover:bg-background/30 hover:text-selected-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                onClick={handleDropScore}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          )}
        </div>

        {/* Right-aligned: GenerateButton */}
        <div className="ml-auto flex items-center">
          <GenerateButton
            testId={isQuick ? 'btn-simple-generate' : 'btn-generate'}
            label={generateLabel}
            submitting={submitting}
            queueing={Boolean(job) && hasContent(composition)}
            blocked={hasContent(composition) ? blocked : t('quick.generateEmpty')}
            onGenerate={onGenerate}
            t={t}
          />
        </div>
      </div>

      {/* Optional Progressive-Disclosure More Settings Slot */}
      {moreSettingsOpen && moreSettingsSlot && (
        <div
          className={cn(
            'border-t border-border/70 bg-muted/20 p-4',
            !footerExtensionSlot && 'rounded-b-2xl',
          )}
        >
          {moreSettingsSlot}
        </div>
      )}

      {/* Optional Footer Extension Slot (e.g. Musician Mode Global Building Blocks Rack) */}
      {footerExtensionSlot && (
        <div className="rounded-b-2xl border-t border-border/70">{footerExtensionSlot}</div>
      )}
    </div>
  );
}
