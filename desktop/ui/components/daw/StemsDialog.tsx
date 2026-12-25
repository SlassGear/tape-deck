import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FolderOpen,
  Layers,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Save,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import type {
  AppState,
  AudioFormat,
  EngineCapabilities,
  Locale,
  StemTrackItem,
  StemsStatusResult,
  TrackRecord,
} from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { SegmentedTabs } from '../ui/Tabs';
import { cn } from '../ui/cn';

export interface StemsDialogProps {
  open: boolean;
  track: TrackRecord | null;
  engineCapabilities?: EngineCapabilities;
  modelSource?: string;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  onPauseMain?: () => void;
  onClose: () => void;
  onSavedMix: (state: AppState, trackTitle: string) => void;
  onStateUpdated: (state: AppState) => void;
}

type StemModelId = 'htdemucs' | 'htdemucs-6s';

const STEM_LABEL_KEYS: Record<string, string> = {
  drums: 'stems.stem.drums',
  bass: 'stems.stem.bass',
  guitar: 'stems.stem.guitar',
  piano: 'stems.stem.piano',
  vocals: 'stems.stem.vocals',
  other: 'stems.stem.other',
};

const FORMAT_OPTIONS: AudioFormat[] = ['mp3', 'wav', 'flac', 'ogg'];

export function StemsDialog({
  open,
  track,
  engineCapabilities,
  modelSource,
  locale,
  t,
  onPauseMain,
  onClose,
  onSavedMix,
  onStateUpdated,
}: StemsDialogProps): React.ReactElement | null {
  const panelRef = useRef<HTMLDivElement | null>(null);
  const previousActiveRef = useRef<HTMLElement | null>(null);
  const audioRefs = useRef<Record<string, HTMLAudioElement | null>>({});
  const [selectedModel, setSelectedModel] = useState<StemModelId>('htdemucs');
  const [status, setStatus] = useState<StemsStatusResult | null>(null);
  const [loadingStatus, setLoadingStatus] = useState(false);
  const [installing, setInstalling] = useState(false);
  const [separating, setSeparating] = useState(false);
  const [savingMix, setSavingMix] = useState(false);
  const [sepRev, setSepRev] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const [volumes, setVolumes] = useState<Record<string, number>>({});
  const [soloSet, setSoloSet] = useState<Set<string>>(new Set());
  const [muteSet, setMuteSet] = useState<Set<string>>(new Set());
  const [playingStem, setPlayingStem] = useState<string | null>(null);
  const [playingMix, setPlayingMix] = useState(false);
  const [format, setFormat] = useState<AudioFormat>('mp3');

  const busy = installing || separating || savingMix;
  const busyRef = useRef(busy);
  const onCloseRef = useRef(onClose);
  busyRef.current = busy;
  onCloseRef.current = onClose;

  const stopAllAudio = useCallback(() => {
    for (const el of Object.values(audioRefs.current)) {
      if (!el) continue;
      try {
        el.pause();
        el.currentTime = 0;
      } catch {
        // Ignore media reset errors in headless environments
      }
    }
    setPlayingStem(null);
    setPlayingMix(false);
  }, []);

  const resetMixerForStems = useCallback((stems: StemTrackItem[]) => {
    const nextVolumes: Record<string, number> = {};
    for (const s of stems) {
      nextVolumes[s.name] = 1.0;
    }
    setVolumes(nextVolumes);
    setSoloSet(new Set());
    setMuteSet(new Set());
  }, []);

  useEffect(() => {
    stopAllAudio();
    if (!open || !track) {
      setStatus(null);
      setError(null);
      return;
    }
    const trackFmt = (track.format || 'mp3').toLowerCase();
    setFormat(
      FORMAT_OPTIONS.includes(trackFmt as AudioFormat) ? (trackFmt as AudioFormat) : 'mp3',
    );
    setError(null);
    let cancelled = false;
    setLoadingStatus(true);
    window.aceStudio
      .call<StemsStatusResult>('stems.status', { track_id: track.id })
      .then(res => {
        if (cancelled) return;
        setStatus(res);
        const installed = res.installed_models || [];
        if (res.model === 'htdemucs-6s' || res.model === 'htdemucs') {
          setSelectedModel(res.model);
        } else if (installed.includes('htdemucs-6s')) {
          setSelectedModel('htdemucs-6s');
        } else if (installed.includes('htdemucs')) {
          setSelectedModel('htdemucs');
        }
        if (Array.isArray(res.stems) && res.stems.length > 0) {
          resetMixerForStems(res.stems);
        }
        if (res.error) setError(res.error);
      })
      .catch(err => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoadingStatus(false);
      });
    return () => {
      cancelled = true;
      stopAllAudio();
    };
  }, [open, track?.id, stopAllAudio, resetMixerForStems]);

  const isDialogActive = Boolean(open && track);

  useEffect(() => {
    if (!isDialogActive) return;
    previousActiveRef.current = document.activeElement as HTMLElement | null;

    const getFocusable = (): HTMLElement[] => {
      const root = panelRef.current;
      if (!root) return [];
      const selector =
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
      return Array.from(root.querySelectorAll<HTMLElement>(selector)).filter(
        el => !el.matches(':disabled') && el.offsetParent !== null,
      );
    };

    const rafId = window.requestAnimationFrame(() => {
      const focusables = getFocusable();
      if (focusables.length > 0) {
        focusables[0].focus();
      } else {
        panelRef.current?.focus();
      }
    });

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !busyRef.current) {
        e.preventDefault();
        stopAllAudio();
        onCloseRef.current();
        return;
      }
      if (e.key === 'Tab') {
        const focusables = getFocusable();
        if (focusables.length === 0) {
          e.preventDefault();
          panelRef.current?.focus();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement as HTMLElement | null;
        const inside = active ? Boolean(panelRef.current?.contains(active)) : false;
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
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('keydown', onKeyDown);
      const prev = previousActiveRef.current;
      previousActiveRef.current = null;
      if (prev && prev.isConnected && typeof prev.focus === 'function') {
        prev.focus();
      }
    };
  }, [isDialogActive, stopAllAudio]);

  const installedModels = useMemo(() => {
    if (status) return status.installed_models || [];
    return engineCapabilities?.installed_stem_models || [];
  }, [status, engineCapabilities]);

  const engineInstalled = status
    ? Boolean(status.engine_installed)
    : Boolean(engineCapabilities?.stems_engine_ready);

  const isSelectedModelInstalled = engineInstalled && installedModels.includes(selectedModel);
  const stems = status?.stems || [];

  const effectiveGain = useCallback(
    (name: string): number => {
      const base = volumes[name] ?? 1.0;
      if (muteSet.has(name)) return 0;
      if (soloSet.size > 0 && !soloSet.has(name)) return 0;
      return base;
    },
    [volumes, muteSet, soloSet],
  );

  const hasAudibleStem = useMemo(
    () => stems.some(s => effectiveGain(s.name) > 0.001),
    [stems, effectiveGain],
  );

  // Sync live mix playback volumes when Solo/Mute/Volume change
  useEffect(() => {
    if (!playingMix) return;
    if (!hasAudibleStem) {
      stopAllAudio();
      return;
    }
    for (const stem of stems) {
      const el = audioRefs.current[stem.name];
      if (!el) continue;
      const gain = effectiveGain(stem.name);
      el.muted = gain <= 0;
      el.volume = Math.max(0, Math.min(1, gain));
    }
  }, [playingMix, hasAudibleStem, stems, effectiveGain, stopAllAudio]);

  // Sync single stem preview volume
  useEffect(() => {
    if (!playingStem) return;
    const el = audioRefs.current[playingStem];
    if (!el) return;
    const gain = volumes[playingStem] ?? 1.0;
    el.muted = muteSet.has(playingStem);
    el.volume = Math.max(0, Math.min(1, gain));
  }, [playingStem, volumes, muteSet]);

  if (!open || !track) return null;

  const handleInstallModel = async () => {
    if (busy) return;
    setInstalling(true);
    setError(null);
    try {
      const res = await window.aceStudio.call<{
        installed?: boolean;
        engine_installed?: boolean;
        installed_models?: string[];
        catalog?: StemsStatusResult['catalog'];
        state?: AppState;
      }>('stems.installModel', {
        model: selectedModel,
        source: modelSource || undefined,
      });
      const nextModels =
        res.installed_models ??
        res.state?.engine_capabilities?.installed_stem_models ??
        [...(status?.installed_models || []), selectedModel];
      const nextEngineReady =
        res.engine_installed ?? res.state?.engine_capabilities?.stems_engine_ready ?? true;
      setStatus(prev => ({
        engine_installed: Boolean(nextEngineReady),
        installed_models: nextModels,
        catalog: res.catalog ?? prev?.catalog,
        status: prev?.status || 'idle',
        model: prev?.model ?? null,
        stems: prev?.stems || [],
      }));
      if (res.state) onStateUpdated(res.state);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setInstalling(false);
    }
  };

  const handleSeparate = async (again = false) => {
    if (busy) return;
    stopAllAudio();
    setSeparating(true);
    setError(null);
    try {
      const res = await window.aceStudio.call<{
        track_id: string;
        model: string;
        stems: StemTrackItem[];
      }>('stems.separate', {
        track_id: track.id,
        model: selectedModel,
        again,
      });
      const nextStems = Array.isArray(res.stems) ? res.stems : [];
      setStatus(prev => ({
        engine_installed: true,
        installed_models: prev?.installed_models?.includes(selectedModel)
          ? prev.installed_models
          : [...(prev?.installed_models || []), selectedModel],
        catalog: prev?.catalog,
        status: 'ready',
        model: res.model || selectedModel,
        stems: nextStems,
      }));
      setSepRev(r => r + 1);
      resetMixerForStems(nextStems);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSeparating(false);
    }
  };

  const handleToggleStemPlay = (name: string) => {
    const el = audioRefs.current[name];
    if (!el) return;
    if (playingStem === name) {
      stopAllAudio();
      return;
    }
    stopAllAudio();
    onPauseMain?.();
    const gain = volumes[name] ?? 1.0;
    el.muted = muteSet.has(name);
    el.volume = Math.max(0, Math.min(1, gain));
    el.currentTime = 0;
    const p = el.play();
    if (p && typeof p.catch === 'function') {
      p.catch(() => setPlayingStem(null));
    }
    setPlayingStem(name);
  };

  const handleToggleMixPlay = async () => {
    if (playingMix) {
      stopAllAudio();
      return;
    }
    if (stems.length === 0 || !hasAudibleStem) return;
    stopAllAudio();
    onPauseMain?.();
    const playPromises: Array<Promise<unknown>> = [];
    for (const stem of stems) {
      const el = audioRefs.current[stem.name];
      if (!el) continue;
      const gain = effectiveGain(stem.name);
      el.muted = gain <= 0;
      el.volume = Math.max(0, Math.min(1, gain));
      el.currentTime = 0;
      const p = el.play();
      if (p && typeof p.then === 'function') {
        playPromises.push(p);
      } else {
        playPromises.push(Promise.resolve());
      }
    }
    if (playPromises.length === 0) {
      setPlayingMix(false);
      return;
    }
    setPlayingMix(true);
    const results = await Promise.allSettled(playPromises);
    if (!results.some(r => r.status === 'fulfilled')) {
      setPlayingMix(false);
    }
  };

  const toggleSolo = (name: string) => {
    setSoloSet(prev => {
      const next = new Set(prev);
      if (!next.delete(name)) next.add(name);
      return next;
    });
  };

  const toggleMute = (name: string) => {
    setMuteSet(prev => {
      const next = new Set(prev);
      if (!next.delete(name)) next.add(name);
      return next;
    });
  };

  const handleSaveMix = async () => {
    if (busy || stems.length === 0 || !hasAudibleStem) return;
    stopAllAudio();
    setSavingMix(true);
    setError(null);
    try {
      const tracksPayload = stems.map(stem => ({
        name: stem.name,
        volume: Number(effectiveGain(stem.name).toFixed(3)),
      }));
      const res = await window.aceStudio.call<{ track?: TrackRecord; state?: AppState }>(
        'stems.saveMix',
        {
          track_id: track.id,
          tracks: tracksPayload,
          format,
        },
      );
      if (res.state) {
        onSavedMix(res.state, res.track?.title || track.title);
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingMix(false);
    }
  };

  const stemDisplayName = (name: string) => {
    const key = STEM_LABEL_KEYS[name.toLowerCase()];
    return key ? t(key) : name;
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="stems-dialog-title"
      data-testid="stems-dialog"
      data-lang={locale}
    >
      <div
        className="fixed inset-0 bg-black/55 backdrop-blur-[1px]"
        onClick={() => {
          if (!busy) {
            stopAllAudio();
            onClose();
          }
        }}
        aria-hidden="true"
      />

      <div
        ref={panelRef}
        tabIndex={-1}
        className="daw-rack-panel daw-stage-enter relative z-10 flex max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl border border-border bg-card text-card-foreground shadow-2xl outline-none"
      >
        {/* Header */}
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="flex min-w-0 items-start gap-2.5">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-secondary text-foreground">
              <Layers className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <h2 id="stems-dialog-title" className="text-sm font-semibold tracking-tight text-foreground">
                {t('stems.dialogTitle')}
              </h2>
              <p className="mt-0.5 truncate text-xs text-muted-foreground" title={track.title}>
                {track.title} · {t('stems.dialogSubtitle')}
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={busy}
            aria-label={t('retake.cancelBtn')}
            onClick={() => {
              if (!busy) {
                stopAllAudio();
                onClose();
              }
            }}
            className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-5">
          {/* Model Selector + Action Bar */}
          <div className="space-y-3 rounded-lg border border-border/80 bg-muted/35 p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium text-foreground">{t('stems.modelLabel')}</span>
              <SegmentedTabs<StemModelId>
                value={selectedModel}
                onValueChange={v => {
                  if (!busy) setSelectedModel(v);
                }}
                items={[
                  {
                    value: 'htdemucs',
                    label: t('stems.model4s'),
                    testId: 'stems-model-4s',
                  },
                  {
                    value: 'htdemucs-6s',
                    label: t('stems.model6s'),
                    testId: 'stems-model-6s',
                  },
                ]}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
              <span>
                {selectedModel === 'htdemucs-6s' ? t('stems.model6sDesc') : t('stems.model4sDesc')}
              </span>
              {loadingStatus ? (
                <span className="inline-flex items-center gap-1">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  <span>{t('stems.checking')}</span>
                </span>
              ) : isSelectedModelInstalled ? (
                <Badge variant="success" className="text-[11px]">
                  <CheckCircle2 className="h-3 w-3" />
                  <span>{t('settings.ready')}</span>
                </Badge>
              ) : (
                <Badge variant="warning" className="text-[11px]">
                  <span>{t('settings.missing')}</span>
                </Badge>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-0.5">
              {!isSelectedModelInstalled ? (
                <Button
                  type="button"
                  variant="default"
                  size="sm"
                  data-testid="btn-install-stem-model"
                  disabled={busy || loadingStatus}
                  onClick={() => void handleInstallModel()}
                >
                  {installing ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      <span>{t('stems.installingModel')}</span>
                    </>
                  ) : (
                    <>
                      <Download className="h-3.5 w-3.5" />
                      <span>{t('stems.installModelBtn')}</span>
                    </>
                  )}
                </Button>
              ) : (
                <Button
                  type="button"
                  variant="action"
                  size="sm"
                  data-testid="btn-run-stems"
                  disabled={busy || loadingStatus}
                  onClick={() => void handleSeparate(stems.length > 0 && status?.model === selectedModel)}
                >
                  {separating ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      <span>{t('stems.separating')}</span>
                    </>
                  ) : stems.length > 0 && status?.model === selectedModel ? (
                    <>
                      <RefreshCw className="h-3.5 w-3.5" />
                      <span>{t('stems.reseparateBtn')}</span>
                    </>
                  ) : (
                    <>
                      <Layers className="h-3.5 w-3.5" />
                      <span>{t('stems.runBtn')}</span>
                    </>
                  )}
                </Button>
              )}

              {stems.length > 0 && (
                <Button
                  type="button"
                  variant={playingMix ? 'default' : 'outline'}
                  size="sm"
                  data-testid="btn-stems-play-mix"
                  disabled={busy || !hasAudibleStem}
                  onClick={() => void handleToggleMixPlay()}
                >
                  {playingMix ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                  <span>{t(playingMix ? 'stems.stopMix' : 'stems.playMix')}</span>
                </Button>
              )}
            </div>
          </div>

          {/* Mixer Strips */}
          {stems.length > 0 ? (
            <div data-testid="stems-mixer-list" className="space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-foreground">
                  {t('stems.mixerTitle', { count: stems.length })}
                </span>
                <span className="text-[11px] text-muted-foreground">{t('stems.mixerHint')}</span>
              </div>

              <div className="divide-y divide-border rounded-lg border border-border bg-background">
                {stems.map(stem => {
                  const vol = volumes[stem.name] ?? 1.0;
                  const eff = effectiveGain(stem.name);
                  const isSolo = soloSet.has(stem.name);
                  const isMuted = muteSet.has(stem.name);
                  const isDimmed = eff <= 0;
                  const isAuditioning = playingStem === stem.name;
                  const assetUrl = window.aceStudio?.assetUrl
                    ? window.aceStudio.assetUrl(stem.audio_path)
                    : '';
                  const audioSrc = assetUrl
                    ? `${assetUrl}${assetUrl.includes('?') ? '&' : '?'}rev=${sepRev}`
                    : undefined;

                  return (
                    <div
                      key={stem.name}
                      data-testid={`stem-strip-${stem.name}`}
                      className="flex flex-wrap items-center gap-2.5 px-3 py-2.5"
                    >
                      <audio
                        ref={el => {
                          audioRefs.current[stem.name] = el;
                        }}
                        src={audioSrc}
                        preload="none"
                        onEnded={() => {
                          if (playingStem === stem.name) setPlayingStem(null);
                          if (playingMix) {
                            const allAudibleDone = stems.every(s => {
                              if (effectiveGain(s.name) <= 0.001) return true;
                              const a = audioRefs.current[s.name];
                              return !a || a.ended || a.paused;
                            });
                            if (allAudibleDone) setPlayingMix(false);
                          }
                        }}
                      />

                      {/* Play individual stem */}
                      <button
                        type="button"
                        data-testid={`btn-stem-play-${stem.name}`}
                        aria-label={`${t(isAuditioning ? 'takes.pause' : 'takes.play')} ${stemDisplayName(stem.name)}`}
                        onClick={() => handleToggleStemPlay(stem.name)}
                        className={cn(
                          'flex h-7 w-7 shrink-0 items-center justify-center rounded-md transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                          isAuditioning
                            ? 'bg-action text-action-foreground'
                            : 'bg-secondary text-secondary-foreground hover:bg-action hover:text-action-foreground',
                        )}
                      >
                        {isAuditioning ? (
                          <Pause className="h-3.5 w-3.5" />
                        ) : (
                          <Play className="ml-0.5 h-3.5 w-3.5" />
                        )}
                      </button>

                      {/* Stem Name */}
                      <div className="w-24 min-w-0 shrink-0">
                        <div className="truncate text-xs font-semibold text-foreground">
                          {stemDisplayName(stem.name)}
                        </div>
                        <div className="font-mono text-[10px] text-muted-foreground">
                          {stem.name}
                        </div>
                      </div>

                      {/* Solo / Mute */}
                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          data-testid={`btn-stem-solo-${stem.name}`}
                          aria-pressed={isSolo}
                          title={t('stems.solo')}
                          onClick={() => toggleSolo(stem.name)}
                          className={cn(
                            'inline-flex h-6 w-7 items-center justify-center rounded border font-mono text-[11px] font-bold transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                            isSolo
                              ? 'border-warning bg-warning/20 text-warning-foreground'
                              : 'border-border bg-card text-muted-foreground hover:text-foreground',
                          )}
                        >
                          S
                        </button>
                        <button
                          type="button"
                          data-testid={`btn-stem-mute-${stem.name}`}
                          aria-pressed={isMuted}
                          title={t('stems.mute')}
                          onClick={() => toggleMute(stem.name)}
                          className={cn(
                            'inline-flex h-6 w-7 items-center justify-center rounded border font-mono text-[11px] font-bold transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                            isMuted
                              ? 'border-destructive bg-destructive text-destructive-foreground'
                              : 'border-border bg-card text-muted-foreground hover:text-foreground',
                          )}
                        >
                          M
                        </button>
                      </div>

                      {/* Volume Slider 0% - 200% */}
                      <div className="flex min-w-[140px] flex-1 items-center gap-2">
                        {isDimmed ? (
                          <VolumeX className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                        ) : (
                          <Volume2 className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                        )}
                        <input
                          type="range"
                          data-testid={`slider-stem-volume-${stem.name}`}
                          aria-label={`${stemDisplayName(stem.name)} ${t('stems.volume')}`}
                          min={0}
                          max={2}
                          step={0.05}
                          value={vol}
                          onChange={e =>
                            setVolumes(prev => ({
                              ...prev,
                              [stem.name]: Number(e.target.value),
                            }))
                          }
                          className={cn(
                            'h-1.5 min-w-0 flex-1 cursor-pointer accent-primary transition-opacity',
                            isDimmed && 'opacity-50',
                          )}
                        />
                        <span
                          className={cn(
                            'w-10 shrink-0 text-right font-mono text-[11px] tabular-nums transition-colors',
                            isDimmed ? 'text-muted-foreground' : 'text-foreground',
                          )}
                        >
                          {Math.round(vol * 100)}%
                        </span>
                      </div>

                      {/* Reveal Stem File */}
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7 text-muted-foreground"
                        data-testid={`btn-stem-reveal-${stem.name}`}
                        title={t('studio.reveal')}
                        aria-label={`${t('studio.reveal')} ${stemDisplayName(stem.name)}`}
                        onClick={() => void window.aceStudio.reveal(stem.audio_path)}
                      >
                        <FolderOpen className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            !loadingStatus && (
              <div className="rounded-lg border border-dashed border-border px-4 py-8 text-center text-xs text-muted-foreground">
                {isSelectedModelInstalled ? t('stems.emptyReadyHint') : t('stems.emptyInstallHint')}
              </div>
            )
          )}

          {error && (
            <div
              role="alert"
              data-testid="stems-dialog-error"
              className="flex items-start gap-2 rounded-lg border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t border-border bg-muted/25 px-5 py-3.5">
          <div className="flex items-center gap-2 text-xs">
            {stems.length > 0 && (
              <label className="flex items-center gap-1.5 text-muted-foreground">
                <span>{t('setting.format')}</span>
                <select
                  data-testid="select-stems-format"
                  value={format}
                  disabled={busy}
                  onChange={e => setFormat(e.target.value as AudioFormat)}
                  className="h-7 rounded-md border border-input bg-background px-2 font-mono text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                >
                  {FORMAT_OPTIONS.map(f => (
                    <option key={f} value={f}>
                      {f === 'ogg' ? 'OGG' : f.toUpperCase()}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => {
                stopAllAudio();
                onClose();
              }}
            >
              {t('retake.cancelBtn')}
            </Button>
            <Button
              type="button"
              variant="action"
              size="sm"
              data-testid="btn-save-stems-mix"
              disabled={busy || stems.length === 0 || !hasAudibleStem}
              onClick={() => void handleSaveMix()}
            >
              {savingMix ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>{t('stems.savingMix')}</span>
                </>
              ) : (
                <>
                  <Save className="h-3.5 w-3.5" />
                  <span>{t('stems.saveMixBtn')}</span>
                </>
              )}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
