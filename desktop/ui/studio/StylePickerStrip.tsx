import React, { useMemo } from 'react';
import { ArrowRight, Pause, Play, Sparkles, X } from 'lucide-react';
import { Button, cn } from '../components/ui';
import { DND_MIME_VIBE, writeDndPayload } from '../dndUtils';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import { findPresetAndVariant, resolvePresetVariant } from '../modularUtils';
import type {
  Locale,
  ModularComposition,
  MusicianCatalog,
  MusicianPreset,
} from '../types';
import { hasStyle } from './compositionOps';
import type { Translate } from './musicianModel';
import { presetMeta } from './presetCatalog';
import { CURATED_VIBES } from './quickContent';
import { compositionSummary } from './recipeInfo';

export interface StylePickerStripProps {
  mode: 'quick' | 'musician';
  catalog?: MusicianCatalog;
  composition: ModularComposition;
  totalCount: number;
  locale: Locale;
  t: Translate;
  playingId: string | null;
  onSelectPreset: (preset: MusicianPreset) => void;
  onClearStyle: () => void;
  onOpenBrowser: () => void;
  onPlayPreset: (preset: MusicianPreset) => void;
  onOpenMusician?: () => void;
}

const QUICK_STYLE_CARD =
  'flex w-full min-w-0 items-center gap-2 rounded-lg border border-border bg-background px-2.5 py-2 text-left transition-colors hover:border-foreground/30 hover:bg-accent/50 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';

/**
 * Unified compact template picker strip rendered directly underneath the music description input
 * in both Quick Create and Musician Mode:
 * - Unstyled: 6 curated 1-click cards (each with always-accessible audition play button) + "Browse all..." trigger.
 * - Styled: compact single-row active template summary + Switch / Clear actions.
 */
export function StylePickerStrip({
  mode,
  catalog,
  composition,
  totalCount,
  locale,
  t,
  playingId,
  onSelectPreset,
  onClearStyle,
  onOpenBrowser,
  onPlayPreset,
  onOpenMusician,
}: StylePickerStripProps): React.ReactElement {
  const allPresets = catalog?.presets || [];
  const styled = hasStyle(composition);
  const summary = compositionSummary(composition, locale, t);
  const activeMatch = useMemo(
    () => findPresetAndVariant(catalog, composition.basePresetId, composition.baseVariantId),
    [catalog, composition.basePresetId, composition.baseVariantId],
  );
  const activeBasePreset = activeMatch?.preset || null;
  const activePreset = activeMatch?.resolved || null;
  const currentVariantId = activeMatch?.variantId || 'default';
  const quickVibes = useMemo(
    () =>
      CURATED_VIBES.slice(0, 6).flatMap(meta => {
        const preset = allPresets.find(p => p.id === meta.presetId);
        return preset ? [{ meta, preset }] : [];
      }),
    [allPresets],
  );

  const isQuick = mode === 'quick';
  const summaryTestId = isQuick ? 'quick-style-summary' : 'musician-style-summary';
  const pickerTestId = isQuick ? 'quick-style-picker' : 'musician-style-picker';
  const gridTestId = isQuick ? 'quick-style-grid' : 'musician-style-grid';
  const browseTestId = isQuick ? 'btn-quick-browse-templates' : 'btn-open-template-browser';
  const changeTestId = isQuick ? 'btn-quick-change-style' : 'btn-open-template-browser';
  const clearTestId = isQuick ? 'btn-simple-clear-style' : 'btn-musician-clear-style';

  if (styled) {
    const hasVariants = Boolean(activeBasePreset?.variants && activeBasePreset.variants.length > 1);
    return (
      <div className="space-y-1.5" onClick={e => e.stopPropagation()}>
        <div
          data-testid={summaryTestId}
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2"
        >
          <div className="flex min-w-0 flex-1 items-center gap-2">
            {activePreset ? (
              <span
                className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-white"
                style={{ backgroundColor: activePreset.accent }}
              >
                <DawIcon name={activePreset.icon} className="h-3.5 w-3.5" />
              </span>
            ) : (
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
                <Sparkles className="h-3.5 w-3.5" />
              </span>
            )}
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold text-foreground">
                {activePreset
                  ? pickLocalized(activePreset.name, locale)
                  : composition.name || t('quick.customStyle')}
              </p>
              <p className="truncate text-[11px] text-muted-foreground" title={summary}>
                {summary}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            <Button
              variant="ghost"
              size="xs"
              data-testid={changeTestId}
              aria-haspopup="dialog"
              onClick={onOpenBrowser}
            >
              {isQuick ? t('quick.changeStyle') : t('templates.changePatch')}
            </Button>
            {isQuick && onOpenMusician && (
              <Button variant="ghost" size="xs" data-testid="btn-switch-to-pro" onClick={onOpenMusician}>
                <span>{t('quick.openMusician')}</span>
                <ArrowRight className="h-3 w-3" />
              </Button>
            )}
            <button
              type="button"
              data-testid={clearTestId}
              aria-label={t('simple.clearStyle')}
              title={t('simple.clearStyle')}
              onClick={onClearStyle}
              className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <X className="h-3 w-3" />
            </button>
          </div>
        </div>
        {hasVariants && activeBasePreset?.variants && (
          <div
            data-testid="active-variant-switcher"
            role="group"
            aria-label={t('templates.switchVariant')}
            className="flex flex-wrap items-center gap-1.5 rounded-lg border border-border/80 bg-muted/30 px-3 py-1.5"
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
    );
  }

  return (
    <div className="@container space-y-2" data-testid={pickerTestId} onClick={e => e.stopPropagation()}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-xs font-semibold text-foreground">{t('quick.style')}</h3>
        <Button
          variant="ghost"
          size="xs"
          data-testid={browseTestId}
          aria-haspopup="dialog"
          onClick={onOpenBrowser}
        >
          {t('templates.browseAllUnified', { count: totalCount })}
        </Button>
      </div>
      {quickVibes.length > 0 && (
        <div className="grid grid-cols-2 gap-2 @[520px]:grid-cols-3" data-testid={gridTestId}>
          {quickVibes.map(({ meta, preset }) => {
            const label = locale === 'zh-CN' ? meta.labelZh : meta.labelEn;
            const isPlaying = playingId === `musician:${preset.id}`;
            return (
              <div key={preset.id} className="group relative min-w-0">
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
                  onClick={() => onSelectPreset(preset)}
                  className={cn(QUICK_STYLE_CARD, (preset.sample_audio_path || preset.sample_audio) && 'pr-8')}
                >
                  <span
                    className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-white"
                    style={{ backgroundColor: preset.accent }}
                  >
                    <DawIcon name={meta.icon || preset.icon} className="h-3.5 w-3.5" />
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-xs font-medium text-foreground">{label}</span>
                    <span className="block truncate text-[11px] text-muted-foreground">
                      {presetMeta(preset, locale, t)}
                    </span>
                  </span>
                </button>
                {(preset.sample_audio_path || preset.sample_audio) && catalog && (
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
    </div>
  );
}
