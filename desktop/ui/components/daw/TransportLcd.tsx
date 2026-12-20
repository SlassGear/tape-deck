import React from 'react';
import { cn } from '../ui/cn';

export interface TransportLcdProps {
  bpm?: number | null;
  keyscale?: string | null;
  meter?: number;
  durationSec?: number | null;
  modeLabel?: string;
  isSfx?: boolean;
  isPlaying?: boolean;
  className?: string;
}

function formatDuration(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return 'AUTO';
  const rounded = Math.round(sec);
  if (rounded < 60) return `${rounded}s`;
  const m = Math.floor(rounded / 60);
  const s = rounded % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

export function TransportLcd({
  bpm,
  keyscale,
  meter = 4,
  durationSec,
  modeLabel,
  isSfx = false,
  isPlaying = false,
  className,
}: TransportLcdProps): React.ReactElement {
  const validBpm = typeof bpm === 'number' && Number.isFinite(bpm) && bpm > 0 ? Math.round(bpm) : null;
  const beatDuration = validBpm ? `${(60 / validBpm).toFixed(3)}s` : '0.75s';

  return (
    <div
      className={cn(
        'daw-lcd inline-flex items-center gap-3 rounded-lg border border-zinc-800 px-3 py-1.5 font-mono text-xs text-zinc-100 select-none',
        className,
      )}
    >
      {/* Beat / Status LED */}
      <div className="flex items-center gap-2">
        <span
          className={cn(
            'inline-block h-2 w-2 rounded-full',
            isPlaying
              ? 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.85)] daw-beat-led'
              : isSfx
                ? 'bg-amber-400/80 shadow-[0_0_6px_rgba(251,191,36,0.45)]'
                : validBpm
                  ? 'bg-emerald-400/75 shadow-[0_0_6px_rgba(52,211,153,0.45)] daw-beat-led'
                  : 'bg-zinc-500',
          )}
          style={
            !isSfx && (isPlaying || validBpm)
              ? { animationDuration: beatDuration }
              : undefined
          }
          aria-hidden="true"
        />
        {modeLabel && (
          <span className="rounded bg-zinc-800/90 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-200">
            {modeLabel}
          </span>
        )}
      </div>

      {!isSfx && (
        <>
          <span className="h-4 w-px bg-zinc-800" aria-hidden="true" />
          <div className="flex items-baseline gap-1 tabular-nums">
            <span className="text-[10px] uppercase tracking-wider text-zinc-500">BPM</span>
            <span className="font-semibold text-zinc-100">{validBpm ?? 'AUTO'}</span>
          </div>

          <span className="h-4 w-px bg-zinc-800" aria-hidden="true" />
          <div className="flex items-baseline gap-1">
            <span className="text-[10px] uppercase tracking-wider text-zinc-500">KEY</span>
            <span className="font-semibold text-zinc-100">{keyscale?.trim() || 'AUTO'}</span>
          </div>

          <span className="h-4 w-px bg-zinc-800" aria-hidden="true" />
          <div className="flex items-baseline gap-1 tabular-nums">
            <span className="text-[10px] uppercase tracking-wider text-zinc-500">SIG</span>
            <span className="font-semibold text-zinc-100">{meter === 6 ? '6/8' : `${meter}/4`}</span>
          </div>
        </>
      )}

      <span className="h-4 w-px bg-zinc-800" aria-hidden="true" />
      <div className="flex items-baseline gap-1 tabular-nums">
        <span className="text-[10px] uppercase tracking-wider text-zinc-500">LEN</span>
        <span className="font-semibold text-zinc-100">{formatDuration(durationSec)}</span>
      </div>

      {isPlaying && (
        <>
          <span className="h-4 w-px bg-zinc-800" aria-hidden="true" />
          <div className="flex h-3.5 items-end gap-0.5" aria-hidden="true">
            <span className="eq-bar w-0.5 h-full rounded-full bg-emerald-400" style={{ animationDelay: '0ms' }} />
            <span className="eq-bar w-0.5 h-full rounded-full bg-emerald-400" style={{ animationDelay: '160ms' }} />
            <span className="eq-bar w-0.5 h-full rounded-full bg-emerald-400" style={{ animationDelay: '320ms' }} />
          </div>
        </>
      )}
    </div>
  );
}
