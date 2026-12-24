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
import type { PlayableItem } from './types';

interface PlayerDockProps {
  t: (key: string, values?: Record<string, string | number>) => string;
  current: PlayableItem | null;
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

const SPECTRUM_WEIGHTS = [0.35, 0.58, 0.82, 0.96, 0.75, 0.92, 0.68, 0.88, 0.72, 0.55, 0.8, 0.62, 0.45, 0.3];

function fmtTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '00:00';
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m < 10 ? '0' : ''}${m}:${s < 10 ? '0' : ''}${s}`;
}

export function PlayerDock({
  t,
  current,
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
  return (
    <footer
      data-testid="player-dock"
      className="flex shrink-0 items-center gap-4 border-t border-border bg-card/95 px-5 py-2.5 text-foreground backdrop-blur"
    >
      {/* Track info + Active Medallion */}
      <div className="flex w-64 min-w-0 shrink-0 items-center gap-3">
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border transition-colors ${
            current
              ? 'border-primary/20 bg-primary text-primary-foreground shadow-xs'
              : 'border-border bg-muted text-muted-foreground'
          }`}
        >
          {playing ? (
            <div className="flex h-4 items-end gap-0.5">
              <span
                className="eq-bar h-full w-1 rounded-full bg-primary-foreground"
                style={{ animationDelay: '0ms' }}
              />
              <span
                className="eq-bar h-full w-1 rounded-full bg-primary-foreground"
                style={{ animationDelay: '180ms' }}
              />
              <span
                className="eq-bar h-full w-1 rounded-full bg-primary-foreground"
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
          <div className="truncate font-mono text-[10.5px] text-muted-foreground">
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
          className="flex h-9 w-9 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-xs transition hover:bg-primary/90 disabled:pointer-events-none disabled:opacity-40 cursor-pointer"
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

      {/* Seekbar + Mini Spectrum + Monospace Time Readout */}
      <div className="flex flex-1 items-center gap-3">
        <div
          className="daw-lcd hidden items-end gap-0.5 rounded-md border border-border/60 px-2 py-1.5 sm:flex"
          aria-hidden="true"
        >
          {SPECTRUM_WEIGHTS.map((w, i) => (
            <span
              key={i}
              className={`w-1 rounded-xs transition-all ${playing ? 'daw-vu-bar' : ''}`}
              style={{
                height: `${Math.round((playing ? w : 0.16) * 18)}px`,
                backgroundColor: i > 10 ? '#f59e0b' : '#e4e4e7',
                opacity: playing ? 0.9 : 0.25,
                animationDelay: `${(i * 65) % 600}ms`,
                animationDuration: `${0.75 + (i % 4) * 0.14}s`,
              }}
            />
          ))}
        </div>

        <span className="rounded-md border border-border bg-muted px-2 py-0.5 font-mono text-[11px] font-medium tabular-nums text-foreground">
          {fmtTime(currentTime)}
        </span>
        <input
          type="range"
          min={0}
          max={duration > 0 ? duration : 30}
          step={0.1}
          value={Math.min(currentTime, duration > 0 ? duration : 30)}
          disabled={!current}
          onChange={e => onSeek(parseFloat(e.target.value))}
          className="h-1.5 flex-1 cursor-pointer accent-foreground disabled:opacity-40"
        />
        <span className="rounded-md border border-border bg-muted/60 px-2 py-0.5 font-mono text-[11px] tabular-nums text-muted-foreground">
          {fmtTime(duration)}
        </span>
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
          className="h-1.5 w-20 cursor-pointer accent-foreground"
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
