import React, { useMemo } from 'react';
import type { SongSection } from './useSections';

export interface WaveformProps {
  /** Missing while decoding or when that failed: a plain bar is shown instead. */
  peaks: Float32Array | null;
  sections: SongSection[];
  currentTime: number;
  duration: number;
  disabled: boolean;
  label: string;
  sectionTitle: (name: string) => string;
  onSeek: (seconds: number) => void;
}

/** The progress bar with the shape of the sound. The slider on top keeps mouse and keyboard as they were. */
export function Waveform({ peaks, sections, currentTime, duration, disabled, label, sectionTitle, onSeek }: WaveformProps): React.ReactElement {
  const max = duration > 0 ? duration : 30;
  const value = Math.min(currentTime, max);
  const shape = useMemo(() => {
    if (!peaks) return '';
    const up = Array.from(peaks, (v, i) => `${i},${(50 - Math.max(2, v * 46)).toFixed(1)}`);
    const down = Array.from(peaks, (v, i) => `${i},${(50 + Math.max(2, v * 46)).toFixed(1)}`).reverse();
    return `M${up.join('L')}L${down.join('L')}Z`;
  }, [peaks]);

  if (!peaks) {
    return (
      <input
        type="range"
        data-testid="player-seek"
        aria-label={label}
        min={0}
        max={max}
        step={0.1}
        value={value}
        disabled={disabled}
        onChange={e => onSeek(parseFloat(e.target.value))}
        className="h-1.5 min-w-0 flex-1 cursor-pointer accent-foreground disabled:opacity-40"
      />
    );
  }
  const played = (value / max) * 100;
  return (
    <div className="relative h-9 min-w-0 flex-1 rounded-md focus-within:ring-2 focus-within:ring-ring" data-testid="player-waveform">
      <svg viewBox={`0 0 ${peaks.length - 1} 100`} preserveAspectRatio="none" className="absolute inset-0 h-full w-full fill-muted-foreground/45" aria-hidden="true">
        <path d={shape} />
      </svg>
      <svg
        viewBox={`0 0 ${peaks.length - 1} 100`}
        preserveAspectRatio="none"
        className="absolute inset-0 h-full w-full fill-action"
        style={{ clipPath: `inset(0 ${100 - played}% 0 0)` }}
        aria-hidden="true"
      >
        <path d={shape} />
      </svg>
      <input
        type="range"
        data-testid="player-seek"
        aria-label={label}
        min={0}
        max={max}
        step={0.1}
        value={value}
        disabled={disabled}
        onChange={e => onSeek(parseFloat(e.target.value))}
        className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
      />
      <span className="pointer-events-none absolute inset-y-0 w-px bg-foreground" style={{ left: `${played}%` }} />
      {sections.map((s, i) => (
        <button
          key={i}
          type="button"
          tabIndex={-1}
          data-testid="player-section"
          title={sectionTitle(s.name)}
          aria-label={sectionTitle(s.name)}
          onClick={() => onSeek(s.at)}
          className="absolute top-0 h-2.5 w-2.5 -translate-x-1/2 cursor-pointer"
          style={{ left: `${(s.at / max) * 100}%` }}
        >
          <span className="mx-auto block h-full w-0.5 rounded-full bg-foreground/70" />
        </button>
      ))}
    </div>
  );
}
