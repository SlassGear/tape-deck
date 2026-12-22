import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  AudioLines,
  Compass,
  FileMusic,
  Loader2,
  Music2,
  Sparkles,
  Sun,
  Wand2,
  Waves,
  X,
  Zap,
} from 'lucide-react';
import type {
  LocalizedText,
  StyleReversePresetMatch,
  StyleReverseResult,
} from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { cn } from '../ui/cn';

export interface StyleReverseCardProps {
  result: StyleReverseResult;
  lang: 'zh-CN' | 'en';
  t: (key: string, vars?: Record<string, string | number>) => string;
  loadingMultimodal?: boolean;
  transcribingCover?: boolean;
  multimodalEnabled?: boolean;
  simpleMode?: boolean;
  onApplyStyle: (presetId: string, promptText: string, result: StyleReverseResult) => void;
  onTranscribeCover?: (audioPath: string) => void;
  onReanalyzeMultimodal?: (audioPath: string) => void;
  onDismiss: () => void;
}

type ExtendedPresetMatch = StyleReversePresetMatch & {
  name_zh?: string;
  name_en?: string;
  similarity?: number;
};

function formatMmSs(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return '0:00';
  const total = Math.round(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function resolvePresetId(preset: StyleReversePresetMatch): string {
  return preset.id || preset.preset_id || '';
}

function resolvePresetName(preset: StyleReversePresetMatch, lang: 'zh-CN' | 'en'): string {
  const ext = preset as ExtendedPresetMatch;
  if (lang === 'zh-CN' && ext.name_zh) return ext.name_zh;
  if (lang === 'en' && ext.name_en) return ext.name_en;
  if (typeof preset.name === 'string' && preset.name.trim()) return preset.name;
  if (preset.name && typeof preset.name === 'object') {
    const loc = preset.name as LocalizedText;
    return loc[lang] || loc.en || loc['zh-CN'] || resolvePresetId(preset);
  }
  return ext.name_en || ext.name_zh || resolvePresetId(preset);
}

function resolvePresetSimilarity(preset: StyleReversePresetMatch): number {
  const ext = preset as ExtendedPresetMatch;
  const raw =
    typeof ext.similarity === 'number' && Number.isFinite(ext.similarity)
      ? ext.similarity
      : typeof preset.score === 'number' && Number.isFinite(preset.score)
        ? preset.score
        : 0;
  const pct = raw > 0 && raw <= 1 ? raw * 100 : raw;
  return Math.max(0, Math.min(100, Math.round(pct)));
}

export function StyleReverseCard({
  result,
  lang,
  t,
  loadingMultimodal = false,
  transcribingCover = false,
  multimodalEnabled = false,
  simpleMode = false,
  onApplyStyle,
  onTranscribeCover,
  onReanalyzeMultimodal,
  onDismiss,
}: StyleReverseCardProps): React.ReactElement {
  const topPresets = Array.isArray(result.top_presets) ? result.top_presets.slice(0, 3) : [];
  const defaultPresetId =
    result.recommended_preset_id ||
    (topPresets.length > 0 ? resolvePresetId(topPresets[0]) : '');

  const [selectedPresetId, setSelectedPresetId] = useState<string>(defaultPresetId);
  const [editedPrompt, setEditedPrompt] = useState<string>(
    lang === 'zh-CN' ? result.prompt_zh || result.prompt_en : result.prompt_en || result.prompt_zh,
  );

  useEffect(() => {
    const nextPreset =
      result.recommended_preset_id ||
      (Array.isArray(result.top_presets) && result.top_presets.length > 0
        ? resolvePresetId(result.top_presets[0])
        : '');
    setSelectedPresetId(nextPreset);
  }, [result]);

  useEffect(() => {
    const initialPrompt =
      lang === 'zh-CN'
        ? result.prompt_zh || result.prompt_en || ''
        : result.prompt_en || result.prompt_zh || '';
    setEditedPrompt(initialPrompt);
  }, [result, lang]);

  const isMultimodal =
    result.analyzer === 'multimodal+mir' ||
    String(result.analyzer || '').toLowerCase().includes('multimodal');
  const isSfx = result.recommended_mode === 'sfx';
  const bpmValid = typeof result.bpm === 'number' && Number.isFinite(result.bpm) && result.bpm > 0;
  const keyText = simpleMode
    ? result.key_label || '--'
    : [result.key_label, result.suggested_mode].filter(Boolean).join(' · ') || '--';

  const localizeDescriptor = (raw?: string | null): string => {
    if (!raw || !raw.trim()) return '--';
    const key = `reverse.desc.${raw.trim().toLowerCase()}`;
    const translated = t(key);
    return translated !== key ? translated : raw;
  };

  const brightnessText = localizeDescriptor(result.descriptors?.brightness);
  const rhythmText = localizeDescriptor(result.descriptors?.rhythm);
  const spaceText = localizeDescriptor(result.descriptors?.space);
  const localBadgeLabel = simpleMode ? t('reverse.badgeLocalSimple') : t('reverse.badgeLocal');

  return (
    <div
      data-testid="style-reverse-card"
      data-lang={lang}
      className="daw-rack-panel daw-stage-enter rounded-xl border border-border bg-card text-card-foreground shadow-xs overflow-hidden"
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-2.5 border-b border-border/80 bg-muted/35 px-4 py-3">
        <div className="flex min-w-0 flex-1 items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-background text-foreground shadow-2xs">
            <AudioLines className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className="truncate text-xs font-semibold tracking-tight text-foreground max-w-[240px] sm:max-w-[340px]"
                title={result.filename}
              >
                {result.filename}
              </span>
              <Badge variant="outline" className="font-mono text-[10px] tabular-nums">
                {formatMmSs(result.duration_seconds)}
              </Badge>
              <Badge
                variant={isMultimodal ? 'success' : 'secondary'}
                className="text-[10px]"
              >
                {isMultimodal && <Sparkles className="h-2.5 w-2.5" />}
                <span>
                  {isMultimodal ? t('reverse.badgeMultimodal') : localBadgeLabel}
                </span>
              </Badge>
            </div>
          </div>
        </div>

        <button
          type="button"
          data-testid="btn-dismiss-reverse"
          onClick={onDismiss}
          aria-label={t('reverse.dismiss')}
          title={t('reverse.dismiss')}
          className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Body */}
      <div className="space-y-3.5 p-4">
        {/* Multimodal Fallback Warning */}
        {result.multimodal_error && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-[11px] leading-relaxed text-amber-800 dark:text-amber-300">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{t('reverse.fallbackNotice', { reason: result.multimodal_error })}</span>
          </div>
        )}

        {/* Acoustic Telemetry Strip */}
        <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-border/70 bg-muted/30 p-2">
          {/* BPM */}
          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Activity className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricBpm')}</span>
            <span className="font-mono font-semibold text-foreground tabular-nums">
              {bpmValid ? `${Math.round(result.bpm)} BPM` : '--'}
            </span>
          </div>

          {/* Key / Mode */}
          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Music2 className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricKey')}</span>
            <span className="font-mono font-semibold text-foreground">{keyText}</span>
          </div>

          {/* Brightness */}
          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Sun className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricBrightness')}</span>
            <span className="font-medium text-foreground">{brightnessText}</span>
          </div>

          {/* Rhythm */}
          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Waves className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricRhythm')}</span>
            <span className="font-medium text-foreground">{rhythmText}</span>
          </div>

          {/* Space */}
          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Compass className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricSpace')}</span>
            <span className="font-medium text-foreground">{spaceText}</span>
          </div>

          {/* Recommended Mode */}
          <Badge
            variant={isSfx ? 'warning' : 'secondary'}
            className="shrink-0 whitespace-nowrap text-[11px]"
          >
            {isSfx ? <Zap className="h-3 w-3" /> : <Music2 className="h-3 w-3" />}
            <span>{isSfx ? t('reverse.modeSfx') : t('reverse.modeMusic')}</span>
          </Badge>
        </div>

        {/* Top-3 Closest Built-in Presets Selector */}
        {topPresets.length > 0 && (
          <div className="space-y-1.5">
            <div className="text-[11px] font-medium text-muted-foreground">
              {t('reverse.topPresetsLabel')}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {topPresets.map((preset, idx) => {
                const pid = resolvePresetId(preset);
                const active = pid === selectedPresetId;
                const label = resolvePresetName(preset, lang);
                const sim = resolvePresetSimilarity(preset);
                return (
                  <button
                    key={pid || idx}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedPresetId(pid)}
                    className={cn(
                      'inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-all cursor-pointer',
                      'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      active
                        ? 'border-primary bg-primary text-primary-foreground shadow-xs'
                        : 'border-border bg-background text-foreground hover:border-foreground/30 hover:bg-accent/60',
                    )}
                  >
                    <span className="truncate max-w-[180px]">{label}</span>
                    <span
                      className={cn(
                        'rounded px-1.5 py-0.5 font-mono text-[10px] tabular-nums',
                        active
                          ? 'bg-primary-foreground/15 text-primary-foreground'
                          : 'bg-secondary text-muted-foreground',
                      )}
                    >
                      {sim}%
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Detected Instrumentation Lineup */}
        {Array.isArray(result.detected_instruments) && result.detected_instruments.length > 0 && (
          <div className="space-y-1.5" data-testid="reverse-detected-instruments">
            <div className="text-[11px] font-medium text-muted-foreground">
              {t('reverse.instrumentsLabel')}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {result.detected_instruments.slice(0, 8).map((inst, idx) => (
                <Badge
                  key={`${inst}-${idx}`}
                  variant="outline"
                  className="bg-background/90 text-[11px] font-normal text-foreground"
                >
                  {inst}
                </Badge>
              ))}
            </div>
          </div>
        )}

        {/* Suggested Arrangement Arc */}
        {!isSfx &&
          Array.isArray(result.suggested_sections) &&
          result.suggested_sections.length > 0 && (
            <div className="space-y-1.5" data-testid="reverse-suggested-sections">
              <div className="text-[11px] font-medium text-muted-foreground">
                {t('reverse.sectionsLabel')}
              </div>
              <div className="flex flex-wrap items-center gap-1 rounded-lg border border-border/70 bg-muted/25 p-2">
                {result.suggested_sections.map((sec, idx) => (
                  <React.Fragment key={`${sec.tag}-${idx}`}>
                    {idx > 0 && (
                      <span className="text-[10px] text-muted-foreground/70 select-none">→</span>
                    )}
                    <span
                      title={sec.cue ? `${sec.tag}: ${sec.cue}` : sec.tag}
                      className="inline-flex items-center rounded-md border border-border/80 bg-background px-2 py-0.5 text-[11px] font-medium text-foreground shadow-2xs"
                    >
                      {sec.tag}
                    </span>
                  </React.Fragment>
                ))}
              </div>
            </div>
          )}

        {/* Editable Prompt Preview */}
        <div className="space-y-1.5">
          <label
            htmlFor="style-reverse-prompt-textarea"
            className="block text-[11px] font-medium text-muted-foreground"
          >
            {t('reverse.promptLabel')}
          </label>
          <textarea
            id="style-reverse-prompt-textarea"
            rows={3}
            value={editedPrompt}
            onChange={(e) => setEditedPrompt(e.target.value)}
            placeholder={t('reverse.promptPlaceholder')}
            className={cn(
              'w-full rounded-lg border border-input bg-background px-3 py-2 text-xs leading-relaxed text-foreground',
              'placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring resize-y',
            )}
          />
        </div>

        {/* Footer Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="default"
              size="sm"
              data-testid="btn-apply-reverse-style"
              onClick={() => onApplyStyle(selectedPresetId, editedPrompt.trim(), result)}
            >
              <Wand2 className="h-3.5 w-3.5" />
              <span>{t('reverse.applyBtn')}</span>
            </Button>

            {onTranscribeCover && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-testid="btn-reverse-transcribe-cover"
                disabled={transcribingCover || !result.source_path}
                onClick={() => onTranscribeCover(result.source_path)}
              >
                {transcribingCover ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>{t('reverse.transcribingBtn')}</span>
                  </>
                ) : (
                  <>
                    <FileMusic className="h-3.5 w-3.5" />
                    <span>{t('reverse.transcribeBtn')}</span>
                  </>
                )}
              </Button>
            )}
          </div>

          {multimodalEnabled && onReanalyzeMultimodal && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={loadingMultimodal}
              onClick={() => onReanalyzeMultimodal(result.source_path)}
            >
              {loadingMultimodal ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>{t('reverse.refiningMultimodalBtn')}</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>{t('reverse.refineMultimodalBtn')}</span>
                </>
              )}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
