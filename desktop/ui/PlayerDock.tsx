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
}: PlayerDockProps) {
  const accent = current?.accent || '#38bdf8';

  return (
    <footer
      data-testid="player-dock"
      className="flex shrink-0 items-center gap-4 border-t border-slate-200 bg-white/95 px-5 py-2.5 backdrop-blur dark:border-slate-800 dark:bg-slate-950/95"
    >
      {/* Track info + Active Medallion */}
      <div className="flex w-64 shrink-0 items-center gap-3 min-w-0">
        <div
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-white shadow-sm ring-1 ring-white/15"
          style={{
            background: current
              ? `linear-gradient(135deg, ${accent}, #4f46e5)`
              : 'linear-gradient(135deg, #1e293b, #0f172a)',
            boxShadow: playing ? `0 0 16px ${accent}55` : undefined,
          }}
        >
          {playing ? (
            <div className="flex h-4 items-end gap-0.5">
              <span className="eq-bar h-full w-1 rounded-full bg-white" style={{ animationDelay: '0ms' }} />
              <span className="eq-bar h-full w-1 rounded-full bg-white" style={{ animationDelay: '180ms' }} />
              <span className="eq-bar h-full w-1 rounded-full bg-white" style={{ animationDelay: '340ms' }} />
            </div>
          ) : (
            <Music2 className="h-4 w-4" />
          )}
        </div>
        <div className="min-w-0">
          <div className="truncate text-xs font-bold text-slate-900 dark:text-slate-100" data-testid="player-title">
            {current ? current.title : t('player.idleTitle')}
          </div>
          <div className="truncate font-mono text-[10.5px] text-slate-500 dark:text-slate-400">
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
          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 disabled:opacity-35 dark:text-slate-400 dark:hover:bg-slate-800"
          aria-label="Previous"
        >
          <SkipBack className="h-4 w-4" />
        </button>
        <button
          type="button"
          data-testid="btn-dock-play"
          onClick={onTogglePlay}
          disabled={!current}
          className="flex h-9 w-9 items-center justify-center rounded-full text-white shadow-sm transition hover:brightness-110 disabled:opacity-40"
          style={{
            background: `linear-gradient(135deg, ${accent}, #2563eb)`,
            boxShadow: current ? `0 0 12px ${accent}44` : undefined,
          }}
          aria-label="Play or Pause"
        >
          {playing ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
        </button>
        <button
          type="button"
          onClick={onNext}
          disabled={!current}
          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 disabled:opacity-35 dark:text-slate-400 dark:hover:bg-slate-800"
          aria-label="Next"
        >
          <SkipForward className="h-4 w-4" />
        </button>

        {current?.partnerId && onSwapAB && (
          <button
            type="button"
            data-testid="btn-dock-swap-ab"
            onClick={onSwapAB}
            className="ml-1 inline-flex items-center gap-1 rounded-lg border border-violet-300 bg-violet-50 px-2.5 py-1 text-[11px] font-semibold text-violet-700 transition hover:bg-violet-100 dark:border-violet-500/40 dark:bg-violet-500/15 dark:text-violet-300 dark:hover:bg-violet-500/25"
            title={t('player.swapAB')}
          >
            <ArrowLeftRight className="h-3.5 w-3.5" />
            <span>{t('player.swapAB')}</span>
          </button>
        )}
      </div>

      {/* Hardware LCD Seekbar + Mini LED Spectrum */}
      <div className="flex flex-1 items-center gap-3">
        <div className="daw-lcd hidden items-end gap-0.5 rounded-lg px-2 py-1.5 sm:flex" aria-hidden="true">
          {SPECTRUM_WEIGHTS.map((w, i) => (
            <span
              key={i}
              className={`w-1 rounded-xs transition-all ${playing ? 'daw-vu-bar' : ''}`}
              style={{
                height: `${Math.round((playing ? w : 0.16) * 20)}px`,
                backgroundColor: i > 10 ? '#f59e0b' : accent,
                opacity: playing ? 0.92 : 0.25,
                animationDelay: `${(i * 65) % 600}ms`,
                animationDuration: `${0.75 + (i % 4) * 0.14}s`,
              }}
            />
          ))}
        </div>

        <span className="daw-lcd rounded-md px-2 py-0.5 font-mono text-[11px] font-semibold text-sky-300">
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
          className="h-1.5 flex-1 cursor-pointer accent-sky-500 disabled:opacity-40"
        />
        <span className="daw-lcd rounded-md px-2 py-0.5 font-mono text-[11px] text-slate-400">
          {fmtTime(duration)}
        </span>
      </div>

      {/* Loop & Volume */}
      <div className="flex items-center gap-2.5">
        <button
          type="button"
          onClick={onToggleLoop}
          className={`rounded-lg p-1.5 transition ${
            loop
              ? 'bg-sky-500/15 text-sky-600 dark:text-sky-300'
              : 'text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800'
          }`}
          title={t('player.loop')}
        >
          <Repeat className="h-4 w-4" />
        </button>

        <button
          type="button"
          onClick={() => onVolume(volume > 0 ? 0 : 0.9)}
          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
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
          className="h-1.5 w-20 cursor-pointer accent-sky-500"
          aria-label="Volume"
        />
      </div>
    </footer>
  );
}
