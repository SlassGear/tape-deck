import React from 'react';
import {
  ArrowLeftRight,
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
import { useAudioAnalysis } from './player/useAudioAnalysis';
import { useSections } from './player/useSections';
import { Waveform } from './player/Waveform';
import type { Locale, PlayableItem, TrackRecord } from './types';

interface PlayerDockProps {
  t: (key: string, values?: Record<string, string | number>) => string;
  locale: Locale;
  current: PlayableItem | null;
  /** The own track being played, if it is one. */
  track?: TrackRecord;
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
  onSeek: (sec: number) => void;
  onVolume: (v: number) => void;
  onToggleLoop: () => void;
  onOpenExternal: (url: string) => void;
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
  onSeek,
  onVolume,
  onToggleLoop,
  onOpenExternal,
}: PlayerDockProps) {
  const analysis = useAudioAnalysis(current?.audioPath);
  const sections = useSections(track, duration, locale);
  const section = [...sections].reverse().find(s => s.at <= currentTime + 0.05);
  return (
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

        {current?.partnerId && onSwapAB && (
          <button
            type="button"
            data-testid="btn-dock-swap-ab"
            onClick={onSwapAB}
            className="ml-1 inline-flex items-center gap-1.5 rounded-full border border-border bg-secondary px-2.5 py-1 text-[11px] font-medium text-secondary-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer"
            title={t('player.swapAB')}
          >
            <ArrowLeftRight className="h-3.5 w-3.5" />
            <span>{t('player.swapAB')}</span>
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

      {/* Loop & Volume */}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onToggleLoop}
          className={`rounded-md p-1.5 transition-colors cursor-pointer ${
            loop
              ? 'bg-secondary text-foreground ring-1 ring-border'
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

      {/* The model license asks for this link wherever music is made or played; the dock is always in view. */}
      <button
        type="button"
        data-testid="link-ace-music"
        onClick={() => onOpenExternal('https://acemusic.ai')}
        title="https://acemusic.ai"
        className="shrink-0 whitespace-nowrap text-xs text-muted-foreground underline underline-offset-2 transition-colors hover:text-foreground cursor-pointer"
      >
        ACE Music
      </button>
    </footer>
  );
}
