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

function fmtTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '0:00';
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s < 10 ? '0' : ''}${s}`;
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
      className="flex shrink-0 items-center gap-4 border-t border-slate-200 bg-white/95 px-5 py-2.5 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95"
    >
      {/* Track info */}
      <div className="flex w-64 shrink-0 items-center gap-3 min-w-0">
        <div
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-white shadow-sm"
          style={{
            background: current
              ? `linear-gradient(135deg, ${accent}, #6366f1)`
              : 'linear-gradient(135deg, #334155, #1e293b)',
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
          <div className="truncate text-xs font-semibold text-slate-900 dark:text-slate-100" data-testid="player-title">
            {current ? current.title : t('player.idleTitle')}
          </div>
          <div className="truncate text-[11px] text-slate-500 dark:text-slate-400">
            {current ? current.subtitle : t('player.idleSub')}
          </div>
        </div>
      </div>

      {/* Transport controls */}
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
          className="flex h-9 w-9 items-center justify-center rounded-full bg-sky-500 text-white shadow-sm transition hover:bg-sky-400 disabled:opacity-40"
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

      {/* Seekbar */}
      <div className="flex flex-1 items-center gap-2.5">
        <span className="w-9 text-right font-mono text-[11px] text-slate-500 dark:text-slate-400">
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
        <span className="w-9 font-mono text-[11px] text-slate-500 dark:text-slate-400">
          {fmtTime(duration)}
        </span>
      </div>

      {/* Loop & Volume */}
      <div className="flex items-center gap-2.5">
        <button
          type="button"
          onClick={onToggleLoop}
          title={t('player.loop')}
          className={`rounded-lg p-1.5 transition ${
            loop
              ? 'bg-sky-500/15 text-sky-600 dark:text-sky-400'
              : 'text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800'
          }`}
        >
          <Repeat className="h-4 w-4" />
        </button>
        <div className="flex w-24 items-center gap-1.5">
          <button
            type="button"
            onClick={() => onVolume(volume > 0 ? 0 : 0.9)}
            className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
          >
            {volume <= 0 ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
          </button>
          <input
            type="range"
            min={0}
            max={1}
            step={0.02}
            value={volume}
            onChange={e => onVolume(parseFloat(e.target.value))}
            className="h-1.5 w-16 cursor-pointer accent-sky-500"
          />
        </div>
      </div>
    </footer>
  );
}
