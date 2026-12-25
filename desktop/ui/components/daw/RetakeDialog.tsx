import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Clock,
  Hash,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Scissors,
  Sparkles,
  X,
} from 'lucide-react';
import { useAudioAnalysis } from '../../player/useAudioAnalysis';
import { useSections } from '../../player/useSections';
import { Waveform } from '../../player/Waveform';
import { sectionLabel } from '../../studio/musicianModel';
import { parseAbcSections } from '../../studio/recipeInfo';
import { sliceAbcPrefixBeforeSection } from '../../studio/score/abcRoll';
import type { TrackRecord } from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { SegmentedTabs } from '../ui/Tabs';
import { cn } from '../ui/cn';

export interface RetakeDialogProps {
  open: boolean;
  track: TrackRecord | null;
  currentPlaybackSeconds?: number;
  lang: 'zh-CN' | 'en';
  t: (key: string, vars?: Record<string, string | number>) => string;
  submitting?: boolean;
  error?: string | null;
  onPauseMain?: () => void;
  onClose: () => void;
  onSubmit: (payload: {
    trackId: string;
    atSeconds: number;
    takeCount: 1 | 2;
    seed: number | null;
    abcPrefix?: string;
  }) => void;
}

function formatMmSs(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return '0:00';
  const total = Math.round(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

export function RetakeDialog({
  open,
  track,
  currentPlaybackSeconds,
  lang,
  t,
  submitting = false,
  error = null,
  onPauseMain,
  onClose,
  onSubmit,
}: RetakeDialogProps): React.ReactElement | null {
  const dialogRef = useRef<HTMLFormElement | null>(null);
  const previousActiveRef = useRef<HTMLElement | null>(null);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);
  const pendingLoadRef = useRef<(() => void) | null>(null);
  const loadedUrlRef = useRef<string>('');
  const previewEndRef = useRef<number>(0);
  const submittingRef = useRef(submitting);
  const onCloseRef = useRef(onClose);
  submittingRef.current = submitting;
  onCloseRef.current = onClose;

  const totalDuration = useMemo(() => {
    if (!track) return 0;
    const raw = track.duration_seconds ?? track.duration ?? 0;
    return Number.isFinite(raw) && raw > 0 ? raw : 0;
  }, [track]);

  const isSupported = totalDuration >= 3;
  const minCut = 1;
  const maxCut = Math.max(1, Math.floor(totalDuration - 1.01));

  const activeTrack = open && track ? track : undefined;
  const analysis = useAudioAnalysis(activeTrack?.audio_path);
  const hookSections = useSections(activeTrack, totalDuration, lang);
  const abcSections = useMemo(() => {
    if (!activeTrack?.score_abc || totalDuration <= 0) return [];
    const rawAbc = activeTrack.score_abc;
    return parseAbcSections(rawAbc, totalDuration).map((s, idx) => ({
      name: sectionLabel(s.name, lang),
      at: s.atSeconds,
      abcIndex: idx,
      abcPrefix: idx >= 1 ? sliceAbcPrefixBeforeSection(rawAbc, idx) : null,
    }));
  }, [activeTrack?.score_abc, totalDuration, lang]);

  const sections = useMemo(() => {
    if (abcSections.length > 0) {
      return abcSections.map(s => ({ name: s.name, at: s.at }));
    }
    return hookSections;
  }, [abcSections, hookSections]);

  const snapSections = useMemo(() => {
    const source =
      abcSections.length > 0
        ? abcSections
        : hookSections.map(s => ({
            name: s.name,
            at: s.at,
            abcIndex: null as number | null,
            abcPrefix: null as string | null,
          }));
    const bySec = new Map<
      number,
      { name: string; sec: number; abcIndex: number | null; abcPrefix: string | null }
    >();
    const order: number[] = [];
    for (const s of source) {
      const sec = Math.round(s.at);
      if (sec < minCut || sec > maxCut) continue;
      const entry = {
        name: s.name,
        sec,
        abcIndex: s.abcIndex,
        abcPrefix: s.abcPrefix,
      };
      const existing = bySec.get(sec);
      if (!existing) {
        bySec.set(sec, entry);
        order.push(sec);
      } else if (!existing.abcPrefix && entry.abcPrefix) {
        bySec.set(sec, entry);
      }
    }
    return order.map(sec => bySec.get(sec)!);
  }, [abcSections, hookSections, minCut, maxCut]);

  const audioUrl = useMemo(() => {
    if (!activeTrack?.audio_path) return '';
    try {
      return window.aceStudio?.assetUrl ? window.aceStudio.assetUrl(activeTrack.audio_path) : '';
    } catch {
      return '';
    }
  }, [activeTrack?.audio_path]);

  const playbackInRange =
    typeof currentPlaybackSeconds === 'number' &&
    Number.isFinite(currentPlaybackSeconds) &&
    Math.round(currentPlaybackSeconds) >= minCut &&
    Math.round(currentPlaybackSeconds) <= maxCut;

  const defaultCut = useMemo(() => {
    if (playbackInRange && typeof currentPlaybackSeconds === 'number') {
      return Math.round(currentPlaybackSeconds);
    }
    const fortyPct = Math.round(totalDuration * 0.4);
    return Math.min(maxCut, Math.max(minCut, fortyPct));
  }, [playbackInRange, currentPlaybackSeconds, totalDuration, minCut, maxCut]);

  const [atSeconds, setAtSeconds] = useState<number>(defaultCut);
  const [retakeMode, setRetakeMode] = useState<'audio' | 'abc_prefix'>('audio');
  const [takeCount, setTakeCount] = useState<1 | 2>(1);
  const [seedText, setSeedText] = useState<string>('');
  const [previewing, setPreviewing] = useState(false);
  const [previewUnavailable, setPreviewUnavailable] = useState(false);

  const clampedCut = Math.min(maxCut, Math.max(minCut, Math.round(atSeconds)));
  const matchedAbcSection =
    activeTrack?.score_abc && abcSections.length >= 2
      ? snapSections.find(s => s.sec === clampedCut && Boolean(s.abcPrefix)) || null
      : null;
  const hasAnyAbcPrefix = Boolean(
    activeTrack?.score_abc &&
      abcSections.some(s => Boolean(s.abcPrefix)) &&
      snapSections.some(s => Boolean(s.abcPrefix)),
  );

  const stopPreview = () => {
    const el = previewAudioRef.current;
    if (el) {
      if (pendingLoadRef.current) {
        el.removeEventListener('loadedmetadata', pendingLoadRef.current);
        pendingLoadRef.current = null;
      }
      try {
        el.pause();
      } catch {
        // Ignore media element errors in test environments.
      }
    }
    setPreviewing(false);
  };

  useEffect(() => {
    stopPreview();
    if (!open || !track) {
      loadedUrlRef.current = '';
      return;
    }
    setAtSeconds(defaultCut);
    setRetakeMode('audio');
    setTakeCount(1);
    setSeedText('');
    setPreviewUnavailable(false);
  }, [open, track?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    stopPreview();
  }, [clampedCut]);

  useEffect(() => {
    if (!matchedAbcSection) {
      setRetakeMode('audio');
    }
  }, [matchedAbcSection]);

  useEffect(() => () => stopPreview(), []);

  const isDialogActive = Boolean(open && track);

  useEffect(() => {
    if (!isDialogActive) return;
    previousActiveRef.current = document.activeElement as HTMLElement | null;

    const getFocusable = (): HTMLElement[] => {
      const root = dialogRef.current;
      if (!root) return [];
      const selector =
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
      return Array.from(root.querySelectorAll<HTMLElement>(selector)).filter(
        (el) => !el.matches(':disabled') && el.offsetParent !== null,
      );
    };

    const rafId = window.requestAnimationFrame(() => {
      const focusables = getFocusable();
      if (focusables.length > 0) {
        focusables[0].focus();
      } else {
        dialogRef.current?.focus();
      }
    });

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submittingRef.current) {
        e.preventDefault();
        onCloseRef.current();
        return;
      }
      if (e.key === 'Tab') {
        const focusables = getFocusable();
        if (focusables.length === 0) {
          e.preventDefault();
          dialogRef.current?.focus();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement as HTMLElement | null;
        const inside = active ? Boolean(dialogRef.current?.contains(active)) : false;
        if (e.shiftKey) {
          if (!inside || active === first) {
            e.preventDefault();
            last.focus();
          }
        } else if (!inside || active === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('keydown', handleKeyDown);
      const prev = previousActiveRef.current;
      previousActiveRef.current = null;
      if (prev && prev.isConnected && typeof prev.focus === 'function') {
        prev.focus();
      }
    };
  }, [isDialogActive]);

  if (!open || !track) return null;

  const effectiveRetakeMode: 'audio' | 'abc_prefix' = matchedAbcSection ? retakeMode : 'audio';
  const keepPct =
    totalDuration > 0 ? Math.min(96, Math.max(4, (clampedCut / totalDuration) * 100)) : 40;
  const regenPct = Math.max(0, 100 - keepPct);

  const cutLabel = formatMmSs(clampedCut);
  const totalLabel = formatMmSs(totalDuration);

  const handleUsePlaybackTime = () => {
    if (!playbackInRange || typeof currentPlaybackSeconds !== 'number') return;
    setAtSeconds(Math.round(currentPlaybackSeconds));
  };

  const handleTogglePreviewCut = () => {
    if (previewing || pendingLoadRef.current) {
      stopPreview();
      return;
    }
    const el = previewAudioRef.current;
    if (!el || !audioUrl || previewUnavailable || !isSupported) return;
    onPauseMain?.();
    const startSec = Math.max(0, clampedCut - 3);
    const endSec = Math.min(totalDuration, clampedCut + 2);
    previewEndRef.current = endSec;
    const startPlayback = () => {
      pendingLoadRef.current = null;
      try {
        const dur = Number.isFinite(el.duration) && el.duration > 0 ? el.duration : totalDuration;
        el.currentTime = Math.min(startSec, Math.max(0, dur - 0.25));
        const p = el.play();
        if (p && typeof p.catch === 'function') {
          p.catch(() => setPreviewing(false));
        }
        setPreviewing(true);
      } catch {
        setPreviewing(false);
      }
    };
    if (loadedUrlRef.current !== audioUrl || !el.getAttribute('src')) {
      loadedUrlRef.current = audioUrl;
      el.src = audioUrl;
      pendingLoadRef.current = startPlayback;
      setPreviewing(true);
      el.addEventListener('loadedmetadata', startPlayback, { once: true });
      el.load();
    } else if (el.readyState >= 1) {
      startPlayback();
    } else {
      pendingLoadRef.current = startPlayback;
      setPreviewing(true);
      el.addEventListener('loadedmetadata', startPlayback, { once: true });
      el.load();
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting || !isSupported) return;
    stopPreview();
    const trimmedSeed = seedText.trim();
    const parsedSeed = trimmedSeed ? Number.parseInt(trimmedSeed, 10) : null;
    const seed =
      parsedSeed !== null && Number.isFinite(parsedSeed) && parsedSeed >= 0
        ? parsedSeed
        : null;
    const abcPrefix =
      effectiveRetakeMode === 'abc_prefix' && matchedAbcSection?.abcPrefix
        ? matchedAbcSection.abcPrefix
        : undefined;
    onSubmit({
      trackId: track.id,
      atSeconds: clampedCut,
      takeCount,
      seed,
      abcPrefix,
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="retake-dialog-title"
      data-testid="retake-dialog"
      data-lang={lang}
    >
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/55 backdrop-blur-[1px] transition-opacity"
        onClick={() => {
          if (!submitting) onClose();
        }}
        aria-hidden="true"
      />

      {/* Modal Panel */}
      <form
        ref={dialogRef}
        tabIndex={-1}
        onSubmit={handleSubmit}
        className="daw-rack-panel daw-stage-enter relative z-10 w-full max-w-lg overflow-hidden rounded-xl border border-border bg-card text-card-foreground shadow-2xl outline-none"
      >
        <audio
          ref={previewAudioRef}
          preload="none"
          onTimeUpdate={() => {
            const el = previewAudioRef.current;
            if (el && el.currentTime >= previewEndRef.current) {
              el.pause();
              setPreviewing(false);
            }
          }}
          onEnded={() => setPreviewing(false)}
          onPause={() => {
            if (!pendingLoadRef.current) setPreviewing(false);
          }}
          onError={() => {
            if (pendingLoadRef.current && previewAudioRef.current) {
              previewAudioRef.current.removeEventListener('loadedmetadata', pendingLoadRef.current);
              pendingLoadRef.current = null;
            }
            loadedUrlRef.current = '';
            setPreviewing(false);
            setPreviewUnavailable(true);
          }}
        />
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="flex items-start gap-2.5 min-w-0">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-secondary text-foreground">
              <Scissors className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <h2
                id="retake-dialog-title"
                className="text-sm font-semibold tracking-tight text-foreground"
              >
                {t('retake.dialogTitle')}
              </h2>
              <p className="mt-0.5 text-xs text-muted-foreground leading-relaxed">
                {t('retake.dialogSubtitle')}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              if (!submitting) onClose();
            }}
            disabled={submitting}
            aria-label={t('retake.cancelBtn')}
            className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground transition-colors cursor-pointer disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-4 p-5">
          {/* Parent Track Summary */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/80 bg-muted/40 px-3 py-2.5">
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-semibold text-foreground" title={track.title}>
                {track.title}
              </div>
              <div className="mt-0.5 flex flex-wrap items-center gap-2 font-mono text-[11px] text-muted-foreground tabular-nums">
                {typeof track.bpm === 'number' && track.bpm > 0 && (
                  <span>{Math.round(track.bpm)} BPM</span>
                )}
                {track.keyscale && <span>{track.keyscale}</span>}
                {track.seed != null && <span>#{track.seed}</span>}
              </div>
            </div>
            <Badge variant="secondary" className="font-mono text-[11px] tabular-nums">
              {t('retake.parentDuration', { duration: totalLabel })}
            </Badge>
          </div>

          {!isSupported && (
            <div className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{t('retake.unsupportedHint')}</span>
            </div>
          )}

          {/* Dual-Segment Visual Timeline (hidden cleanly when track is too short) */}
          {isSupported && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor="retake-cut-slider-input"
                  className="text-xs font-medium text-foreground"
                >
                  {t('retake.cutPointLabel')}
                </label>
                <span className="rounded-md bg-secondary px-2 py-0.5 font-mono text-xs font-semibold text-foreground tabular-nums">
                  @{cutLabel}
                </span>
              </div>

              {/* Visual Segmented Timeline Bar (with real waveform behind when decoded) */}
              <div
                data-testid="retake-timeline-bar"
                className="relative overflow-hidden rounded-lg border border-border bg-muted/50"
              >
                {analysis?.peaks ? (
                  <div data-testid="retake-waveform" className="relative h-14 w-full select-none">
                    <div className="absolute inset-0 flex items-center px-0.5 [&>div]:h-full">
                      <Waveform
                        peaks={analysis.peaks}
                        sections={sections}
                        currentTime={clampedCut}
                        duration={totalDuration}
                        disabled={submitting}
                        label={t('retake.cutPointLabel')}
                        sectionTitle={name => name}
                        onSeek={sec => setAtSeconds(Math.min(maxCut, Math.max(minCut, Math.round(sec))))}
                      />
                    </div>
                    {/* Keep / Regenerate translucent overlay */}
                    <div className="pointer-events-none absolute inset-0 flex items-stretch text-[11px] font-medium">
                      <div
                        style={{ width: `${keepPct}%` }}
                        className="flex min-w-0 items-end justify-start bg-action/12 p-1.5 transition-[width] duration-75"
                      >
                        <span className="truncate rounded bg-card/85 px-1.5 py-0.5 font-mono text-[10px] text-foreground tabular-nums">
                          {t('retake.keepSegment', { start: '0:00', cut: cutLabel })}
                        </span>
                      </div>
                      <div
                        style={{
                          width: `${regenPct}%`,
                          backgroundImage:
                            'repeating-linear-gradient(-45deg, rgba(245, 158, 11, 0.2) 0px, rgba(245, 158, 11, 0.2) 6px, rgba(245, 158, 11, 0.06) 6px, rgba(245, 158, 11, 0.06) 12px)',
                        }}
                        className="flex min-w-0 items-end justify-end border-l-2 border-warning p-1.5 transition-[width] duration-75"
                      >
                        <span className="truncate rounded bg-card/85 px-1.5 py-0.5 font-mono text-[10px] text-warning-foreground tabular-nums">
                          {t('retake.regenSegment', { cut: cutLabel, total: totalLabel })}
                        </span>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="flex h-11 w-full select-none items-stretch text-[11px] font-medium">
                    {/* Keep Segment */}
                    <div
                      style={{ width: `${keepPct}%` }}
                      className="flex min-w-0 items-center justify-center bg-primary px-2 text-primary-foreground transition-[width] duration-75"
                      title={t('retake.keepSegment', { start: '0:00', cut: cutLabel })}
                    >
                      <span className="truncate font-mono tabular-nums">
                        {t('retake.keepSegment', { start: '0:00', cut: cutLabel })}
                      </span>
                    </div>

                    {/* Regenerate Segment */}
                    <div
                      style={{
                        width: `${regenPct}%`,
                        backgroundImage:
                          'repeating-linear-gradient(-45deg, rgba(245, 158, 11, 0.16) 0px, rgba(245, 158, 11, 0.16) 6px, rgba(245, 158, 11, 0.05) 6px, rgba(245, 158, 11, 0.05) 12px)',
                      }}
                      className="flex min-w-0 items-center justify-center border-l-2 border-warning px-2 text-warning-foreground transition-[width] duration-75"
                      title={t('retake.regenSegment', { cut: cutLabel, total: totalLabel })}
                    >
                      <span className="truncate font-mono tabular-nums">
                        {t('retake.regenSegment', { cut: cutLabel, total: totalLabel })}
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Section Boundary Snap Chips */}
              {snapSections.length > 0 && (
                <div data-testid="retake-section-chips" className="space-y-1">
                  <span className="block text-[11px] text-muted-foreground">{t('retake.sectionSnapLabel')}</span>
                  <div className="flex flex-wrap gap-1.5">
                    {snapSections.map((sec, idx) => (
                      <button
                        key={`${sec.name}-${sec.sec}`}
                        type="button"
                        data-testid={`retake-section-chip-${idx}`}
                        aria-pressed={clampedCut === sec.sec}
                        disabled={submitting}
                        onClick={() => setAtSeconds(sec.sec)}
                        className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2 py-0.5 text-[11px] text-foreground transition-colors hover:border-foreground/40 hover:bg-accent aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-medium aria-pressed:text-selected-foreground cursor-pointer disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <span>{sec.name}</span>
                        <span
                          className={cn(
                            'font-mono tabular-nums',
                            clampedCut === sec.sec ? 'opacity-80' : 'text-muted-foreground',
                          )}
                        >
                          {formatMmSs(sec.sec)}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Optional ABC Prefix Score Retake Mode Toggle (only at valid ABC section boundaries) */}
              {matchedAbcSection ? (
                <div
                  data-testid="retake-mode-toggle"
                  className="space-y-1.5 rounded-lg border border-border/80 bg-muted/35 p-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-medium text-foreground">{t('retake.modeLabel')}</span>
                    <SegmentedTabs<'audio' | 'abc_prefix'>
                      value={effectiveRetakeMode}
                      onValueChange={(v) => {
                        if (!submitting) setRetakeMode(v);
                      }}
                      items={[
                        {
                          value: 'audio',
                          label: t('retake.modeAudio'),
                          testId: 'retake-mode-audio',
                        },
                        {
                          value: 'abc_prefix',
                          label: t('retake.modeAbcPrefix'),
                          testId: 'retake-mode-abc-prefix',
                        },
                      ]}
                    />
                  </div>
                  <p className="text-[11px] leading-snug text-muted-foreground">
                    {effectiveRetakeMode === 'abc_prefix'
                      ? t('retake.modeAbcPrefixHint', { section: matchedAbcSection.name })
                      : t('retake.modeAudioHint')}
                  </p>
                </div>
              ) : hasAnyAbcPrefix ? (
                <p
                  data-testid="retake-snap-for-score-hint"
                  className="text-[11px] leading-snug text-muted-foreground"
                >
                  {t('retake.snapForScoreHint')}
                </p>
              ) : null}

              {/* Range Slider */}
              <div className="space-y-1.5">
                <input
                  id="retake-cut-slider-input"
                  type="range"
                  data-testid="retake-cut-slider"
                  min={minCut}
                  max={maxCut}
                  step={1}
                  disabled={!isSupported || submitting}
                  value={clampedCut}
                  onChange={(e) => setAtSeconds(Number(e.target.value))}
                  className="h-2 w-full cursor-pointer appearance-none rounded-lg bg-secondary accent-primary disabled:cursor-not-allowed disabled:opacity-50"
                />
                <div className="flex items-center justify-between font-mono text-[11px] text-muted-foreground tabular-nums">
                  <span>{formatMmSs(minCut)}</span>
                  <div className="flex items-center gap-3">
                    <span className="inline-flex items-center gap-1">
                      <span className="inline-block h-2 w-2 rounded-xs bg-primary" />
                      {t('retake.keepSegment', { start: '0:00', cut: cutLabel })}
                    </span>
                    <span className="inline-flex items-center gap-1 text-warning-foreground">
                      <span className="inline-block h-2 w-2 rounded-xs border border-warning bg-warning/25" />
                      {t('retake.regenSegment', { cut: cutLabel, total: totalLabel })}
                    </span>
                  </div>
                  <span>{formatMmSs(maxCut)}</span>
                </div>
              </div>

              {/* Preview Cut + Use Current Playback Time Quick Actions */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Button
                  type="button"
                  variant={previewing ? 'action' : 'outline'}
                  size="xs"
                  data-testid="btn-retake-preview-cut"
                  title={t('retake.previewCutHint')}
                  disabled={!audioUrl || previewUnavailable || !isSupported || submitting}
                  onClick={handleTogglePreviewCut}
                >
                  {previewing ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                  <span>{t(previewing ? 'retake.stopPreviewCut' : 'retake.previewCut')}</span>
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  disabled={!playbackInRange || !isSupported || submitting}
                  onClick={handleUsePlaybackTime}
                >
                  <Clock className="h-3 w-3" />
                  <span>
                    {playbackInRange && typeof currentPlaybackSeconds === 'number'
                      ? t('retake.usePlaybackTimeAt', {
                          time: formatMmSs(Math.round(currentPlaybackSeconds)),
                        })
                      : t('retake.usePlaybackTime')}
                  </span>
                </Button>
              </div>
            </div>
          )}

          {/* Take Count + Optional Seed */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <fieldset
              disabled={!isSupported || submitting}
              className={cn(
                'min-w-0 space-y-1.5 border-0 p-0 m-0',
                (!isSupported || submitting) && 'opacity-50 pointer-events-none',
              )}
            >
              <span className="block text-xs font-medium text-foreground">
                {t('retake.takeCountLabel')}
              </span>
              <SegmentedTabs<'1' | '2'>
                value={String(takeCount) as '1' | '2'}
                onValueChange={(v) => {
                  if (!isSupported || submitting) return;
                  setTakeCount(v === '2' ? 2 : 1);
                }}
                className="w-full"
                items={[
                  {
                    value: '1',
                    label: t('retake.takeCount1'),
                  },
                  {
                    value: '2',
                    label: t('retake.takeCount2'),
                  },
                ]}
              />
            </fieldset>

            <div className="space-y-1.5">
              <label
                htmlFor="retake-seed-input"
                className="flex items-center gap-1 text-xs font-medium text-foreground"
              >
                <Hash className="h-3 w-3 text-muted-foreground" />
                <span>{t('retake.seedLabel')}</span>
              </label>
              <input
                id="retake-seed-input"
                type="text"
                inputMode="numeric"
                value={seedText}
                disabled={!isSupported || submitting}
                onChange={(e) => setSeedText(e.target.value.replace(/[^0-9]/g, ''))}
                placeholder={t('retake.seedPlaceholder')}
                className={cn(
                  'h-9 w-full rounded-md border border-input bg-background px-2.5 font-mono text-xs text-foreground placeholder:font-sans placeholder:text-muted-foreground',
                  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50',
                )}
              />
            </div>
          </div>

          {error && (
            <div
              role="alert"
              data-testid="retake-dialog-error"
              className="flex items-start gap-2 rounded-lg border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 border-t border-border bg-muted/25 px-5 py-3.5">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={submitting}
            onClick={onClose}
          >
            {t('retake.cancelBtn')}
          </Button>
          <Button
            type="submit"
            variant="action"
            size="sm"
            data-testid="btn-confirm-retake"
            disabled={submitting || !isSupported}
          >
            {submitting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>{t('retake.submittingBtn')}</span>
              </>
            ) : (
              <>
                <RotateCcw className="h-3.5 w-3.5" />
                <span>{t('retake.confirmBtn')}</span>
                <Sparkles className="h-3 w-3 opacity-75" />
              </>
            )}
          </Button>
        </div>
      </form>
    </div>
  );
}
