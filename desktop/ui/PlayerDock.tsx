import React, { useEffect, useState } from 'react';
import {
  Activity,
  ArrowLeftRight,
  Download,
  Music2,
  Pause,
  Play,
  Repeat,
  SkipBack,
  SkipForward,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { Spectrum } from './player/Spectrum';
import { TrackTimelineView } from './player/TrackTimelineView';
import { useAudioAnalysis } from './player/useAudioAnalysis';
import { useSections } from './player/useSections';
import { Waveform } from './player/Waveform';
import { normalizeComposition } from './studio/compositionOps';
import type {
  LibraryEntry,
  Locale,
  ModularStage,
  NesDrumMode,
  PlayableItem,
  TrackRecipe,
  TrackRecord,
} from './types';

interface PlayerDockProps {
  t: (key: string, values?: Record<string, string | number>) => string;
  locale: Locale;
  current: PlayableItem | null;
  /** The own track being played, if it is one. */
  track?: TrackRecord;
  /** The showcase library entry being played, if it is one. */
  libraryEntry?: LibraryEntry;
  /** The exact position; `currentTime` only changes a few times a second. */
  getTime: () => number;
  playing: boolean;
  currentTime: number;
  duration: number;
  volume: number;
  loop: boolean;
  onTogglePlay: () => void;
  onPrev: () => void;
  onNext: () => void;
  onSwapAB?: () => void;
  abLabel?: string;
  onSeek: (sec: number, autoplay?: boolean) => void;
  onVolume: (v: number) => void;
  onToggleLoop: () => void;
  onDownload?: () => void;
  onEvaluateQa?: (track: TrackRecord) => void;
  evaluatingQa?: boolean;
  onRenderNesHardware?: (track: TrackRecord, drumMode: NesDrumMode) => void | Promise<void>;
  nesRendering?: boolean;
}

function fmtTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '00:00';
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m < 10 ? '0' : ''}${m}:${s < 10 ? '0' : ''}${s}`;
}

export function PlayerDock({
  t,
  locale,
  current,
  track,
  libraryEntry,
  getTime,
  playing,
  currentTime,
  duration,
  volume,
  loop,
  onTogglePlay,
  onPrev,
  onNext,
  onSwapAB,
  abLabel,
  onSeek,
  onVolume,
  onToggleLoop,
  onDownload,
  onEvaluateQa,
  evaluatingQa = false,
  onRenderNesHardware,
  nesRendering = false,
}: PlayerDockProps) {
  const [timelineOpen, setTimelineOpen] = useState(false);
  const [recipeStages, setRecipeStages] = useState<{ id: string; stages: ModularStage[] } | null>(null);
  const analysis = useAudioAnalysis(current?.audioPath);
  const sections = useSections(track, duration, locale);
  const section = [...sections].reverse().find(s => s.at <= currentTime + 0.05);

  useEffect(() => {
    if (!timelineOpen || !track?.has_recipe) return;
    if (recipeStages?.id === track.id) return;
    let alive = true;
    window.aceStudio
      .call<{ recipe: TrackRecipe | null }>('track.recipe', { id: track.id })
      .then(res => {
        if (alive && res.recipe) {
          setRecipeStages({ id: track.id, stages: normalizeComposition(res.recipe.composition).stages });
        }
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [timelineOpen, track?.id, track?.has_recipe, recipeStages?.id]);

  const activeStages = track && recipeStages?.id === track.id ? recipeStages.stages : null;
  const trayDuration =
    duration > 0
      ? duration
      : track?.duration_seconds ?? track?.duration ?? libraryEntry?.duration_seconds ?? libraryEntry?.duration ?? 30;

  return (
    <div className="shrink-0">
      {timelineOpen && current && (
        <div
          data-testid="dock-timeline-tray"
          className="max-h-[45vh] overflow-y-auto border-t border-border bg-card/98 px-5 py-2.5 text-foreground backdrop-blur"
        >
          <TrackTimelineView
            compact
            title={current.title}
            audioPath={current.audioPath}
            duration={trayDuration}
            currentTime={currentTime}
            isCurrent={true}
            playing={playing}
            loop={loop}
            onTogglePlay={onTogglePlay}
            onSeek={sec => onSeek(sec, true)}
            onToggleLoop={onToggleLoop}
            abLabel={abLabel}
            onSwapAB={onSwapAB}
            scoreAbc={track?.score_abc ?? libraryEntry?.score_abc}
            stages={activeStages}
            stageMarkers={track?.stage_markers ?? libraryEntry?.stage_markers}
            qa={track?.qa ?? libraryEntry?.qa}
            purityProfile={track?.purity_profile ?? libraryEntry?.purity_profile}
            initialNesDrumMode={track?.nes_drum_mode}
            onEvaluateQa={track && onEvaluateQa ? () => onEvaluateQa(track) : undefined}
            evaluatingQa={evaluatingQa}
            onRenderNesHardware={
              track && track.score_abc && onRenderNesHardware
                ? drumMode => onRenderNesHardware(track, drumMode)
                : undefined
            }
            nesRendering={nesRendering}
            transferStats={track?.transfer_stats ?? libraryEntry?.transfer_stats}
            locale={locale}
            t={t}
          />
        </div>
      )}
      <footer
        data-testid="player-dock"
        className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-border bg-card/95 px-5 py-2 text-foreground backdrop-blur md:flex-nowrap"
      >
      {/* Track info + Active Medallion */}
      <div className="flex w-40 min-w-0 flex-1 shrink-0 items-center gap-3 md:flex-none lg:w-52 xl:w-64">
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border transition-colors ${
            current
              ? 'border-action/30 bg-action/10 text-action-text'
              : 'border-border bg-muted text-muted-foreground'
          }`}
        >
          {playing ? (
            <div className="flex h-4 items-end gap-0.5">
              <span
                className="eq-bar h-full w-1 rounded-full bg-action"
                style={{ animationDelay: '0ms' }}
              />
              <span
                className="eq-bar h-full w-1 rounded-full bg-action"
                style={{ animationDelay: '180ms' }}
              />
              <span
                className="eq-bar h-full w-1 rounded-full bg-action"
                style={{ animationDelay: '340ms' }}
              />
            </div>
          ) : (
            <Music2 className="h-4 w-4" />
          )}
        </div>
        <div className="min-w-0">
          <div className="truncate text-xs font-semibold text-foreground" data-testid="player-title">
            {current ? current.title : t('player.idleTitle')}
          </div>
          <div className="truncate font-mono text-[11px] text-muted-foreground">
            {current ? current.subtitle : t('player.idleSub')}
          </div>
        </div>
      </div>

      {/* DAW Transport Controls */}
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={onPrev}
          disabled={!current}
          className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-35 cursor-pointer"
          aria-label="Previous"
        >
          <SkipBack className="h-4 w-4" />
        </button>
        <button
          type="button"
          data-testid="btn-dock-play"
          onClick={onTogglePlay}
          disabled={!current}
          className="flex h-9 w-9 items-center justify-center rounded-full bg-action text-action-foreground shadow-xs transition hover:bg-action/90 disabled:pointer-events-none disabled:opacity-40 cursor-pointer"
          aria-label="Play or Pause"
        >
          {playing ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
        </button>
        <button
          type="button"
          onClick={onNext}
          disabled={!current}
          className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-35 cursor-pointer"
          aria-label="Next"
        >
          <SkipForward className="h-4 w-4" />
        </button>

        {current && onSwapAB && (
          <button
            type="button"
            data-testid="btn-dock-swap-ab"
            onClick={onSwapAB}
            className="ml-1 inline-flex items-center gap-1.5 rounded-full border border-border bg-secondary px-2.5 py-1 text-[11px] font-medium text-secondary-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            title={abLabel || t('player.swapAB')}
          >
            <ArrowLeftRight className="h-3.5 w-3.5" />
            <span>{abLabel || t('player.swapAB')}</span>
          </button>
        )}
      </div>

      {/* Spectrum, time and the shape of the whole piece. In a narrow window it gets its own line. */}
      <div className="order-last flex min-w-0 basis-full items-center gap-3 md:order-none md:flex-1 md:basis-0">
        <Spectrum samples={analysis?.samples || null} playing={playing} getTime={getTime} />
        <span className="flex shrink-0 flex-col items-end leading-tight">
          <span className="font-mono text-[11px] font-medium tabular-nums text-foreground">{fmtTime(currentTime)}</span>
          {section && (
            <span data-testid="player-section-now" className="max-w-24 truncate text-[11px] text-muted-foreground" title={t('player.sectionHint')}>
              {t('player.sectionNow', { name: section.name })}
            </span>
          )}
        </span>
        <Waveform
          peaks={analysis?.peaks || null}
          sections={sections}
          currentTime={currentTime}
          duration={duration}
          disabled={!current}
          label={t('player.seek')}
          sectionTitle={name => t('player.sectionTitle', { name })}
          onSeek={onSeek}
        />
        <span className="shrink-0 font-mono text-[11px] tabular-nums text-muted-foreground">{fmtTime(duration)}</span>
      </div>

      {/* Timeline Tray, Download, Loop & Volume */}
      <div className="flex items-center gap-2">
        {onDownload && (
          <button
            type="button"
            data-testid="btn-dock-download"
            disabled={!current?.audioPath}
            aria-label={t('player.download')}
            title={t('player.download')}
            onClick={onDownload}
            className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-35 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Download className="h-4 w-4" />
          </button>
        )}

        <button
          type="button"
          data-testid="btn-dock-timeline"
          disabled={!current}
          aria-expanded={Boolean(timelineOpen && current)}
          aria-label={t('player.timelineTray')}
          title={t('player.timelineTray')}
          onClick={() => setTimelineOpen(open => !open)}
          className={`rounded-md p-1.5 transition-colors disabled:pointer-events-none disabled:opacity-35 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
            timelineOpen && current
              ? 'bg-selected text-selected-foreground ring-1 ring-selected-border'
              : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
          }`}
        >
          <Activity className="h-4 w-4" />
        </button>

        <button
          type="button"
          data-testid="btn-dock-loop"
          aria-pressed={loop}
          aria-label={t('player.loop')}
          onClick={onToggleLoop}
          className={`rounded-md p-1.5 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
            loop
              ? 'bg-card dark:bg-action/10 text-action-text ring-1 ring-action/40'
              : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
          }`}
          title={t('player.loop')}
        >
          <Repeat className="h-4 w-4" />
        </button>

        <button
          type="button"
          onClick={() => onVolume(volume > 0 ? 0 : 0.9)}
          className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer"
          aria-label="Mute"
        >
          {volume === 0 ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
        </button>
        <input
          type="range"
          min={0}
          max={1}
          step={0.02}
          value={volume}
          onChange={e => onVolume(parseFloat(e.target.value))}
          className="h-1.5 w-14 cursor-pointer accent-foreground lg:w-20"
          aria-label="Volume"
        />
      </div>
      </footer>
    </div>
  );
}
